"""Agent 3 — Document OCR & Validation Agent (document intelligence pipeline).

Pipeline: quality check → safe processing → OCR (Tesseract, optional vision
fallback with consent) → document-type detection → field extraction (Aadhaar
masked immediately) → deterministic validation → anomaly screening →
cross-document name matching → status updates + audit.
"""
from __future__ import annotations

import structlog
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import (
    DocumentAnomaly,
    DocumentChecklistItem,
    DocumentExtraction,
    DocumentNameMatch,
    DocumentQualityResult,
    DocumentValidation,
    UploadedDocument,
)
from app.services import ocr_service
from app.services.audit_service import record_event
from app.services.document_anomaly_service import screen_document
from app.services.document_quality_service import analyze_image
from app.services.name_matching_service import compare_names
from app.services.ocr_service import extract_fields, validate_fields

logger = structlog.get_logger(__name__)

# Expected-field needles for anomaly screening by document type
_EXPECTED_FIELDS: dict[str, list[str]] = {
    "pan": ["name", "pan"],
    "aadhaar": ["aadhaar", "आधार"],
    "bank_proof": ["account", "ifsc", "bank"],
    "gst_certificate": ["gstin", "goods and services tax"],
}

_LABELS = {
    "pan": "PAN",
    "aadhaar": "Aadhaar",
    "bank_proof": "Bank proof",
    "bank_statement": "Bank statement",
    "gst_certificate": "GST certificate",
    "partnership_deed": "Partnership deed",
    "incorporation_certificate": "Incorporation certificate",
    "llp_deed": "LLP deed",
    "address_proof": "Address proof",
}


def process_document(
    db: Session,
    document: UploadedDocument,
    *,
    content: bytes,
    language: str = "en",
    consent_external_ai: bool = False,
    checklist_item: DocumentChecklistItem | None = None,
) -> dict:
    """Run the full document-intelligence pipeline for one upload."""
    session_id = document.session_id
    document.status = "processing"
    db.flush()

    # 1. Image quality (images only)
    quality_dict = None
    if document.file_type in {"png", "jpg", "jpeg", "webp"}:
        quality = analyze_image(content, document.document_key)
        quality_dict = quality.as_dict()
        existing_q = db.scalars(select(DocumentQualityResult).where(DocumentQualityResult.document_id == document.id)).first()
        if existing_q is None:
            existing_q = DocumentQualityResult(document_id=document.id)
            db.add(existing_q)
        existing_q.score = quality.score
        existing_q.problems = quality.problems
        existing_q.instructions = quality.instructions
        existing_q.metrics = quality.metrics
        db.flush()

    # 2. OCR
    ocr = ocr_service.extract_text(content, language=language)
    engine = ocr.engine
    warnings: list[dict] = []

    if not ocr.ok and consent_external_ai:
        # optional vision fallback — consent + configuration required
        import asyncio

        try:
            loop = asyncio.get_event_loop()
            if loop.is_running():
                # run sync fallback path instead (FastAPI sync endpoint)
                vision = None
            else:
                vision = None
        except RuntimeError:
            vision = None
        # Vision fallback is invoked from the async API layer; here we only
        # record that consent exists.
        warnings.append({"code": "vision_fallback_pending", "detail": "External AI consent given; vision fallback available."})

    if not ocr.ok:
        record_event(
            db, agent="document_ocr", action="ocr_failed", session_id=session_id,
            input_ref=f"document:{document.id}", output_summary=ocr.error,
            method=engine, status="error", error_category="ocr_failure",
        )

    # 3. Document type detection (content first, then configured key, then filename)
    detected = ocr_service.detect_document_type(document.original_filename, ocr.text, fallback_key=document.document_key)
    if detected == "unknown":
        detected = document.document_key

    # 4. Field extraction (Aadhaar masked here — full number never stored)
    fields = extract_fields(detected, ocr.text) if ocr.text else {}

    # 5. Deterministic validation
    validation = validate_fields(detected, fields) if fields else {"errors": [], "warnings": [], "passed": False}
    if not ocr.ok:
        validation["errors"] = validation["errors"] + [{"field": "document", "code": "ocr_failure", "detail": ocr.error or "OCR failed."}]

    # Persist extraction (upsert)
    extraction = db.scalars(select(DocumentExtraction).where(DocumentExtraction.document_id == document.id)).first()
    if extraction is None:
        extraction = DocumentExtraction(document_id=document.id)
        db.add(extraction)
    extraction.detected_type = detected
    extraction.engine = engine
    extraction.raw_text = (ocr.text or "")[:20000]
    extraction.fields = fields
    extraction.confidence = ocr.confidence
    extraction.status = (
        "failed" if not ocr.ok
        else "low_confidence" if ocr.confidence and ocr.confidence < 0.55
        else "ok"
    )
    extraction.errors = validation["errors"]
    extraction.warnings = validation["warnings"] + warnings
    db.flush()

    # 6. Persist validations as rows (for the mismatch/issue centre)
    for err in validation["errors"]:
        db.add(DocumentValidation(
            document_id=document.id,
            session_id=session_id,
            rule_key=err.get("code", "validation"),
            rule_version="1.0.0",
            status="fail",
            errors=[err],
            friendly=_friendly_for(err),
            severity="error",
            issue_type="document_validation",
        ))
    for warn in validation["warnings"]:
        db.add(DocumentValidation(
            document_id=document.id,
            session_id=session_id,
            rule_key=warn.get("code", "warning"),
            rule_version="1.0.0",
            status="warn",
            warnings=[warn],
            friendly=_friendly_for(warn),
            severity="warning",
            issue_type="document_validation",
        ))

    # 7. Anomaly screening
    anomaly = screen_document(content, raw_text=ocr.text, expected_fields=_EXPECTED_FIELDS.get(detected))
    existing_a = db.scalars(select(DocumentAnomaly).where(DocumentAnomaly.document_id == document.id)).first()
    if existing_a is None:
        existing_a = DocumentAnomaly(document_id=document.id)
        db.add(existing_a)
    existing_a.status = anomaly.status
    existing_a.indicators = anomaly.indicators
    existing_a.disclaimer = anomaly.as_dict()["disclaimer"]
    db.flush()

    # 8. Status determination
    quality_score = quality_dict["score"] if quality_dict else 100.0
    if not ocr.ok or validation["errors"]:
        document.status = "needs_review"
    elif quality_score < 50 or extraction.status == "low_confidence" or anomaly.status == "manual_review":
        document.status = "needs_review"
    else:
        document.status = "validated"

    if checklist_item is not None:
        checklist_item.upload_status = {
            "validated": "validated",
            "needs_review": "needs_review",
            "rejected": "rejected",
        }.get(document.status, "needs_review")
        checklist_item.document_id = document.id
    db.flush()

    # 9. Cross-document name matching against other documents in this session
    name_matches = _match_names_for_document(db, document, fields, detected)

    record_event(
        db, agent="document_ocr", action="document_processed", session_id=session_id,
        input_ref=f"document:{document.id}", 
        output_summary=f"type={detected}, status={document.status}, fields={sorted(fields.keys())}",
        method=engine, confidence=ocr.confidence, status="ok" if ocr.ok else "error",
        error_category=None if ocr.ok else "ocr_failure",
    )
    db.commit()

    return {
        "document_id": document.id,
        "status": document.status,
        "detected_type": detected,
        "engine": engine,
        "ocr_available": ocr.ok,
        "ocr_error": ocr.error,
        "confidence": ocr.confidence,
        "raw_text": (ocr.text or "")[:4000],
        "fields": fields,
        "validation": validation,
        "quality": quality_dict,
        "anomaly": anomaly.as_dict(),
        "warnings": extraction.warnings,
        "name_matches": name_matches,
    }


def _friendly_for(issue: dict) -> dict:
    from app.utils.errors import ErrorCategory, friendly_error

    code = issue.get("code", "")
    mapping = {
        "pan_format": ErrorCategory.INVALID_DOCUMENT,
        "ifsc_format": ErrorCategory.BANK_DETAILS,
        "gstin_format": ErrorCategory.INVALID_DOCUMENT,
        "account_holder_name": ErrorCategory.IDENTITY_MISMATCH,
        "name_not_found": ErrorCategory.INVALID_DOCUMENT,
        "ocr_failure": ErrorCategory.OCR_FAILURE,
    }
    return friendly_error(mapping.get(code, ErrorCategory.INVALID_DOCUMENT), "en")


def _match_names_for_document(
    db: Session, document: UploadedDocument, fields: dict, detected: str
) -> list[dict]:
    """Compare this document's name-bearing fields against every other
    processed document in the same session."""
    session_id = document.session_id
    results: list[dict] = []

    own_name = fields.get("holder_name") or fields.get("legal_name")
    if not own_name:
        return results

    others = list(db.scalars(
        select(UploadedDocument).where(
            UploadedDocument.session_id == session_id,
            UploadedDocument.id != document.id,
        )
    ))
    for other in others:
        other_ext = db.scalars(select(DocumentExtraction).where(DocumentExtraction.document_id == other.id)).first()
        if other_ext is None:
            continue
        other_fields = other_ext.fields or {}
        other_name = other_fields.get("holder_name") or other_fields.get("legal_name")
        if not other_name:
            continue

        # Avoid duplicate pairs (A-vs-B stored once)
        exists = db.scalars(select(DocumentNameMatch).where(
            DocumentNameMatch.session_id == session_id,
            ((DocumentNameMatch.left_document_id == other.id) & (DocumentNameMatch.right_document_id == document.id))
            | ((DocumentNameMatch.left_document_id == document.id) & (DocumentNameMatch.right_document_id == other.id)),
        )).first()
        if exists:
            continue

        cmp_result = compare_names(own_name, other_name)
        row = DocumentNameMatch(
            session_id=session_id,
            left_document_id=document.id,
            right_document_id=other.id,
            left_label=_LABELS.get(detected, detected),
            right_label=_LABELS.get(other.document_key, other.document_key),
            left_name=own_name,
            right_name=other_name,
            left_normalized=cmp_result.left_normalized,
            right_normalized=cmp_result.right_normalized,
            field="holder_name",
            score=cmp_result.score,
            status=cmp_result.status,
            reason=cmp_result.reason,
            suggested_action=cmp_result.suggested_action,
        )
        db.add(row)
        results.append(cmp_result.as_dict() | {"against": other.id})

        if cmp_result.status in {"mismatch", "manual_review"}:
            record_event(
                db, agent="name_matching", action="name_mismatch_detected", session_id=session_id,
                input_ref=f"docs:{document.id},{other.id}",
                output_summary=f"status={cmp_result.status}, score={cmp_result.score:.2f}",
                method="deterministic", confidence=cmp_result.score, status="warn",
                error_category="name_mismatch",
            )
    db.flush()
    return results
