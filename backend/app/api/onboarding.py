"""Onboarding status / review / confirm endpoints."""
from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.sessions import get_session_or_404
from app.agents.form_compiler import compile_form, form_to_dict
from app.database import get_db
from app.models import BusinessProfile, DocumentChecklistItem, MerchantFormData, OnboardingSession, UploadedDocument
from app.schemas.api import ConfirmRequest, ReviewRequest
from app.services.audit_service import record_event
from app.services.notification_service import notify
from app.services.readiness_service import compute_readiness

router = APIRouter(prefix="/api/onboarding", tags=["onboarding"])


@router.get("/{session_id}/status")
def status(session_id: str, db: Session = Depends(get_db)):
    session = get_session_or_404(db, session_id)
    profile = db.scalars(select(BusinessProfile).where(BusinessProfile.session_id == session_id)).first()
    checklist = list(db.scalars(select(DocumentChecklistItem).where(DocumentChecklistItem.session_id == session_id)))
    documents = list(db.scalars(select(UploadedDocument).where(UploadedDocument.session_id == session_id)))
    form = db.scalars(select(MerchantFormData).where(MerchantFormData.session_id == session_id)).first()
    readiness = compute_readiness(db, session_id)

    stages = [
        {"key": "welcome", "label": "Welcome"},
        {"key": "extracting", "label": "Business profile"},
        {"key": "profile_ready", "label": "Documents"},
        {"key": "documents", "label": "Upload & validate"},
        {"key": "review", "label": "Review & submit"},
        {"key": "completed", "label": "Completed"},
    ]
    stage_order = ["welcome", "extracting", "profile_ready", "documents", "review", "completed"]
    current = session.stage
    if current in {"paused"}:
        current = "extracting"

    return {
        "session_id": session_id,
        "stage": session.stage,
        "stage_index": stage_order.index(current) if current in stage_order else 0,
        "stages": stages,
        "status": session.status,
        "language": session.language,
        "has_profile": bool(profile and (profile.category or profile.description)),
        "profile_complete": bool(profile and profile.category and profile.entity_type and profile.city),
        "checklist_items": len(checklist),
        "documents_uploaded": len(documents),
        "documents_validated": sum(1 for d in documents if d.status == "validated"),
        "form_status": form.status if form else "absent",
        "form_confirmed": bool(form and form.confirmed),
        "readiness": readiness,
        "last_activity": session.last_activity.isoformat() if session.last_activity else None,
    }


@router.post("/{session_id}/review")
def review(session_id: str, body: ReviewRequest, db: Session = Depends(get_db)):
    """Compile the merchant form and produce the review payload."""
    session = get_session_or_404(db, session_id)
    form = compile_form(db, session_id)
    session.stage = "review"
    if body.notes:
        session.meta = {**(session.meta or {}), "review_notes": body.notes[:500]}
    db.commit()

    record_event(db, agent="form_compiler", action="form_compiled", session_id=session_id,
                 input_ref=f"form:{form.id}", output_summary=f"status={form.status}, "
                 f"errors={len((form.validation or {}).get('errors', []))}, "
                 f"warnings={len((form.validation or {}).get('warnings', []))}",
                 method="deterministic", status="ok" if form.status == "ready" else "warn", commit=True)

    if form.status != "ready":
        notify(db, "Form needs fixes", f"{len((form.validation or {}).get('errors', []))} issue(s) must be fixed before submission.",
               level="warning", session_id=session_id, commit=True)

    return {
        "session_id": session_id,
        "form": form_to_dict(form),
        "readiness": compute_readiness(db, session_id),
    }


@router.post("/{session_id}/confirm")
def confirm(session_id: str, body: ConfirmRequest, db: Session = Depends(get_db)):
    session = get_session_or_404(db, session_id)
    form = db.scalars(select(MerchantFormData).where(MerchantFormData.session_id == session_id)).first()
    if form is None:
        raise HTTPException(status_code=400, detail="Compile the form first (POST /review).")
    if not body.confirmed:
        form.status = "draft"
        db.commit()
        return {"session_id": session_id, "form": form_to_dict(form), "confirmed": False}

    errors = (form.validation or {}).get("errors", [])
    if errors:
        raise HTTPException(status_code=409, detail={
            "message": "Form has blocking issues and cannot be confirmed.",
            "errors": errors,
        })

    form.confirmed = True
    form.status = "confirmed"
    form.confirmed_at = datetime.now(timezone.utc)
    session.stage = "review"
    db.commit()

    record_event(db, agent="form_compiler", action="form_confirmed", session_id=session_id,
                 input_ref=f"form:{form.id}", method="merchant_review", status="ok", commit=True)
    notify(db, "Form confirmed", "You can now submit in Test Mode.",
           level="success", session_id=session_id, commit=True)

    return {"session_id": session_id, "form": form_to_dict(form), "confirmed": True}
