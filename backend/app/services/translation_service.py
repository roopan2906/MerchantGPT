"""Translation service with graceful fallback.

Order of preference (per spec §4):
1. Configured translation provider (TRANSLATION_PROVIDER + key)
2. AI translation when configured (OpenAI key + consent)
3. Original text unchanged

Translation never silently rewrites identity/financial values: the service
extracts and re-protects digits/identifiers before and after translation.
"""
from __future__ import annotations

import re

import structlog

from app.config import get_settings

logger = structlog.get_logger(__name__)

# Identifiers that must survive translation byte-for-byte
_PROTECT_RE = re.compile(
    r"(\b[A-Z]{5}[0-9]{4}[A-Z]\b"          # PAN
    r"|\b[0-9]{4}[ -]?[0-9]{4}[ -]?[0-9]{4}\b"  # Aadhaar-like
    r"|₹\s?[\d.,]+[ ]?(?:lakh|crore| lakh| करोड़| லட்சம்)?"  # money
    r"|\b[0-9]{4,}\b)"                     # long numbers (accounts, amounts)
)


class TranslationResult:
    def __init__(self, text: str, method: str, translated: bool, error: str | None = None):
        self.text = text
        self.method = method  # provider | ai | none
        self.translated = translated
        self.error = error

    def as_dict(self) -> dict:
        return {"text": self.text, "method": self.method, "translated": self.translated, "error": self.error}


def _protect(text: str) -> tuple[str, dict[str, str]]:
    placeholders: dict[str, str] = {}

    def _sub(m: re.Match) -> str:
        key = f"⟦ID{len(placeholders)}⟧"
        placeholders[key] = m.group(0)
        return key

    return _PROTECT_RE.sub(_sub, text), placeholders


def _restore(text: str, placeholders: dict[str, str]) -> str:
    for key, value in placeholders.items():
        text = text.replace(key, value)
        # Some engines alter brackets; tolerate spaced variants
        text = text.replace(key.replace("⟦", "[").replace("⟧", "]"), value)
    return text


def translate_text(text: str, target_language: str, source_language: str | None = None) -> TranslationResult:
    """Translate `text` into `target_language` with layered fallbacks."""
    settings = get_settings()

    if not text or not text.strip():
        return TranslationResult(text or "", "none", False)

    if target_language in {"en", "hinglish"} and (source_language in {None, "en", "hinglish"}):
        # Hinglish is treated as English-romanised; no machine translation applied
        return TranslationResult(text, "none", False)

    protected, placeholders = _protect(text)

    # 1. configured provider
    if settings.translation_provider and settings.translation_api_key:
        try:
            out = _call_provider(settings, protected, target_language, source_language)
            if out:
                return TranslationResult(_restore(out, placeholders), "provider", True)
        except Exception as exc:  # noqa: BLE001
            logger.warning("translation_provider_failed", error=str(exc)[:200])

    # 2. AI translation (only when external AI is enabled and configured)
    if settings.openai_configured:
        try:
            out = _call_ai(protected, target_language, source_language)
            if out:
                return TranslationResult(_restore(out, placeholders), "ai", True)
        except Exception as exc:  # noqa: BLE001
            logger.warning("translation_ai_failed", error=str(exc)[:200])
            return TranslationResult(text, "none", False, error="ai_translation_failed")

    # 3. fall back to original text — never guess
    return TranslationResult(text, "none", False)


def _call_provider(settings, text: str, target: str, source: str | None) -> str | None:
    """Generic HTTP provider hook. Only called when explicitly configured."""
    import httpx

    url = f"https://api.{settings.translation_provider}.com/translate"  # illustrative endpoint
    resp = httpx.post(
        url,
        headers={"Authorization": f"Bearer {settings.translation_api_key}"},
        json={"q": text, "target": target, "source": source or "auto"},
        timeout=10.0,
    )
    resp.raise_for_status()
    data = resp.json()
    return data.get("translatedText") or data.get("translation")


def _call_ai(text: str, target: str, source: str | None) -> str | None:
    from openai import OpenAI

    settings = get_settings()
    client = OpenAI(api_key=settings.openai_api_key)
    lang_name = {"en": "English", "ta": "Tamil", "hi": "Hindi", "te": "Telugu", "kn": "Kannada"}.get(target, target)
    resp = client.chat.completions.create(
        model=settings.openai_model,
        messages=[
            {
                "role": "system",
                "content": (
                    f"Translate the user's text into {lang_name}. Keep numbers, currency amounts, "
                    "PAN/Aadhaar/IFSC/GSTIN strings and proper nouns exactly as they are. "
                    "Output only the translation."
                ),
            },
            {"role": "user", "content": text},
        ],
        temperature=0,
        max_tokens=800,
    )
    return (resp.choices[0].message.content or "").strip() or None
