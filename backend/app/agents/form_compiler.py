"""Agent 4 — Merchant Form Compiler.

Combines Business Identification output, Document Advisor checklist, OCR
extractions and merchant confirmations into a MerchantFormData object, then
runs deterministic validation (required fields, formats, entity consistency,
document availability, name-match warnings).
"""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import (
    BusinessProfile,
    DocumentChecklistItem,
    DocumentExtraction,
    DocumentNameMatch,
    MerchantFormData,
    UploadedDocument,
)
from app.services.name_matching_service import compare_names


def compile_form(db: Session, session_id: str) -> MerchantFormData:
    profile = db.scalars(select(BusinessProfile).where(BusinessProfile.session_id == session_id)).first()
    checklist = list(db.scalars(select(DocumentChecklistItem).where(DocumentChecklistItem.session_id == session_id)))
    documents = list(db.scalars(select(UploadedDocument).where(UploadedDocument.session_id == session_id)))
    matches = list(db.scalars(select(DocumentNameMatch).where(DocumentNameMatch.session_id == session_id)))

    extractions: dict[str, dict] = {}
    for doc in documents:
        ext = db.scalars(select(DocumentExtraction).where(DocumentExtraction.document_id == doc.id)).first()
        if ext is not None:
            extractions[doc.document_key] = {"fields": ext.fields or {}, "confidence": ext.confidence, "status": ext.status}

    def _fields(key: str) -> dict:
        return (extractions.get(key) or {}).get("fields", {})

    pan_fields = _fields("personal_pan") or _fields("business_pan") or _fields("pan")
    bank_fields = _fields("bank_proof") or _fields("bank_statement")
    gst_fields = _fields("gst_certificate")
    aadhaar_fields = _fields("aadhaar")

    data: dict = {
        "business_name": (profile.business_name if profile else None),
        "legal_name": (profile.legal_name if profile else None) or (gst_fields.get("legal_name")) or (profile.business_name if profile else None),
        "category": profile.category if profile else None,
        "entity_type": profile.entity_type if profile else None,
        "description": profile.description if profile else None,
        "mcc_recommendation": (profile.mcc_recommendation if profile else None) or {},
        "gst_guidance": (profile.gst_guidance if profile else None) or {},
        "location": {"city": profile.city if profile else None, "state": profile.state if profile else None},
        "monthly_revenue": profile.monthly_revenue if profile else None,
        "annual_revenue": profile.annual_revenue if profile else None,
        "presence": profile.presence if profile else None,
        "sales_channel": profile.sales_channel if profile else None,
        # PAN
        "pan_number": pan_fields.get("pan_number"),
        "pan_holder_name": pan_fields.get("holder_name"),
        # Aadhaar (masked only)
        "aadhaar_masked": aadhaar_fields.get("aadhaar_masked"),
        # Bank (raw account number is masked in UI/logs via form_to_dict;
        # it is required by the test-mode submission workflow)
        "account_number": bank_fields.get("account_number"),
        "account_last4": bank_fields.get("account_last4"),
        "ifsc": bank_fields.get("ifsc"),
        "bank_name": bank_fields.get("bank_name"),
        "account_holder_name": bank_fields.get("holder_name"),
        # GST
        "gstin": gst_fields.get("gstin"),
        "gst_trade_name": gst_fields.get("trade_name"),
        # Contact
        "contact_phone": profile.contact_phone if profile else None,
        "contact_email": profile.contact_email if profile else None,
        # References
        "document_references": [
            {"document_key": d.document_key, "document_id": d.id, "status": d.status}
            for d in documents
        ],
        "rule_versions": {
            item.document_key: item.rule_version for item in checklist if item.rule_version
        },
    }

    errors: list[dict] = []
    warnings: list[dict] = []

    # --- Required fields ---
    required_fields = {
        "business_name": "Business name",
        "category": "Business category",
        "entity_type": "Entity type",
        "description": "Business description",
        "location.city": "City",
        "location.state": "State",
        "pan_number": "PAN number",
        "pan_holder_name": "PAN holder name",
        "ifsc": "IFSC code",
        "account_holder_name": "Account holder name",
    }

    def _get(path: str):
        node = data
        for part in path.split("."):
            node = node.get(part) if isinstance(node, dict) else None
            if node is None:
                return None
        return node

    for path, label in required_fields.items():
        if not _get(path):
            errors.append({"field": path, "code": "missing_required_field", "message": f"{label} is missing."})

    # Account number is required for submission but stored carefully
    if not data.get("account_number") and not data.get("account_last4"):
        errors.append({"field": "account_number", "code": "missing_required_field", "message": "Bank account number is missing."})

    # --- Format validation ---
    import re

    if data.get("pan_number") and not re.fullmatch(r"[A-Z]{5}[0-9]{4}[A-Z]", str(data["pan_number"]).upper()):
        errors.append({"field": "pan_number", "code": "pan_format", "message": "PAN format is invalid."})
    if data.get("ifsc") and not re.fullmatch(r"[A-Z]{4}0[A-Z0-9]{6}", str(data["ifsc"]).upper()):
        errors.append({"field": "ifsc", "code": "ifsc_format", "message": "IFSC format is invalid."})
    if data.get("gstin") and not re.fullmatch(r"[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z]", str(data["gstin"]).upper()):
        errors.append({"field": "gstin", "code": "gstin_format", "message": "GSTIN format is invalid."})
    if data.get("contact_phone") and not re.fullmatch(r"[6-9][0-9]{9}", str(data["contact_phone"])):
        warnings.append({"field": "contact_phone", "code": "phone_format", "message": "Phone number looks unusual."})

    # --- Entity consistency ---
    entity = data.get("entity_type")
    doc_keys = {d.document_key for d in documents}
    # Checklist items already satisfied (uploaded OR derived/synced) are not missing
    satisfied = {
        i.document_key for i in checklist
        if i.upload_status in {"uploaded", "processing", "validated", "needs_review"}
    }
    required_doc_keys = {i.document_key for i in checklist if i.status == "required"}
    missing_docs = sorted(required_doc_keys - doc_keys - satisfied)
    for key in missing_docs:
        item = next((i for i in checklist if i.document_key == key), None)
        errors.append({
            "field": f"documents.{key}",
            "code": "missing_document",
            "message": f"Required document not uploaded: {item.document_name if item else key}.",
        })

    if entity == "partnership" and "partnership_deed" not in doc_keys:
        warnings.append({"field": "entity_type", "code": "entity_doc_mismatch",
                         "message": "Entity type is partnership but no partnership deed was uploaded."})
    if entity in {"private_limited", "public_limited"} and "incorporation_certificate" not in doc_keys:
        warnings.append({"field": "entity_type", "code": "entity_doc_mismatch",
                         "message": "Company entity selected but incorporation certificate is missing."})

    # --- Name-match warnings ---
    for m in matches:
        if m.status == "mismatch" and m.resolution_status not in {"resolved", "dismissed"}:
            warnings.append({
                "field": "name_match",
                "code": "identity_mismatch",
                "message": f"Name mismatch between {m.left_label} and {m.right_label} needs resolution.",
            })
        elif m.status == "manual_review" and m.resolution_status not in {"resolved", "dismissed"}:
            warnings.append({
                "field": "name_match",
                "code": "name_review",
                "message": f"Possible name difference between {m.left_label} and {m.right_label} needs confirmation.",
            })

    # Cross-check PAN name vs bank name directly (always)
    if data.get("pan_holder_name") and data.get("account_holder_name"):
        cmp_result = compare_names(data["pan_holder_name"], data["account_holder_name"])
        if cmp_result.status in {"mismatch", "manual_review"}:
            warnings.append({
                "field": "pan_vs_bank",
                "code": "identity_mismatch",
                "message": cmp_result.reason,
                "score": cmp_result.score,
            })

    # --- Classification consistency ---
    if data.get("category") is None:
        errors.append({"field": "category", "code": "missing_required_field", "message": "Business category not identified."})

    status = "ready" if not errors else "needs_fixes"
    validation = {
        "errors": errors,
        "warnings": warnings,
        "checked_at": datetime.now(timezone.utc).isoformat(),
        "required_fields": list(required_fields.keys()),
        "missing_documents": missing_docs,
    }

    form = db.scalars(select(MerchantFormData).where(MerchantFormData.session_id == session_id)).first()
    if form is None:
        form = MerchantFormData(session_id=session_id)
        db.add(form)
    else:
        form.version += 1
    form.data = data
    form.validation = validation
    form.status = status
    db.commit()
    db.refresh(form)
    return form


def form_to_dict(form: MerchantFormData) -> dict:
    """Form payload for the review screen (sensitive values masked)."""
    from app.utils.masking import mask_account_number, mask_pan

    data = dict(form.data or {})
    masked = dict(data)
    if masked.get("pan_number"):
        masked["pan_number_display"] = mask_pan(masked["pan_number"])
        masked.pop("pan_number", None)
    if masked.get("account_number"):
        masked["account_number_display"] = mask_account_number(masked["account_number"])
        masked.pop("account_number", None)
    if masked.get("ifsc"):
        masked["ifsc_display"] = masked["ifsc"][:4] + "*****" + masked["ifsc"][-2:] if len(masked["ifsc"]) == 11 else masked["ifsc"]
        masked.pop("ifsc", None)
    return {
        "id": form.id,
        "session_id": form.session_id,
        "status": form.status,
        "version": form.version,
        "confirmed": form.confirmed,
        "confirmed_at": form.confirmed_at.isoformat() if form.confirmed_at else None,
        "data": masked,
        "validation": form.validation,
        "updated_at": form.updated_at.isoformat() if form.updated_at else None,
    }
