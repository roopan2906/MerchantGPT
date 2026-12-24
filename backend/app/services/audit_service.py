"""Audit trail service.

Writes to two sinks:
1. `data/audit_log.jsonl` — append-only JSON Lines file
2. `audit_events` table — queryable history for the dashboard

All payloads pass through masking before persistence; the log never contains
raw PAN/Aadhaar numbers, full account numbers or credentials.
"""
from __future__ import annotations

import json
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.models import AuditEvent
from app.utils.masking import redact_text, sanitize_mapping


def record_event(
    db: Session,
    *,
    agent: str,
    action: str,
    session_id: str | None = None,
    input_ref: str | None = None,
    output_summary: str | None = None,
    method: str | None = None,
    confidence: float | None = None,
    status: str = "ok",
    error_category: str | None = None,
    commit: bool = False,
) -> AuditEvent:
    """Persist one audit event (DB + append-only JSONL)."""
    summary = redact_text(output_summary)[:2000] if output_summary else None
    ref = redact_text(input_ref)[:255] if input_ref else None

    event = AuditEvent(
        session_id=session_id,
        agent=agent,
        action=action,
        input_ref=ref,
        output_summary=summary,
        method=method,
        confidence=confidence,
        status=status,
        error_category=error_category,
        timestamp=datetime.now(timezone.utc),
    )
    db.add(event)
    if commit:
        db.commit()
        db.refresh(event)

    _append_jsonl({
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "session_id": session_id,
        "agent": agent,
        "action": action,
        "input_ref": ref,
        "output_summary": summary,
        "method": method,
        "confidence": confidence,
        "status": status,
        "error_category": error_category,
    })
    return event


def _append_jsonl(entry: dict) -> None:
    settings = get_settings()
    try:
        path = settings.audit_log_path
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(entry, ensure_ascii=False) + "\n")
    except OSError:
        # Audit file writing must never break the main flow
        pass


def list_events(
    db: Session,
    session_id: str | None = None,
    agent: str | None = None,
    limit: int = 200,
    offset: int = 0,
) -> list[AuditEvent]:
    stmt = select(AuditEvent).order_by(AuditEvent.timestamp.desc())
    if session_id:
        stmt = stmt.where(AuditEvent.session_id == session_id)
    if agent:
        stmt = stmt.where(AuditEvent.agent == agent)
    stmt = stmt.limit(limit).offset(offset)
    return list(db.scalars(stmt))


def event_to_dict(event: AuditEvent) -> dict:
    return sanitize_mapping({
        "id": event.id,
        "timestamp": event.timestamp.isoformat() if event.timestamp else None,
        "session_id": event.session_id,
        "agent": event.agent,
        "action": event.action,
        "input_ref": event.input_ref,
        "output_summary": event.output_summary,
        "method": event.method,
        "confidence": event.confidence,
        "status": event.status,
        "error_category": event.error_category,
    })
