"""Masking helpers — every log, dashboard payload and report goes through these."""
from __future__ import annotations

import re

PAN_RE = re.compile(r"\b([A-Z]{5})([0-9]{4})([A-Z])\b")
AADHAAR_RE = re.compile(r"\b([0-9]{4})[ -]?([0-9]{4})[ -]?([0-9]{4})\b")
ACCOUNT_RE = re.compile(r"\b([0-9]{4})([0-9]{4,})\b")


def mask_pan(value: str | None) -> str:
    """PAN → ABCDE****F (only first 3 and last 2 characters remain visible)."""
    if not value:
        return ""
    value = value.strip().upper()
    if len(value) == 10:
        return f"{value[:3]}{'*' * 4}{value[-2:]}"
    return PAN_RE.sub(lambda m: f"{m.group(1)}{'*' * 4}{m.group(3)}", value)


def mask_aadhaar(value: str | None) -> str:
    """Aadhaar → always masked to the last four digits."""
    if not value:
        return ""
    digits = re.sub(r"\D", "", value)
    if len(digits) != 12:
        return "XXXX-XXXX-XXXX"
    return f"XXXX-XXXX-{digits[-4:]}"


def mask_account_number(value: str | None) -> str:
    if not value:
        return ""
    digits = re.sub(r"\D", "", value)
    if len(digits) <= 4:
        return "*" * len(digits)
    return f"{'*' * (len(digits) - 4)}{digits[-4:]}"


def mask_gstin(value: str | None) -> str:
    if not value:
        return ""
    value = value.strip().upper()
    if len(value) == 15:
        return f"{value[:5]}{'*' * 7}{value[-3:]}"
    return value


def mask_ifsc(value: str | None) -> str:
    """IFSC is not highly sensitive but masked partially in logs."""
    if not value:
        return ""
    value = value.strip().upper()
    if len(value) == 11:
        return f"{value[:4]}{'*' * 5}{value[-2:]}"
    return value


def redact_text(text: str | None) -> str:
    """Best-effort scrubbing of PAN / Aadhaar / account numbers from free text."""
    if not text:
        return ""
    text = PAN_RE.sub(lambda m: mask_pan(m.group(0)), text)
    text = AADHAAR_RE.sub(lambda m: mask_aadhaar(m.group(0)), text)

    def _acct(m: re.Match) -> str:
        return mask_account_number(m.group(0))

    text = ACCOUNT_RE.sub(_acct, text)
    return text


SENSITIVE_KEY_HINTS = ("pan", "aadhaar", "account", "ifsc", "gstin", "secret", "key", "password", "token")


def sanitize_mapping(data: dict) -> dict:
    """Mask known sensitive fields inside an arbitrary dict (recursively)."""
    out: dict = {}
    for key, value in (data or {}).items():
        lowered = str(key).lower()
        if isinstance(value, dict):
            out[key] = sanitize_mapping(value)
        elif isinstance(value, list):
            out[key] = [sanitize_mapping(v) if isinstance(v, dict) else v for v in value]
        elif isinstance(value, str):
            if "aadhaar" in lowered or "uidai" in lowered:
                out[key] = mask_aadhaar(value)
            elif lowered == "pan" or lowered.endswith("_pan") or lowered == "pan_number":
                out[key] = mask_pan(value)
            elif "account" in lowered and "number" in lowered:
                out[key] = mask_account_number(value)
            elif lowered == "ifsc":
                out[key] = mask_ifsc(value)
            elif "gstin" in lowered:
                out[key] = mask_gstin(value)
            elif any(h in lowered for h in ("secret", "password", "api_key")):
                out[key] = "***REDACTED***"
            else:
                out[key] = redact_text(value)
        else:
            out[key] = value
    return out
