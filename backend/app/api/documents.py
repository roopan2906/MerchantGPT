"""Document endpoints: checklist, upload, processing, confirmation, delete."""
from __future__ import annotations

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.sessions import get_session_or_404
from app.agents.document_advisor import checklist_summary, generate_checklist, item_to_dict, sync_derived_items
from app.agents.document_ocr import process_document
from app.database import get_db
from app.models import (
    BusinessProfile,
    DocumentChecklistItem,
    DocumentExtraction,
    DocumentNameMatch,
    UploadedDocument,
)
from app.schemas.api import ChecklistResponse, DocumentConfirmRequest, DocumentProcessRequest
from app.services import ocr_service
from app.services.audit_service import record_event
from app.services.error_service import record_error
from app.services.language_service import SUPPORTED_LANGUAGES
from app.utils.errors import AppError, ErrorCategory
from app.utils.file_security import delete_stored, resolve_stored_path, store_upload, validate_upload

router = APIRouter(prefix="/api/documents", tags=["documents"])

_KNOWN_KEYS = {
    "personal_pan", "business_pan", "aadhaar", "address_proof", "bank_proof",
    "bank_account_details", "gst_certificate", "partnership_deed", "llp_deed",
    "incorporation_certificate", "director_kyc", "shop_establishment_certificate",
    "udyam_registration", "bank_statement",
}


def _get_checklist_item(db: Session, session_id: str, document_key: str) -> DocumentChecklistItem | None:
    return db.scalars(
        select(DocumentChecklistItem).where(
            DocumentChecklistItem.session_id == session_id,
            DocumentChecklistItem.document_key == document_key,
        )
    ).first()


@router.get("/checklist/{session_id}", response_model=ChecklistResponse)
def get_checklist(session_id: str, db: Session = Depends(get_db), language: str = "en", regenerate: bool = False):
    session = get_session_or_404(db, session_id)
    profile = db.scalars(select(BusinessProfile).where(BusinessProfile.session_id == session_id)).first()
    items = list(db.scalars(select(DocumentChecklistItem).where(DocumentChecklistItem.session_id == session_id)))

    if (not items or regenerate) and profile is not None and profile.entity_type:
        items = generate_checklist(db, session_id,
                                   {c.name: getattr(profile, c.name) for c in profile.__table__.columns},
                                   language if language in SUPPORTED_LANGUAGES else session.language)
        db.commit()
        record_event(db, agent="document_advisor", action="checklist_generated", session_id=session_id,
                     method="deterministic_rules", output_summary=f"{len(items)} items", status="ok", commit=True)

    lang = language if language in SUPPORTED_LANGUAGES else session.language
    return ChecklistResponse(
        session_id=session_id,
        items=[item_to_dict(i, lang) for i in items],
        summary=checklist_summary(items, lang),
    )


@router.post("/upload")
async def upload_document(
    file: UploadFile = File(...),
    session_id: str = Form(...),
    document_key: str = Form(...),
    language: str = Form(default="en"),
    db: Session = Depends(get_db),
):
    session = get_session_or_404(db, session_id)
    if document_key not in _KNOWN_KEYS:
        raise HTTPException(status_code=400, detail=f"Unknown document key. Allowed: {sorted(_KNOWN_KEYS)}")

    content = await file.read()
    try:
        ext = validate_upload(file.filename or "document.png", content)
    except AppError as exc:
        record_error(db, category=exc.category, message=exc.message, agent="document_upload",
                     session_id=session_id, suggested_fix=exc.suggested_fix, commit=True)
        raise HTTPException(status_code=exc.status_code, detail={
            "message": exc.message, "category": exc.category.value, "suggested_fix": exc.suggested_fix,
        }) from exc

    import uuid

    document_id = uuid.uuid4().hex
    checklist_item = _get_checklist_item(db, session_id, document_key)

    # Replace flow: if this checklist slot already has a document, archive-remove it
    if checklist_item is not None and checklist_item.document_id:
        old = db.get(UploadedDocument, checklist_item.document_id)
        if old is not None and old.id != document_id:
            try:
                delete_stored(old.stored_path)
            except Exception:  # noqa: BLE001
                pass
            db.delete(old)

    rel_path, digest, mime = store_upload(session_id, document_id, ext, content)
    document = UploadedDocument(
        id=document_id,
        session_id=session_id,
        checklist_id=checklist_item.id if checklist_item else None,
        document_key=document_key,
        original_filename=(file.filename or "document")[:255],
        stored_path=rel_path,
        file_type=ext.lstrip("."),
        file_size=len(content),
        sha256=digest,
        mime_type=mime,
        status="uploaded",
        replaced_from=None,
    )
    db.add(document)
    if checklist_item is not None:
        checklist_item.upload_status = "uploaded"
        checklist_item.document_id = document_id
    db.commit()

    record_event(db, agent="document_upload", action="document_uploaded", session_id=session_id,
                 input_ref=f"document:{document_id}", output_summary=f"key={document_key}, size={len(content)}",
                 method="api", status="ok", commit=True)

    return {
        "document_id": document_id,
        "checklist_id": checklist_item.id if checklist_item else None,
        "document_key": document_key,
        "status": document.status,
        "message": "Uploaded. Process it to run OCR and validation.",
    }


@router.get("/{document_id}")
def get_document(document_id: str, db: Session = Depends(get_db), session_id: str | None = None):
    document = db.get(UploadedDocument, document_id)
    if document is None or (session_id and document.session_id != session_id):
        raise HTTPException(status_code=404, detail="Document not found.")
    extraction = db.scalars(select(DocumentExtraction).where(DocumentExtraction.document_id == document.id)).first()
    from app.models import DocumentAnomaly, DocumentQualityResult, DocumentValidation

    quality = db.scalars(select(DocumentQualityResult).where(DocumentQualityResult.document_id == document.id)).first()
    anomaly = db.scalars(select(DocumentAnomaly).where(DocumentAnomaly.document_id == document.id)).first()
    validations = list(db.scalars(select(DocumentValidation).where(DocumentValidation.document_id == document.id)))
    matches = list(db.scalars(select(DocumentNameMatch).where(
        (DocumentNameMatch.left_document_id == document.id) | (DocumentNameMatch.right_document_id == document.id)
    )))

    from app.utils.masking import sanitize_mapping

    return {
        "document": {
            "id": document.id,
            "session_id": document.session_id,
            "document_key": document.document_key,
            "filename": document.original_filename,
            "file_type": document.file_type,
            "file_size": document.file_size,
            "status": document.status,
            "uploaded_at": document.uploaded_at.isoformat() if document.uploaded_at else None,
            "checklist_id": document.checklist_id,
        },
        "extraction": None if extraction is None else sanitize_mapping({
            "id": extraction.id,
            "detected_type": extraction.detected_type,
            "engine": extraction.engine,
            "confidence": extraction.confidence,
            "status": extraction.status,
            "fields": extraction.fields,
            "errors": extraction.errors,
            "warnings": extraction.warnings,
            "confirmed": extraction.confirmed,
            "raw_text": (extraction.raw_text or "")[:2000],
        }),
        "quality": None if quality is None else {
            "score": quality.score, "problems": quality.problems,
            "instructions": quality.instructions, "metrics": quality.metrics,
        },
        "anomaly": None if anomaly is None else {
            "status": anomaly.status, "indicators": anomaly.indicators, "disclaimer": anomaly.disclaimer,
        },
        "validations": [
            {"id": v.id, "rule_key": v.rule_key, "status": v.status, "severity": v.severity,
             "errors": v.errors, "warnings": v.warnings, "resolution_status": v.resolution_status}
            for v in validations
        ],
        "name_matches": [
            {"id": m.id, "left_label": m.left_label, "right_label": m.right_label,
             "status": m.status, "score": m.score, "resolution_status": m.resolution_status}
            for m in matches
        ],
    }


@router.get("/{document_id}/file")
def get_document_file(document_id: str, session_id: str, db: Session = Depends(get_db)):
    """Restricted file access — the caller must present the owning session id."""
    document = db.get(UploadedDocument, document_id)
    if document is None or document.session_id != session_id:
        raise HTTPException(status_code=404, detail="Document not found.")
    try:
        path = resolve_stored_path(document.stored_path)
    except AppError as exc:
        raise HTTPException(status_code=404, detail=exc.message) from exc
    if not path.is_file():
        raise HTTPException(status_code=404, detail="File missing.")
    media = {
        "png": "image/png", "jpg": "image/jpeg", "jpeg": "image/jpeg",
        "webp": "image/webp", "pdf": "application/pdf",
    }.get(document.file_type, "application/octet-stream")
    return FileResponse(path, media_type=media, filename=document.original_filename)


@router.post("/{document_id}/process")
def process(document_id: str, body: DocumentProcessRequest, db: Session = Depends(get_db)):
    """Run the document-intelligence pipeline (quality → OCR → validate → match)."""
    document = db.get(UploadedDocument, document_id)
    if document is None:
        raise HTTPException(status_code=404, detail="Document not found.")
    session = get_session_or_404(db, document.session_id)
    from app.utils.file_security import read_stored

    try:
        content = read_stored(document.stored_path)
    except AppError as exc:
        raise HTTPException(status_code=404, detail=exc.message) from exc

    language = body.language or session.language
    checklist_item = db.get(DocumentChecklistItem, document.checklist_id) if document.checklist_id else None

    result = process_document(
        db, document, content=content, language=language,
        consent_external_ai=body.consent_external_ai, checklist_item=checklist_item,
    )
    sync_derived_items(db, document.session_id)
    db.commit()
    return result


@router.post("/{document_id}/confirm")
def confirm_fields(document_id: str, body: DocumentConfirmRequest, db: Session = Depends(get_db)):
    """Merchant reviews and confirms (or corrects) extracted fields."""
    document = db.get(UploadedDocument, document_id)
    if document is None:
        raise HTTPException(status_code=404, detail="Document not found.")
    extraction = db.scalars(select(DocumentExtraction).where(DocumentExtraction.document_id == document.id)).first()
    if extraction is None:
        raise HTTPException(status_code=400, detail="Document has not been processed yet.")

    from app.utils.masking import sanitize_mapping

    # Merchant-provided corrections replace extracted values; Aadhaar stays masked.
    merged = dict(extraction.fields or {})
    for key, value in (body.fields or {}).items():
        if "aadhaar" in key.lower() and isinstance(value, str):
            digits = "".join(c for c in value if c.isdigit())
            if len(digits) == 12:
                value = f"XXXX-XXXX-{digits[-4:]}"
        merged[key] = value
    extraction.fields = merged  # values were masked upstream (Aadhaar etc.)
    extraction.confirmed = body.confirmed

    if body.confirmed and document.status in {"uploaded", "processing", "needs_review"}:
        errors = extraction.errors or []
        document.status = "validated" if not errors else "needs_review"
        if document.checklist_id:
            item = db.get(DocumentChecklistItem, document.checklist_id)
            if item is not None:
                item.upload_status = "validated" if not errors else "needs_review"

    db.commit()

    # Re-run cross-document name matching now that fields are (possibly) manual
    from app.agents.document_ocr import _match_names_for_document

    _match_names_for_document(db, document, extraction.fields or {}, extraction.detected_type or document.document_key)
    sync_derived_items(db, document.session_id)
    db.commit()
    record_event(db, agent="document_ocr", action="extraction_confirmed", session_id=document.session_id,
                 input_ref=f"document:{document.id}", output_summary=f"confirmed={body.confirmed}",
                 method="merchant_review", status="ok", commit=True)
    return {"document_id": document.id, "status": document.status, "fields": extraction.fields, "confirmed": extraction.confirmed}


@router.delete("/{document_id}")
def delete_document(document_id: str, db: Session = Depends(get_db), session_id: str | None = None):
    document = db.get(UploadedDocument, document_id)
    if document is None or (session_id and document.session_id != session_id):
        raise HTTPException(status_code=404, detail="Document not found.")
    session_id_owned = document.session_id
    try:
        delete_stored(document.stored_path)
    except Exception:  # noqa: BLE001
        pass
    if document.checklist_id:
        item = db.get(DocumentChecklistItem, document.checklist_id)
        if item is not None:
            item.upload_status = "not_uploaded"
            item.document_id = None
    db.delete(document)
    db.commit()
    record_event(db, agent="document_upload", action="document_deleted", session_id=session_id_owned,
                 input_ref=f"document:{document_id}", method="api", status="ok", commit=True)
    return {"status": "deleted", "document_id": document_id}
