"""Session management endpoints (create/list/get/patch/delete + resume)."""
from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import (
    BusinessProfile,
    ConversationMessage,
    DocumentChecklistItem,
    MerchantConversation,
    MerchantFormData,
    OnboardingSession,
    UploadedDocument,
)
from app.schemas.api import SessionCreateRequest, SessionPatchRequest, SessionResponse
from app.services.audit_service import record_event
from app.services.notification_service import notify

router = APIRouter(prefix="/api/sessions", tags=["sessions"])


def get_session_or_404(db: Session, session_id: str) -> OnboardingSession:
    session = db.get(OnboardingSession, session_id)
    if session is None:
        raise HTTPException(status_code=404, detail="Session not found.")
    return session


def _to_response(session: OnboardingSession) -> SessionResponse:
    return SessionResponse(
        id=session.id,
        language=session.language,
        stage=session.stage,
        status=session.status,
        conversation_state=session.conversation_state or {},
        created_at=session.created_at,
        last_activity=session.last_activity,
    )


@router.post("", response_model=SessionResponse, status_code=201)
def create_session(body: SessionCreateRequest, db: Session = Depends(get_db)):
    session = OnboardingSession(
        language=body.language if body.language in {"en", "hi", "hinglish", "ta", "te", "kn"} else "en",
        stage="welcome",
        status="active",
        conversation_state={"language_manual": True} if body.language else {},
        meta=(body.merchant_label and {"merchant_label": body.merchant_label}) or {},
    )
    session.meta = dict(session.meta or {})
    if body.merchant_label:
        session.meta["merchant_label"] = body.merchant_label
    session.meta.update(body.meta or {})
    db.add(session)
    db.commit()
    db.refresh(session)

    profile = BusinessProfile(session_id=session.id)
    db.add(profile)
    notify(db, "Welcome to MerchantGPT", "Start by describing your business in the chat.",
           level="info", session_id=session.id)
    record_event(db, agent="session", action="session_created", session_id=session.id,
                 method="api", status="ok")
    db.commit()
    return _to_response(session)


@router.get("", response_model=list[SessionResponse])
def list_sessions(db: Session = Depends(get_db), limit: int = 50, status: str | None = None):
    stmt = select(OnboardingSession).order_by(OnboardingSession.last_activity.desc()).limit(min(limit, 200))
    if status:
        stmt = stmt.where(OnboardingSession.status == status)
    return [_to_response(s) for s in db.scalars(stmt)]


@router.get("/{session_id}", response_model=SessionResponse)
def get_session(session_id: str, db: Session = Depends(get_db)):
    return _to_response(get_session_or_404(db, session_id))


@router.patch("/{session_id}", response_model=SessionResponse)
def patch_session(session_id: str, body: SessionPatchRequest, db: Session = Depends(get_db)):
    session = get_session_or_404(db, session_id)
    if body.language is not None:
        if body.language not in {"en", "hi", "hinglish", "ta", "te", "kn"}:
            raise HTTPException(status_code=400, detail="Unsupported language.")
        session.language = body.language
        if body.language_manual is not None:
            session.conversation_state = {**(session.conversation_state or {}), "language_manual": body.language_manual}
        elif body.language_manual is None:
            session.conversation_state = {**(session.conversation_state or {}), "language_manual": True}
    if body.stage is not None:
        session.stage = body.stage
    if body.status is not None:
        if body.status not in {"active", "paused", "completed", "deleted"}:
            raise HTTPException(status_code=400, detail="Invalid status.")
        session.status = body.status
    if body.meta is not None:
        session.meta = {**(session.meta or {}), **body.meta}
    session.last_activity = datetime.now(timezone.utc)
    db.commit()
    db.refresh(session)
    return _to_response(session)


@router.delete("/{session_id}", status_code=200)
def delete_session(session_id: str, db: Session = Depends(get_db), delete_documents: bool = True):
    """Delete a session and (optionally) its stored documents."""
    from app.utils.file_security import delete_stored

    session = get_session_or_404(db, session_id)
    documents = list(db.scalars(select(UploadedDocument).where(UploadedDocument.session_id == session_id)))
    if delete_documents:
        for doc in documents:
            try:
                delete_stored(doc.stored_path)
            except Exception:  # noqa: BLE001
                pass
    # ORM cascade removes child rows
    db.delete(session)
    db.commit()
    record_event(db, agent="session", action="session_deleted", session_id=session_id,
                 output_summary=f"documents_removed={delete_documents and len(documents)}",
                 method="api", status="ok", commit=True)
    return {"status": "deleted", "session_id": session_id, "documents_deleted": len(documents) if delete_documents else 0}


@router.get("/{session_id}/summary")
def session_summary(session_id: str, db: Session = Depends(get_db)):
    """Exportable onboarding summary (resume/export feature)."""
    from app.services.report_service import build_summary

    get_session_or_404(db, session_id)
    return build_summary(db, session_id)
