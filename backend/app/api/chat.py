"""Chat + language detection endpoints."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.sessions import get_session_or_404
from app.agents.conversational_agent import handle_message
from app.database import get_db
from app.models import ConversationMessage, MerchantConversation
from app.schemas.api import ChatRequest, ChatResponse, LanguageDetectRequest
from app.services.language_service import SUPPORTED_LANGUAGES, detect_language

router = APIRouter(prefix="/api/chat", tags=["chat"])


@router.post("", response_model=ChatResponse)
def chat(body: ChatRequest, db: Session = Depends(get_db)):
    session = get_session_or_404(db, body.session_id)
    if session.status == "deleted":
        raise HTTPException(status_code=410, detail="Session was deleted.")
    try:
        result = handle_message(db, session, body.message, manual_language=body.language)
    except Exception as exc:  # noqa: BLE001 — central handling
        from app.services.error_service import record_error

        record_error(db, category="ai_api_failure", agent="conversational_agent",
                     message="Chat handling failed.", technical=str(exc)[:500],
                     session_id=body.session_id, commit=True)
        raise HTTPException(status_code=500, detail="Message handling failed. Please retry.") from exc
    return ChatResponse(**result)


@router.get("/{session_id}")
def get_history(session_id: str, db: Session = Depends(get_db), limit: int = 200):
    get_session_or_404(db, session_id)
    conv = db.scalars(
        select(MerchantConversation).where(MerchantConversation.session_id == session_id)
        .order_by(MerchantConversation.created_at.desc())
    ).first()
    if conv is None:
        return {"session_id": session_id, "messages": []}
    messages = db.scalars(
        select(ConversationMessage).where(ConversationMessage.conversation_id == conv.id)
        .order_by(ConversationMessage.created_at.asc()).limit(limit)
    )
    return {
        "session_id": session_id,
        "conversation_id": conv.id,
        "messages": [
            {
                "id": m.id,
                "role": m.role,
                "content": m.content,
                "language": m.language,
                "agent": m.agent,
                "meta": m.meta or {},
                "created_at": m.created_at.isoformat() if m.created_at else None,
            }
            for m in messages
        ],
    }


@router.post("/detect-language")
def detect(body: LanguageDetectRequest):
    result = detect_language(body.text)
    return result.as_dict() | {"supported": SUPPORTED_LANGUAGES}
