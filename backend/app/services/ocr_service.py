"""OCR engine wrapper: Tesseract (when installed), optional vision-model
fallback, deterministic field extraction and structural validation.

Aadhaar is masked immediately upon extraction — the full number is never
stored, logged or displayed.
"""
from __future__ import annotations

import io
import re
import shutil
from dataclasses import dataclass, field
from functools import lru_cache

import structlog

from app.config import get_settings

logger = structlog.get_logger(__name__)

# --------------------------------------------------------------------------- #
# Engine availability
# --------------------------------------------------------------------------- #


@lru_cache(maxsize=1)
def tesseract_available() -> bool:
    settings = get_settings()
    if not settings.enable_ocr:
        return False
    if settings.tesseract_cmd:
        import os

        return os.path.exists(settings.tesseract_cmd)
    return shutil.which("tesseract") is not None


def _get_tesseract():
    import pytesseract

    settings = get_settings()
    if settings.tesseract_cmd:
        pytesseract.pytesseract.tesseract_cmd = settings.tesseract_cmd
    return pytesseract


# --------------------------------------------------------------------------- #
# Text extraction
# --------------------------------------------------------------------------- #
@dataclass
class OcrResult:
    text: str = ""
    confidence: float = 0.0
    engine: str = "none"
    error: str | None = None
    word_count: int = 0

    @property
    def ok(self) -> bool:
        return bool(self.text.strip()) and self.error is None


def extract_text(content: bytes, language: str = "eng") -> OcrResult:
    """Run OCR over an image/PDF bytes. Degrades gracefully when unavailable."""
    settings = get_settings()
    if not settings.enable_ocr:
        return OcrResult(engine="disabled", error="OCR is disabled by configuration.")

    if not tesseract_available():
        return OcrResult(
            engine="unavailable",
            error="OCR engine (Tesseract) is not installed on this system.",
        )

    try:
        pytesseract = _get_tesseract()
        from PIL import Image

        img = Image.open(io.BytesIO(content))
        img.load()

        # Orientation correction via OSD when available
        try:
            osd = pytesseract.image_to_osd(img)
            rotation_match = re.search(r"Rotate:\s*(\d+)", osd)
            if rotation_match and int(rotation_match.group(1)) != 0:
                img = img.rotate(-int(rotation_match.group(1)), expand=True)
        except Exception:  # noqa: BLE001 — OSD is best-effort
            pass

        tess_lang = {"ta": "tam", "hi": "hin", "te": "tel", "kn": "kan"}.get(language, "eng")
        # Always add English: documents often mix scripts
        if tess_lang != "eng":
            tess_lang = f"{tess_lang}+eng"

        data = pytesseract.image_to_data(img, lang=tess_lang, output_type=pytesseract.Output.DICT)
        texts: list[str] = []
        confidences: list[float] = []
        for txt, conf in zip(data.get("text", []), data.get("conf", [])):
            txt = (txt or "").strip()
            if not txt:
                continue
            texts.append(txt)
            try:
                c = float(conf)
                if c >= 0:
                    confidences.append(c)
            except (TypeError, ValueError):
                continue

        full_text = pytesseract.image_to_string(img, lang=tess_lang).strip()
        if not full_text:
            full_text = " ".join(texts)

        mean_conf = (sum(confidences) / len(confidences) / 100.0) if confidences else 0.0
        return OcrResult(
            text=full_text,
            confidence=round(mean_conf, 3),
            engine=f"tesseract:{tess_lang}",
            word_count=len(texts),
        )
    except Exception as exc:  # noqa: BLE001
        logger.warning("ocr_extraction_failed", error=str(exc)[:200])
        return OcrResult(engine="tesseract", error=str(exc)[:300])


async def vision_extract(content: bytes, document_key: str) -> OcrResult:
    """Optional vision-model fallback — only when external AI is enabled AND
    the merchant has consented (caller enforces consent)."""
    settings = get_settings()
    if not settings.openai_configured:
        return OcrResult(engine="vision", error="Vision model not configured.")

    import base64

    from openai import OpenAI

    client = OpenAI(api_key=settings.openai_api_key)
    b64 = base64.b64encode(content).decode()
    media = "image/png" if content.startswith(b"\x89PNG") else "image/jpeg"
    resp = await _vision_call(client, settings.openai_model, b64, media, document_key)
    return OcrResult(text=resp, confidence=0.7, engine=f"vision:{settings.openai_model}")


async def _vision_call(client, model: str, b64: str, media: str, document_key: str) -> str:
    loop = __import__("asyncio").get_running_loop()
    return await loop.run_in_executor(
        None,
        lambda: client.chat.completions.create(
            model=model,
            messages=[{
                "role": "user",
                "content": [
                    {"type": "text", "text": f"Extract all text from this {document_key} document image verbatim, preserving labels."},
                    {"type": "image_url", "image_url": {"url": f"data:{media};base64,{b64}"}},
                ],
            }],
            max_tokens=1500,
        ).choices[0].message.content or "",
    )


# --------------------------------------------------------------------------- #
# Document type detection
# --------------------------------------------------------------------------- #
_DOC_PATTERNS: list[tuple[str, list[str]]] = [
    ("pan", ["permanent account number", "pan card", "income tax department", "department of revenue"]),
    ("aadhaar", ["unique identification authority", "aadhaar", "आधार"]),
    ("gst_certificate", ["goods and services tax", "gstin", "gst registration", "gst council"]),
    ("bank_statement", ["account statement", "statement of account", "opening balance", "closing balance"]),
    ("bank_proof", ["passbook", "cancelled cheque", "ifsc", "account number", "a/c no"]),
    ("partnership_deed", ["partnership deed", "partners of the firm", "hereby constituted"]),
    ("incorporation_certificate", ["certificate of incorporation", "incorporated", "companies act"]),
    ("llp_deed", ["limited liability partnership", "llp agreement"]),
    ("address_proof", ["electricity bill", "rent agreement", "shop & establishment", "shop and establishment"]),
]


def detect_document_type(filename: str, text: str = "", fallback_key: str | None = None) -> str:
    lowered = (text or "").lower()
    for key, needles in _DOC_PATTERNS:
        if any(n in lowered for n in needles):
            return key
    name = (filename or "").lower()
    for key, needles in _DOC_PATTERNS:
        if any(n.replace(" ", "") in name.replace(" ", "").replace("_", "").replace("-", "") for n in needles):
            return key
    if fallback_key:
        return fallback_key
    return "unknown"


# --------------------------------------------------------------------------- #
# Deterministic field extraction
# --------------------------------------------------------------------------- #
PAN_RE = re.compile(r"\b([A-Z]{5}[0-9]{4}[A-Z])\b")
IFSC_RE = re.compile(r"\b([A-Z]{4}0[A-Z0-9]{6})\b")
GSTIN_RE = re.compile(r"\b([0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z])\b")
AADHAAR_RE = re.compile(r"\b([2-9][0-9]{11})\b")
ACCOUNT_RE = re.compile(r"(?:a/?c(?:\s*no\.?|count)?|account\s*(?:no\.?|number))\s*[:\-]?\s*([0-9]{6,18})", re.I)
PHONE_RE = re.compile(r"\b([6-9][0-9]{9})\b")
EMAIL_RE = re.compile(r"\b([A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,})\b")

_LABELLED_RE = re.compile(
    r"\b(name|legal name|trade name|father'?s name|account\s*holder|a/?c\s*holder|bank|ifsc|branch|address|email|e-mail|mobile|phone)\b"
    r"\s*[:\-]?\s*([^\n|]{2,80})",
    re.I,
)

_KNOWN_BANKS = [
    "state bank of india", "hdfc bank", "icici bank", "axis bank", "kotak mahindra bank",
    "punjab national bank", "bank of baroda", "canara bank", "indian bank", "idbi bank",
    "yes bank", "union bank of india", "federal bank", "indusind bank", "city union bank",
    "karur vysya bank", "tamilnad mercantile bank", "lakshmi vilas bank", "dhanlaxmi bank",
]


def _label_map(text: str) -> dict[str, str]:
    out: dict[str, str] = {}
    for m in _LABELLED_RE.finditer(text):
        key = m.group(1).strip().lower()
        value = m.group(2).strip()
        if key not in out and value:
            out[key] = value
    return out


def _find_bank_name(text: str) -> str | None:
    lowered = text.lower()
    for bank in _KNOWN_BANKS:
        if bank in lowered:
            return bank.title()
    m = re.search(r"\b([A-Z][A-Za-z& ]{3,30}\sBank)\b", text)
    return m.group(1).strip() if m else None


def extract_fields(doc_type: str, text: str) -> dict:
    """Extract structured fields for a document type from raw OCR text."""
    labels = _label_map(text)
    fields: dict = {"document_type": doc_type}

    if doc_type == "pan":
        pan = PAN_RE.search(text)
        if pan:
            fields["pan_number"] = pan.group(1)
        name = labels.get("name")
        if not name:
            # fall back: first ALL-CAPS alphabetic line that isn't the header
            for line in text.splitlines():
                stripped = line.strip()
                if 3 <= len(stripped) <= 60 and stripped.isupper() and re.search(r"[A-Z]{3,}", stripped):
                    if "permanent account" not in stripped.lower() and "income tax" not in stripped.lower():
                        name = stripped.title()
                        break
        if name:
            fields["holder_name"] = name[:80]
        fields["document_label"] = "PAN"

    elif doc_type == "aadhaar":
        aad = AADHAAR_RE.search(text)
        if aad:
            digits = aad.group(1)
            # mask immediately — never keep the full number
            fields["aadhaar_masked"] = f"XXXX-XXXX-{digits[-4:]}"
            fields["aadhaar_last4"] = digits[-4:]
        name = labels.get("name")
        if not name:
            for line in text.splitlines():
                stripped = line.strip()
                if 3 <= len(stripped) <= 60 and any(c.isalpha() for c in stripped) and not stripped.lower().startswith(("male", "female", "dob", "date of")):
                    name = stripped
                    break
        if name:
            fields["holder_name"] = name[:80]
        addr = labels.get("address")
        if addr:
            fields["address"] = addr[:160]
        fields["document_label"] = "Aadhaar"

    elif doc_type in {"bank_proof", "bank_statement"}:
        ifsc = IFSC_RE.search(text)
        if ifsc:
            fields["ifsc"] = ifsc.group(1)
        acct = ACCOUNT_RE.search(text)
        if acct:
            # Raw account number is retained ONLY for the configured submission
            # workflow; it is masked in all UI, logs and reports.
            fields["account_number"] = acct.group(1)
            fields["account_number_masked"] = _mask_acct(acct.group(1))
            fields["account_last4"] = acct.group(1)[-4:]
        bank = _find_bank_name(text)
        if bank:
            fields["bank_name"] = bank
        name = (
            labels.get("account holder")
            or labels.get("a/c holder")
            or labels.get("name")
            or labels.get("account holder name")
        )
        if name:
            fields["holder_name"] = name[:80]
        fields["document_label"] = "Bank proof"

    elif doc_type == "gst_certificate":
        gstin = GSTIN_RE.search(text)
        if gstin:
            fields["gstin"] = gstin.group(1)
        legal = labels.get("legal name")
        if legal:
            fields["legal_name"] = legal[:120]
        trade = labels.get("trade name")
        if trade:
            fields["trade_name"] = trade[:120]
        fields["document_label"] = "GST certificate"

    else:
        # Generic business document: pull whatever structured values exist
        pan = PAN_RE.search(text)
        if pan:
            fields["pan_number"] = pan.group(1)
        gstin = GSTIN_RE.search(text)
        if gstin:
            fields["gstin"] = gstin.group(1)
        phone = PHONE_RE.search(text)
        if phone:
            fields["phone"] = phone.group(1)
        email = EMAIL_RE.search(text)
        if email:
            fields["email"] = email.group(1)
        if labels.get("name"):
            fields["holder_name"] = labels["name"][:80]
        fields["document_label"] = doc_type.replace("_", " ").title()

    return fields


def _mask_acct(acct: str) -> str:
    return f"{'*' * (len(acct) - 4)}{acct[-4:]}" if len(acct) > 4 else "*" * len(acct)


# --------------------------------------------------------------------------- #
# Structural validation of extracted fields
# --------------------------------------------------------------------------- #
def validate_fields(doc_type: str, fields: dict) -> dict:
    """Deterministic regex/structure validation. Returns errors + warnings."""
    errors: list[dict] = []
    warnings: list[dict] = []

    pan = fields.get("pan_number")
    if pan and not re.fullmatch(r"[A-Z]{5}[0-9]{4}[A-Z]", pan):
        errors.append({"field": "pan_number", "code": "pan_format", "detail": "PAN format is invalid."})

    ifsc = fields.get("ifsc")
    if ifsc and not re.fullmatch(r"[A-Z]{4}0[A-Z0-9]{6}", ifsc.upper()):
        errors.append({"field": "ifsc", "code": "ifsc_format", "detail": "IFSC must be 11 characters: 4 letters + '0' + 6 characters."})

    gstin = fields.get("gstin")
    if gstin and not re.fullmatch(r"[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z]{1}[1-9A-Z]{1}Z[0-9A-Z]{1}", gstin.upper()):
        errors.append({"field": "gstin", "code": "gstin_format", "detail": "GSTIN must be 15 characters with a valid structure."})

    if not fields.get("holder_name") and doc_type in {"pan", "aadhaar", "bank_proof", "bank_statement"}:
        warnings.append({"field": "holder_name", "code": "name_not_found", "detail": "Could not read the name from this document."})

    if doc_type in {"bank_proof", "bank_statement"} and not ifsc:
        warnings.append({"field": "ifsc", "code": "ifsc_missing", "detail": "IFSC not found in the extracted text."})

    if doc_type == "pan" and not pan:
        errors.append({"field": "pan_number", "code": "pan_missing", "detail": "PAN number not found in the document."})

    return {"errors": errors, "warnings": warnings, "passed": not errors}


def preview_text(content: bytes) -> str:
    """Small helper for debugging OCR inputs."""
    return content[:0].decode()  # pragma: no cover
