"""Audit trail endpoints (append-only, masked)."""
from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.database import get_db
from app.services.audit_service import event_to_dict, list_events

router = APIRouter(prefix="/api/audit", tags=["audit"])


@router.get("")
def audit_list(
    db: Session = Depends(get_db),
    session_id: str | None = None,
    agent: str | None = None,
    limit: int = 100,
    offset: int = 0,
):
    rows = list_events(db, session_id=session_id, agent=agent, limit=min(limit, 500), offset=offset)
    return {
        "events": [event_to_dict(r) for r in rows],
        "note": "Audit log is append-only at the application level; PAN/Aadhaar/accounts are masked.",
    }


@router.get("/{session_id}")
def audit_for_session(session_id: str, db: Session = Depends(get_db), limit: int = 200):
    rows = list_events(db, session_id=session_id, limit=min(limit, 500))
    return {"session_id": session_id, "events": [event_to_dict(r) for r in rows]}
