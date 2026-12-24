"""Speech services: speech-to-text (Whisper) and text-to-speech (gTTS).

Both degrade gracefully: when no engine/network is available the API returns a
clear `voice_unavailable` error and the UI falls back to text (per spec §5).
Audio recordings are processed transiently and never persisted.
"""
from __future__ import annotations

import structlog

from app.config import get_settings
from app.utils.errors import AppError, ErrorCategory

logger = structlog.get_logger(__name__)

_GTTS_LANG = {
    "en": "en", "hi": "hi", "ta": "ta", "te": "te", "kn": "kn",
    "hinglish": "hi",  # romanised Hindi — gTTS has no hinglish voice
}

_WHISPER_LANG = {
    "en": "en", "hi": "hi", "ta": "ta", "te": "te", "kn": "kn", "hinglish": "hi",
}


def voice_enabled() -> dict:
    settings = get_settings()
    return {
        "voice_enabled": settings.enable_voice,
        "stt_configured": bool(settings.openai_api_key),
        "tts_available": True,  # gTTS attempted at call time; may fail offline
        "text_fallback_always_available": True,
    }


async def transcribe(audio_bytes: bytes, language: str = "en", filename: str = "audio.webm") -> dict:
    """Transcribe merchant audio → text. Requires a configured STT engine.

    Order: OpenAI Whisper API (if key configured) → local whisper package (if
    installed) → voice_unavailable error (UI falls back to text input).
    """
    settings = get_settings()
    if not settings.enable_voice:
        raise AppError("Voice input is disabled.", status_code=400,
                       category=ErrorCategory.UNKNOWN, suggested_fix="Use text input instead.")

    if settings.openai_api_key:
        try:
            from openai import OpenAI

            client = OpenAI(api_key=settings.openai_api_key)
            loop = __import__("asyncio").get_running_loop()

            def _call():
                import io

                ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else "webm"
                mime = {"webm": "audio/webm", "mp3": "audio/mpeg", "wav": "audio/wav", "m4a": "audio/mp4"}.get(ext, "application/octet-stream")
                return client.audio.transcriptions.create(
                    model="whisper-1",
                    file=(filename, io.BytesIO(audio_bytes), mime),
                    language=_WHISPER_LANG.get(language, "en"),
                )

            resp = await loop.run_in_executor(None, _call)
            text = (getattr(resp, "text", "") or "").strip()
            return {
                "text": text,
                "language": language,
                "engine": "whisper-api",
                "confidence": None,  # API does not expose per-token confidence
                "low_confidence": not text,
            }
        except Exception as exc:  # noqa: BLE001
            logger.warning("whisper_api_failed", error=str(exc)[:200])
            raise AppError(
                "Speech transcription failed.",
                status_code=503,
                category=ErrorCategory.SERVICE_UNAVAILABLE,
                suggested_fix="Check the API key/network, or type your message instead.",
            ) from exc

    # Local whisper fallback
    try:
        import whisper  # type: ignore

        loop = __import__("asyncio").get_running_loop()
        import tempfile

        def _local():
            with tempfile.NamedTemporaryFile(suffix=".bin", delete=True) as tmp:
                tmp.write(audio_bytes)
                tmp.flush()
                model = whisper.load_model(settings.whisper_model)
                result = model.transcribe(tmp.filename, language=_WHISPER_LANG.get(language, "en"))
                return result

        result = await loop.run_in_executor(None, _local)
        text = (result.get("text") or "").strip()
        return {
            "text": text,
            "language": language,
            "engine": f"whisper-local:{settings.whisper_model}",
            "confidence": None,
            "low_confidence": not text,
        }
    except ImportError:
        pass
    except Exception as exc:  # noqa: BLE001
        logger.warning("local_whisper_failed", error=str(exc)[:200])

    raise AppError(
        "No speech-to-text engine is configured.",
        status_code=503,
        category=ErrorCategory.SERVICE_UNAVAILABLE,
        suggested_fix="Set OPENAI_API_KEY or install local whisper — or simply type your message.",
    )


def synthesize(text: str, language: str = "en") -> bytes:
    """Text-to-speech via gTTS. Returns MP3 bytes.

    gTTS requires internet access; on failure we raise a clear error and the
    UI shows the text response instead (text is always available).
    """
    settings = get_settings()
    if not settings.enable_voice:
        raise AppError("Voice output is disabled.", status_code=400, category=ErrorCategory.UNKNOWN)

    if not text or not text.strip():
        return b""

    try:
        from gtts import gTTS

        lang = _GTTS_LANG.get(language, "en")
        tts = gTTS(text=text[:1500], lang=lang)
        import io

        buf = io.BytesIO()
        tts.write_to_fp(buf)
        return buf.getvalue()
    except Exception as exc:  # noqa: BLE001
        logger.warning("tts_failed", error=str(exc)[:200])
        raise AppError(
            "Text-to-speech is unavailable right now.",
            status_code=503,
            category=ErrorCategory.SERVICE_UNAVAILABLE,
            suggested_fix="The written response is shown below — continue with text.",
        ) from exc
