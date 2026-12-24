"""Validation endpoints: name matching, business/bank validation, readiness,
and mismatch-resolution actions."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.sessions import get_session_or_404
from app.database import get_db
from app.models import DocumentNameMatch, DocumentValidation
from app.schemas.api import NameMatchRequest, ReadinessResponse, ResolutionRequest
from app.services.name_matching_service import compare_names
from app.services.readiness_service import compute_readiness
from app.services.audit_service import record_event

router = APIRouter(prefix="/api/validation", tags=["validation"])


@router.post("/name-match")
def name_match(body: NameMatchRequest, db: Session = Depends(get_db)):
    """Compare two names (stateless) with full explanation."""
    result = compare_names(body.left_name, body.right_name, field=body.field)
    return result.as_dict()


@router.get("/name-matches/{session_id}")
def list_name_matches(session_id: str, db: Session = Depends(get_db)):
    get_session_or_404(db, session_id)
    rows = list(db.scalars(select(DocumentNameMatch).where(DocumentNameMatch.session_id == session_id)))
    return {
        "session_id": session_id,
        "matches": [
            {
                "id": r.id,
                "left_label": r.left_label,
                "right_label": r.right_label,
                "left_name": r.left_name,
                "right_name": r.right_name,
                "left_normalized": r.left_normalized,
                "right_normalized": r.right_normalized,
                "score": r.score,
                "status": r.status,
                "reason": r.reason,
                "suggested_action": r.suggested_action,
                "resolution_status": r.resolution_status,
                "resolution_note": r.resolution_note,
            }
            for r in rows
        ],
    }


@router.patch("/name-matches/{match_id}/resolution")
def resolve_name_match(match_id: int, body: ResolutionRequest, db: Session = Depends(get_db)):
    row = db.get(DocumentNameMatch, match_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Match not found.")
    row.resolution_status = body.resolution_status
    row.resolution_note = body.note
    db.commit()
    record_event(db, agent="name_matching", action="mismatch_resolution",
                 session_id=row.session_id, input_ref=f"match:{match_id}",
                 output_summary=f"resolution={body.resolution_status}",
                 method="merchant_action", status="ok", commit=True)
    return {"id": row.id, "resolution_status": row.resolution_status, "resolution_note": row.resolution_note}


@router.patch("/validations/{validation_id}/resolution")
def resolve_validation(validation_id: str, body: ResolutionRequest, db: Session = Depends(get_db)):
    row = db.get(DocumentValidation, validation_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Validation issue not found.")
    row.resolution_status = body.resolution_status
    row.resolution_note = body.note
    db.commit()
    return {"id": row.id, "resolution_status": row.resolution_status}


@router.get("/issues/{session_id}")
def list_issues(session_id: str, db: Session = Depends(get_db)):
    """Smart Mismatch Resolution Centre — all document inconsistencies."""
    get_session_or_404(db, session_id)
    matches = list(db.scalars(select(DocumentNameMatch).where(DocumentNameMatch.session_id == session_id)))
    validations = list(db.scalars(select(DocumentValidation).where(DocumentValidation.session_id == session_id)))

    issues: list[dict] = []
    for m in matches:
        if m.status == "match" and m.resolution_status == "resolved":
            continue
        issues.append({
            "type": "name_match",
            "id": m.id,
            "title": f"{m.left_label} ↔ {m.right_label}: {m.status.replace('_', ' ')}",
            "original_values": {"left": m.left_name, "right": m.right_name},
            "why_it_matters": "Payment partners verify that the PAN holder and bank account owner are the same person.",
            "explanation": m.reason,
            "suggested_correction": m.suggested_action,
            "severity": "error" if m.status == "mismatch" else "warning",
            "resolution_status": m.resolution_status,
            "resolution_note": m.resolution_note,
        })
    for v in validations:
        if v.status == "pass":
            continue
        issues.append({
            "type": "document_validation",
            "id": v.id,
            "title": f"{v.rule_key}: {v.status}",
            "original_values": {"errors": v.errors, "warnings": v.warnings},
            "why_it_matters": "Validation rules ensure the submitted information is complete and correctly formatted.",
            "explanation": (v.warnings or v.errors or [{}])[0].get("detail", ""),
            "suggested_correction": (v.friendly or {}).get("action", "Check the document and re-upload if needed."),
            "severity": v.severity,
            "resolution_status": v.resolution_status,
            "resolution_note": v.resolution_note,
        })
    return {"session_id": session_id, "issues": issues, "open_count": sum(1 for i in issues if i["resolution_status"] == "open")}


@router.post("/business")
def validate_business(body: dict, db: Session = Depends(get_db)):
    """Deterministic business-profile validation (stateless)."""
    errors: list[str] = []
    warnings: list[str] = []
    if not body.get("category"):
        errors.append("Business category is missing.")
    if not body.get("entity_type"):
        errors.append("Entity type is missing.")
    if not body.get("city") and not body.get("state"):
        warnings.append("No location detected.")
    if body.get("monthly_revenue") is None and body.get("annual_revenue") is None:
        warnings.append("Revenue not provided — GST guidance cannot be indicated.")
    return {"valid": not errors, "errors": errors, "warnings": warnings}


@router.post("/bank")
def validate_bank(body: dict, db: Session = Depends(get_db)):
    """Deterministic bank-detail validation (stateless)."""
    import re

    errors: list[dict] = []
    warnings: list[dict] = []
    ifsc = (body.get("ifsc") or "").strip().upper()
    account = (body.get("account_number") or "").strip()
    name = (body.get("account_holder_name") or "").strip()
    pan_name = (body.get("pan_holder_name") or "").strip()

    if not ifsc:
        errors.append({"field": "ifsc", "message": "IFSC is required."})
    elif not re.fullmatch(r"[A-Z]{4}0[A-Z0-9]{6}", ifsc):
        errors.append({"field": "ifsc", "message": "IFSC must be 4 letters + 0 + 6 characters (11 total)."})

    if not account:
        errors.append({"field": "account_number", "message": "Account number is required."})
    elif not account.isdigit() or not (6 <= len(account) <= 18):
        errors.append({"field": "account_number", "message": "Account number should be 6–18 digits."})

    if not name:
        warnings.append({"field": "account_holder_name", "message": "Account holder name not provided."})
    elif pan_name:
        from app.services.name_matching_service import compare_names

        cmp_result = compare_names(pan_name, name)
        if cmp_result.status in {"mismatch", "manual_review"}:
            warnings.append({
                "field": "name_match",
                "message": cmp_result.reason,
                "score": cmp_result.score,
                "status": cmp_result.status,
            })
    return {"valid": not errors, "errors": errors, "warnings": warnings}


@router.get("/readiness/{session_id}", response_model=ReadinessResponse)
def readiness(session_id: str, db: Session = Depends(get_db)):
    get_session_or_404(db, session_id)
    return ReadinessResponse(**compute_readiness(db, session_id))
