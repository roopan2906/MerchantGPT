"""Dashboard endpoints: overview, analytics, error distribution (real data)."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends
from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import (
    AuditEvent,
    BusinessProfile,
    DocumentChecklistItem,
    DocumentNameMatch,
    ErrorEvent,
    NotificationEvent,
    OnboardingSession,
    SubmissionAttempt,
    UploadedDocument,
)
from app.services.notification_service import list_notifications, mark_read, to_dict, unread_count

router = APIRouter(prefix="/api/dashboard", tags=["dashboard"])


@router.get("/overview")
def overview(db: Session = Depends(get_db)):
    total_sessions = db.scalar(select(func.count()).select_from(OnboardingSession)) or 0
    completed = db.scalar(select(func.count()).select_from(OnboardingSession).where(OnboardingSession.status == "completed")) or 0
    pending = db.scalar(select(func.count()).select_from(OnboardingSession).where(OnboardingSession.status.in_(["active", "paused"]))) or 0
    documents = db.scalar(select(func.count()).select_from(UploadedDocument)) or 0
    validated = db.scalar(select(func.count()).select_from(UploadedDocument).where(UploadedDocument.status == "validated")) or 0
    needs_review = db.scalar(select(func.count()).select_from(UploadedDocument).where(UploadedDocument.status == "needs_review")) or 0
    mismatches = db.scalar(select(func.count()).select_from(DocumentNameMatch).where(DocumentNameMatch.status.in_(["mismatch", "manual_review"]))) or 0
    checklist_done = db.scalar(
        select(func.count()).select_from(DocumentChecklistItem).where(DocumentChecklistItem.upload_status.in_(["validated", "needs_review"]))
    ) or 0
    checklist_total = db.scalar(select(func.count()).select_from(DocumentChecklistItem)) or 0

    # Average readiness from compiled forms / profile-based calc for active sessions
    from app.services.readiness_service import compute_readiness

    scores = []
    for s in db.scalars(select(OnboardingSession).where(OnboardingSession.status != "deleted").limit(100)):
        try:
            scores.append(compute_readiness(db, s.id)["overall"])
        except Exception:  # noqa: BLE001
            continue
    avg_readiness = round(sum(scores) / len(scores), 1) if scores else 0.0

    validation_success = round(100.0 * validated / documents, 1) if documents else 0.0

    return {
        "total_sessions": total_sessions,
        "completed_sessions": completed,
        "pending_sessions": pending,
        "documents_processed": documents,
        "documents_validated": validated,
        "documents_needs_review": needs_review,
        "validation_success_rate": validation_success,
        "mismatch_count": mismatches,
        "checklist_completion": round(100.0 * checklist_done / checklist_total, 1) if checklist_total else 0.0,
        "average_onboarding_readiness": avg_readiness,
        "agent_performance": _agent_performance(db),
        "generated_at": datetime.now(timezone.utc).isoformat(),
    }


def _agent_performance(db: Session) -> list[dict]:
    rows = db.execute(
        select(AuditEvent.agent, func.count(), func.sum(case((AuditEvent.status == "ok", 1), else_=0)))
        .group_by(AuditEvent.agent)
    ).all()
    out = []
    for agent, total, ok in rows:
        out.append({
            "agent": agent or "system",
            "executions": total,
            "successes": int(ok or 0),
            "success_rate": round(100.0 * (ok or 0) / total, 1) if total else 0.0,
        })
    return sorted(out, key=lambda x: -x["executions"])


@router.get("/analytics")
def analytics(db: Session = Depends(get_db)):
    """All charts are computed from actual records — never invented values."""
    # Business category pie
    category_rows = db.execute(
        select(BusinessProfile.category, func.count()).where(BusinessProfile.category.isnot(None)).group_by(BusinessProfile.category)
    ).all()
    # Entity type bar
    entity_rows = db.execute(
        select(BusinessProfile.entity_type, func.count()).where(BusinessProfile.entity_type.isnot(None)).group_by(BusinessProfile.entity_type)
    ).all()
    # Document status distribution
    doc_status_rows = db.execute(
        select(UploadedDocument.status, func.count()).group_by(UploadedDocument.status)
    ).all()
    checklist_status_rows = db.execute(
        select(DocumentChecklistItem.upload_status, func.count()).group_by(DocumentChecklistItem.upload_status)
    ).all()
    # Error category distribution
    error_rows = db.execute(
        select(ErrorEvent.category, func.count()).group_by(ErrorEvent.category)
    ).all()
    # Session completion trend (last 14 days)
    since = datetime.now(timezone.utc) - timedelta(days=14)
    trend_rows = db.execute(
        select(func.date(OnboardingSession.created_at), func.count())
        .where(OnboardingSession.created_at >= since)
        .group_by(func.date(OnboardingSession.created_at))
        .order_by(func.date(OnboardingSession.created_at))
    ).all()
    # Submission outcomes
    submission_rows = db.execute(
        select(SubmissionAttempt.status, func.count()).group_by(SubmissionAttempt.status)
    ).all()
    # Audit by agent
    audit_rows = db.execute(
        select(AuditEvent.agent, func.count()).group_by(AuditEvent.agent)
    ).all()

    from app.data.taxonomy import TAXONOMY

    display = {e["key"]: e.get("name", {}).get("en", e["key"]) for e in TAXONOMY}

    return {
        "category_pie": [{"category": k, "label": display.get(k, k), "count": v} for k, v in category_rows],
        "entity_bar": [{"entity_type": k, "count": v} for k, v in entity_rows],
        "document_status": [{"status": k, "count": v} for k, v in doc_status_rows],
        "checklist_status": [{"status": k, "count": v} for k, v in checklist_status_rows],
        "error_categories": [{"category": k, "count": v} for k, v in error_rows],
        "session_trend": [{"date": str(d), "count": v} for d, v in trend_rows],
        "submission_outcomes": [{"status": k, "count": v} for k, v in submission_rows],
        "agent_executions": [{"agent": k or "system", "count": v} for k, v in audit_rows],
    }


@router.get("/errors")
def errors(db: Session = Depends(get_db), limit: int = 100, category: str | None = None):
    from app.services.error_service import list_errors, to_dict

    rows = list_errors(db, category=category, limit=limit)
    counts = db.execute(select(ErrorEvent.category, func.count()).group_by(ErrorEvent.category)).all()
    return {
        "errors": [to_dict(r) for r in rows],
        "category_counts": [{"category": k, "count": v} for k, v in counts],
    }


# ---------------------------------------------------------------- notifications
@router.get("/notifications")
def notifications(db: Session = Depends(get_db), session_id: str | None = None, unread_only: bool = False):
    rows = list_notifications(db, session_id=session_id, unread_only=unread_only)
    return {
        "notifications": [to_dict(r) for r in rows],
        "unread": unread_count(db, session_id=session_id),
    }


@router.post("/notifications/{notification_id}/read")
def read_notification(notification_id: int, db: Session = Depends(get_db)):
    ok = mark_read(db, notification_id)
    return {"status": "ok" if ok else "not_found"}
