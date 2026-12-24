"""Issue Centre ('What Broke') — error event recording and retrieval.

Every entry is safe for display: no secrets, no raw identity data, no
document contents.
"""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import ErrorEvent
from app.utils.errors import ErrorCategory, friendly_error
from app.utils.masking import redact_text, sanitize_mapping


def record_error(
    db: Session,
    *,
    category: str | ErrorCategory,
    message: str,
    technical: str | None = None,
    agent: str | None = None,
    session_id: str | None = None,
    suggested_fix: str | None = None,
    language: str = "en",
    meta: dict | None = None,
    commit: bool = False,
) -> ErrorEvent:
    cat = category.value if isinstance(category, ErrorCategory) else str(category)
    friendly = friendly_error(cat, language)
    event = ErrorEvent(
        session_id=session_id,
        category=cat,
        agent=agent,
        message=redact_text(friendly.get("friendly") or message)[:2000],
        technical=redact_text(technical or message)[:2000],
        suggested_fix=suggested_fix or friendly.get("action"),
        resolution_status="open",
        meta=sanitize_mapping(meta or {}),
        timestamp=datetime.now(timezone.utc),
    )
    db.add(event)
    if commit:
        db.commit()
        db.refresh(event)
    _append_jsonl(event)
    return event


def _append_jsonl(event: ErrorEvent) -> None:
    """Mirror every issue to data/issues_log.jsonl (append-only, redacted)."""
    try:
        import json

        from app.config import get_settings

        path = get_settings().data_dir / "issues_log.jsonl"
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps({
                "timestamp": event.timestamp.isoformat() if event.timestamp else None,
                "session_id": event.session_id,
                "category": event.category,
                "agent": event.agent,
                "message": event.message,
                "technical": event.technical,
                "suggested_fix": event.suggested_fix,
                "resolution_status": event.resolution_status,
            }, ensure_ascii=False) + "\n")
    except Exception:  # noqa: BLE001 — logging must never break the request path
        pass


def list_errors(
    db: Session,
    *,
    session_id: str | None = None,
    category: str | None = None,
    status: str | None = None,
    search: str | None = None,
    limit: int = 200,
    offset: int = 0,
) -> list[ErrorEvent]:
    stmt = select(ErrorEvent).order_by(ErrorEvent.timestamp.desc())
    if session_id:
        stmt = stmt.where(ErrorEvent.session_id == session_id)
    if category:
        stmt = stmt.where(ErrorEvent.category == category)
    if status:
        stmt = stmt.where(ErrorEvent.resolution_status == status)
    if search:
        like = f"%{search}%"
        stmt = stmt.where((ErrorEvent.message.like(like)) | (ErrorEvent.technical.like(like)) | (ErrorEvent.category.like(like)))
    stmt = stmt.limit(limit).offset(offset)
    return list(db.scalars(stmt))


def set_resolution(db: Session, error_id: int, status: str, note: str | None = None) -> bool:
    if status not in {"open", "in_review", "resolved", "dismissed"}:
        return False
    event = db.get(ErrorEvent, error_id)
    if event is None:
        return False
    event.resolution_status = status
    if note:
        event.meta = {**(event.meta or {}), "resolution_note": note[:500]}
    db.commit()
    return True


def to_dict(event: ErrorEvent) -> dict:
    friendly = friendly_error(event.category, "en")
    return sanitize_mapping({
        "id": event.id,
        "timestamp": event.timestamp.isoformat() if event.timestamp else None,
        "session_id": event.session_id,
        "category": event.category,
        "agent": event.agent,
        "message": event.message,
        "technical": event.technical,
        "suggested_fix": event.suggested_fix or friendly.get("action"),
        "resolution_status": event.resolution_status,
        "meta": event.meta or {},
    })
