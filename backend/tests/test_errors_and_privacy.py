"""Error taxonomy (6 languages), AppError behaviour, privacy guarantees."""
from __future__ import annotations

import pytest

from app.utils.errors import (
    FRIENDLY_ERRORS,
    AppError,
    ErrorCategory,
    friendly_error,
)

LANGUAGES = ["en", "ta", "hi", "hinglish", "te", "kn"]
CORE_CATEGORIES = [
    "identity_mismatch", "missing_required_field", "invalid_document",
    "bank_details_issue", "service_unavailable", "ocr_failure",
]


@pytest.mark.parametrize("category", list(ErrorCategory))
@pytest.mark.parametrize("language", LANGUAGES)
def test_every_category_has_message_in_every_language(category, language):
    msg = friendly_error(category, language)
    assert msg, f"missing friendly message for {category} / {language}"
    friendly = msg.get("friendly", "")
    action = msg.get("action", "")
    assert friendly and action, f"empty friendly text for {category} / {language}"
    assert msg.get("severity")


def test_friendly_errors_cover_core_categories_all_languages():
    for cat in CORE_CATEGORIES:
        assert cat in FRIENDLY_ERRORS
        for lang in LANGUAGES:
            assert FRIENDLY_ERRORS[cat].get(lang), f"{cat}/{lang}"


def test_tamil_message_is_actually_tamil():
    msg = friendly_error(ErrorCategory.INVALID_DOCUMENT, "ta")["friendly"]
    assert any("஀" <= ch <= "ஹ" for ch in msg), msg


def test_hindi_message_is_devanagari():
    msg = friendly_error(ErrorCategory.MISSING_FIELD, "hi")["friendly"]
    assert any("ऀ" <= ch <= "ॿ" for ch in msg), msg


def test_hinglish_message_is_latin():
    msg = friendly_error(ErrorCategory.BANK_DETAILS, "hinglish")["friendly"]
    assert msg.isascii() or not any("ऀ" <= ch <= "ॿ" for ch in msg)


def test_unknown_category_falls_back_gracefully():
    msg = friendly_error("not_a_category", "en")
    assert msg.get("friendly")
    assert msg.get("action")


def test_unknown_language_falls_back_to_english():
    fr = friendly_error(ErrorCategory.OCR_FAILURE, "fr")["friendly"]
    en = friendly_error(ErrorCategory.OCR_FAILURE, "en")["friendly"]
    assert fr == en


def test_app_error_carries_category_and_fix():
    err = AppError(
        "boom",
        status_code=400,
        category=ErrorCategory.INVALID_DOCUMENT,
        suggested_fix="Try a PNG",
    )
    assert err.category == ErrorCategory.INVALID_DOCUMENT
    assert err.status_code == 400
    assert err.suggested_fix == "Try a PNG"


def test_error_handler_returns_400_json(client, session_id):
    resp = client.post(
        "/api/documents/upload",
        data={"session_id": session_id, "document_key": "personal_pan"},
        files={"file": ("x.exe", b"MZ", "application/octet-stream")},
    )
    assert resp.status_code == 400
    detail = resp.json()["detail"]
    assert detail["category"]
    assert detail["message"]
    assert detail["suggested_fix"]


def test_unknown_session_returns_404_not_500(client):
    resp = client.get("/api/onboarding/deadbeefdeadbeefdeadbeefdeadbeef/status")
    assert resp.status_code == 404


def test_unknown_document_key_rejected(client, session_id):
    resp = client.post(
        "/api/documents/upload",
        data={"session_id": session_id, "document_key": "not_a_real_key"},
        files={"file": ("x.png", b"\x89PNG\r\n\x1a\nfake", "image/png")},
    )
    assert resp.status_code == 400


def test_audit_and_issue_logs_contain_no_pii_plaintext(client, complete_business):
    """Scan live audit + issues endpoints for raw identity numbers."""
    sid = complete_business()
    import json as _json

    client.post("/api/chat", json={
        "session_id": sid,
        "message": "my pan is ABCDE1234F and aadhaar 1234 5678 9012",
    })
    events = client.get("/api/audit", params={"limit": 200}).json()["events"]
    blob = _json.dumps(events, ensure_ascii=False)
    assert "ABCDE1234F" not in blob
    assert "1234 5678 9012" not in blob

    issues = client.get("/api/issues", params={"limit": 200}).json()
    iblob = _json.dumps(issues, ensure_ascii=False)
    assert "1234 5678 9012" not in iblob
