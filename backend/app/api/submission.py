"""Test-mode submission endpoints (simulated — clearly labelled)."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.sessions import get_session_or_404
from app.database import get_db
from app.models import MerchantFormData, SubmissionAttempt
from app.schemas.api import SubmissionRequest
from app.services.audit_service import record_event
from app.services.notification_service import notify
from app.services.razorpay_service import (
    ERROR_CATEGORIES,
    mask_payload,
    prepare_payload,
    submit_test,
    validate_payload,
)

router = APIRouter(prefix="/api/submission", tags=["submission"])

_MODE_DISCLAIMER = (
    "TEST MODE ONLY. This simulates an onboarding submission locally. "
    "It does NOT create a real Razorpay (or any) merchant account."
)


@router.get("/status")
def submission_status():
    return {
        "mode": "test",
        "simulated": True,
        "disclaimer": _MODE_DISCLAIMER,
        "error_categories": [c.value for c in ERROR_CATEGORIES],
    }


@router.post("/test")
def submit(body: SubmissionRequest, db: Session = Depends(get_db)):
    session = get_session_or_404(db, body.session_id)
    form = db.scalars(select(MerchantFormData).where(MerchantFormData.session_id == body.session_id)).first()
    if form is None or not form.data:
        raise HTTPException(status_code=400, detail="No compiled form. Complete Review & Submit first.")
    if not form.confirmed:
        raise HTTPException(status_code=409, detail="Confirm the form before submitting.")

    profile = form.data
    payload = prepare_payload(profile, profile)

    # Pre-flight payload validation is surfaced to the merchant
    pre_problems = validate_payload(payload)

    from app.utils.errors import ErrorCategory

    force = None
    if body.force_error:
        try:
            force = ErrorCategory(body.force_error)
        except ValueError:
            raise HTTPException(status_code=400, detail=f"Unknown error category. Allowed: {[c.value for c in ERROR_CATEGORIES]}")

    result = submit_test(payload, transient_failures=body.transient_failures, force_error=force)

    attempt = SubmissionAttempt(
        session_id=body.session_id,
        form_id=form.id,
        mode="test",
        payload=mask_payload(payload),
        status=result.status,
        error_category=result.error_category,
        error_message=result.error_message,
        response=result.response,
        attempt_count=result.attempt_count,
        retryable=result.error_category in {"rate_limit", "service_unavailable"} if result.error_category else False,
        simulated=True,
    )
    db.add(attempt)
    db.commit()
    db.refresh(attempt)

    if result.status == "succeeded":
        session.stage = "completed"
        session.status = "completed"
        db.commit()
        notify(db, "Test submission succeeded", "Your simulated onboarding submission was acknowledged (TEST MODE).",
               level="success", session_id=body.session_id, commit=True)
    else:
        notify(db, "Test submission failed", result.friendly_message,
               level="error", session_id=body.session_id, commit=True)

    record_event(
        db, agent="razorpay_service", action="test_submission",
        session_id=body.session_id, input_ref=f"attempt:{attempt.id}",
        output_summary=f"status={result.status}, category={result.error_category}, attempts={result.attempt_count}",
        method="simulated_test_mode", status="ok" if result.status == "succeeded" else "error",
        error_category=result.error_category, commit=True,
    )

    if result.status == "failed" and result.error_category in {"ocr_failure"}:
        pass  # categories are already recorded above

    return {
        "attempt_id": attempt.id,
        "submission": result.as_dict(),
        "payload_preview": mask_payload(payload),
        "pre_validation_problems": pre_problems,
        "disclaimer": _MODE_DISCLAIMER,
    }


@router.get("/history")
def history(db: Session = Depends(get_db), session_id: str | None = None, limit: int = 50):
    stmt = select(SubmissionAttempt).order_by(SubmissionAttempt.created_at.desc()).limit(min(limit, 200))
    if session_id:
        stmt = stmt.where(SubmissionAttempt.session_id == session_id)
    rows = list(db.scalars(stmt))
    return {
        "disclaimer": _MODE_DISCLAIMER,
        "attempts": [
            {
                "id": r.id,
                "session_id": r.session_id,
                "mode": r.mode,
                "status": r.status,
                "error_category": r.error_category,
                "error_message": r.error_message,
                "attempt_count": r.attempt_count,
                "retryable": r.retryable,
                "simulated": r.simulated,
                "created_at": r.created_at.isoformat() if r.created_at else None,
            }
            for r in rows
        ],
    }


@router.get("/{submission_id}")
def get_submission(submission_id: str, db: Session = Depends(get_db)):
    row = db.get(SubmissionAttempt, submission_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Submission not found.")
    return {
        "id": row.id,
        "session_id": row.session_id,
        "mode": row.mode,
        "status": row.status,
        "error_category": row.error_category,
        "error_message": row.error_message,
        "attempt_count": row.attempt_count,
        "simulated": row.simulated,
        "payload": row.payload,
        "response": row.response,
        "created_at": row.created_at.isoformat() if row.created_at else None,
        "disclaimer": _MODE_DISCLAIMER,
    }
