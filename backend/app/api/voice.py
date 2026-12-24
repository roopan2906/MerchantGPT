"""Voice endpoints: transcription (STT) and synthesis (TTS)."""
from __future__ import annotations

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.schemas.api import OkResponse
from app.services import speech_service
from app.utils.errors import AppError

router = APIRouter(prefix="/api/voice", tags=["voice"])


@router.get("/status")
def voice_status():
    return speech_service.voice_enabled()


@router.post("/transcribe")
async def transcribe(
    file: UploadFile = File(...),
    language: str = Form(default="en"),
    session_id: str | None = Form(default=None),
    db: Session = Depends(get_db),
):
    settings = get_settings()
    content = await file.read()
    if len(content) > settings.upload_max_bytes:
        raise HTTPException(status_code=413, detail="Audio file too large.")
    if not content:
        raise HTTPException(status_code=400, detail="Empty audio file.")

    # Voice recordings are processed transiently — never persisted to disk.
    try:
        result = await speech_service.transcribe(content, language=language, filename=file.filename or "audio.webm")
    except AppError as exc:
        raise HTTPException(status_code=exc.status_code, detail={
            "message": exc.message,
            "category": exc.category.value,
            "suggested_fix": exc.suggested_fix,
        }) from exc
    return result


@router.post("/synthesize")
def synthesize(body: dict, db: Session = Depends(get_db)):
    text = (body or {}).get("text", "").strip()
    language = (body or {}).get("language", "en")
    if not text:
        raise HTTPException(status_code=400, detail="No text provided.")
    try:
        audio = speech_service.synthesize(text, language=language)
    except AppError as exc:
        raise HTTPException(status_code=exc.status_code, detail={
            "message": exc.message,
            "category": exc.category.value,
            "suggested_fix": exc.suggested_fix,
            "text_fallback": text,
        }) from exc
    return Response(
        content=audio,
        media_type="audio/mpeg",
        headers={"Content-Disposition": "inline; filename=response.mp3"},
    )
