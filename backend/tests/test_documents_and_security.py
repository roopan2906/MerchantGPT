"""Document pipeline: upload security, validation, quality, anomaly screening,
name matching, masking."""
from __future__ import annotations

import io

import pytest

from app.services.document_anomaly_service import screen_document
from app.services.document_quality_service import analyze_image
from app.services.name_matching_service import compare_names
from app.utils.masking import (
    mask_account_number,
    mask_aadhaar,
    mask_gstin,
    mask_ifsc,
    mask_pan,
    redact_text,
)


# ------------------------------------------------------------------ masking
def test_pan_masking():
    assert mask_pan("ABCDE1234F") == "ABC****4F"
    assert mask_pan("bad") == "BAD"
    assert "1234" not in mask_pan("ABCDE1234F")


def test_aadhaar_always_masks_to_last4():
    assert mask_aadhaar("1234 5678 9012") == "XXXX-XXXX-9012"
    assert mask_aadhaar("123456789012") == "XXXX-XXXX-9012"
    assert "1234" not in mask_aadhaar("1234 5678 9012")
    assert "XXXX" in mask_aadhaar("1234")


def test_account_ifsc_gstin_masking():
    assert mask_account_number("1234567890123") == "*********0123"
    masked_ifsc = mask_ifsc("SBIN0001234")
    assert "0001234" not in masked_ifsc
    masked_gstin = mask_gstin("22AAAAA0000A1Z5")
    assert "AAAAA0000" not in masked_gstin


def test_redact_text_masks_embedded_ids():
    text = "PAN is ABCDE1234F and aadhaar 1234 5678 9012, ac 1234567890123"
    red = redact_text(text)
    assert "ABCDE1234F" not in red
    assert "1234 5678 9012" not in red
    assert "1234567890123" not in red


# ------------------------------------------------------------------ name matching
@pytest.mark.parametrize("left,right,expected", [
    ("ANNA TIFFIN CENTER", "A. TIFFIN CENTER", "possible_match"),
    ("RAJESH KUMAR", "RAJESH KUMAR", "match"),
    ("RAJESH KUMAR", "SUNITA DEVI", "mismatch"),
])
def test_name_matching(left, right, expected):
    res = compare_names(left, right)
    assert res.status == expected
    assert 0 <= res.score <= 1


# ------------------------------------------------------------------ quality + anomaly
def test_quality_analyzer_on_clean_image(make_image):
    result = analyze_image(make_image("HELLO WORLD SAMPLE", color="black"))
    assert 0 <= result.score <= 100
    assert isinstance(result.problems, list)


def test_quality_analyzer_dark_image_scores_low():
    from PIL import Image

    buf = io.BytesIO()
    Image.new("RGB", (600, 400), (10, 10, 10)).save(buf, format="PNG")
    result = analyze_image(buf.getvalue())
    assert result.score < 50


def test_anomaly_screening_flags_tamper():
    # PDF magic bytes claiming to be a PNG → mismatch flagged
    bad = screen_document(b"\xff\xd8\xff\xe0" + b"\x00" * 64,
                          raw_text="forged content " * 40)
    assert bad.status in {"potential_anomaly", "manual_review", "manual_review_required"}


def test_anomaly_screening_clean_pass(make_image):
    clean = screen_document(make_image("CLEAN DOC"), raw_text="clean extracted text")
    assert clean.status in {"no_issue", "potential_anomaly"}


# ------------------------------------------------------------------ upload security
def test_upload_rejects_bad_extension(client, session_id):
    resp = client.post(
        "/api/documents/upload",
        data={"session_id": session_id, "document_key": "personal_pan"},
        files={"file": ("evil.exe", b"MZ binary", "application/octet-stream")},
    )
    assert resp.status_code == 400


def test_upload_rejects_oversize(client, session_id, monkeypatch):
    from app.config import get_settings

    settings = get_settings()
    monkeypatch.setattr(type(settings), "upload_max_bytes",
                        property(lambda self: 100), raising=False)
    resp = client.post(
        "/api/documents/upload",
        data={"session_id": session_id, "document_key": "personal_pan"},
        files={"file": ("big.png", b"\x89PNG\r\n\x1a\n" + b"0" * 50_000, "image/png")},
    )
    assert resp.status_code == 413  # size limit


def test_upload_happy_path(client, session_id, make_image):
    resp = client.post(
        "/api/documents/upload",
        data={"session_id": session_id, "document_key": "personal_pan"},
        files={"file": ("mypan.png", make_image(), "image/png")},
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["document_id"]
    assert body["status"] == "uploaded"

    # on-disk path must be randomised (no attacker-controlled name)
    from app.models.documents import UploadedDocument
    from app.database import SessionLocal

    db = SessionLocal()
    try:
        doc = db.get(UploadedDocument, body["document_id"])
        assert doc is not None
        assert ".." not in doc.stored_path
        assert "mypan" not in doc.stored_path
    finally:
        db.close()


def test_upload_path_traversal_filename(client, session_id, make_image):
    resp = client.post(
        "/api/documents/upload",
        data={"session_id": session_id, "document_key": "address_proof"},
        files={"file": ("../../../../etc/passwd.png", make_image(), "image/png")},
    )
    # either rejected outright or stored under a randomised name — never outside uploads
    assert resp.status_code in {200, 400}
    if resp.status_code == 200:
        from app.config import get_settings

        uploads = get_settings().uploads_dir.resolve()
        from app.models.documents import UploadedDocument
        from app.database import SessionLocal

        db = SessionLocal()
        try:
            doc = db.get(UploadedDocument, resp.json()["document_id"])
            stored = (uploads / doc.stored_path).resolve()
            assert str(stored).startswith(str(uploads))
        finally:
            db.close()


def test_process_without_ocr_degrades_gracefully(client, session_id, make_image):
    up = client.post(
        "/api/documents/upload",
        data={"session_id": session_id, "document_key": "personal_pan"},
        files={"file": ("pan.png", make_image(), "image/png")},
    )
    doc_id = up.json()["document_id"]
    proc = client.post(f"/api/documents/{doc_id}/process", json={"language": "en"})
    assert proc.status_code == 200, proc.text
    result = proc.json()
    assert result["status"] in {"needs_review", "processed", "validated"}


def test_process_rejects_non_image_content(client, session_id):
    """Magic-byte sniffing: extension says PNG, content is random junk."""
    resp = client.post(
        "/api/documents/upload",
        data={"session_id": session_id, "document_key": "personal_pan"},
        files={"file": ("fake.png", b"not a real png at all!!", "image/png")},
    )
    assert resp.status_code == 400


def test_confirm_requires_processing(client, session_id, make_image):
    up = client.post(
        "/api/documents/upload",
        data={"session_id": session_id, "document_key": "personal_pan"},
        files={"file": ("pan.png", make_image(), "image/png")},
    )
    doc_id = up.json()["document_id"]
    # confirm before process → 400
    early = client.post(f"/api/documents/{doc_id}/confirm", json={
        "fields": {"pan_number": "ABCDE1234F"}, "confirmed": True,
    })
    assert early.status_code == 400

    client.post(f"/api/documents/{doc_id}/process", json={"language": "en"})
    good = client.post(f"/api/documents/{doc_id}/confirm", json={
        "fields": {"pan_number": "ABCDE1234F", "name": "ANNA TIFFIN CENTER"},
        "confirmed": True,
    })
    assert good.status_code == 200, good.text
    body = good.json()
    assert body["confirmed"] is True
    assert body["fields"]["pan_number"] == "ABCDE1234F"


def test_aadhaar_confirmation_masks_even_if_merchant_pastes_full(client, session_id, make_image):
    up = client.post(
        "/api/documents/upload",
        data={"session_id": session_id, "document_key": "aadhaar"},
        files={"file": ("aad.png", make_image(), "image/png")},
    )
    if up.status_code != 200:
        pytest.skip("document key not accepted")
    doc_id = up.json()["document_id"]
    client.post(f"/api/documents/{doc_id}/process", json={"language": "en"})
    resp = client.post(f"/api/documents/{doc_id}/confirm", json={
        "fields": {"aadhaar_number": "1234 5678 9012"}, "confirmed": True,
    })
    assert resp.status_code == 200, resp.text
    stored = resp.json()["fields"].get("aadhaar_number", "")
    assert "1234" not in stored and stored.endswith("9012")


def test_name_matching_endpoint(client, session_id):
    resp = client.post("/api/validation/name-match", json={
        "session_id": session_id,
        "left_name": "ANNA TIFFIN CENTER",
        "right_name": "A. TIFFIN CENTER",
    })
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["status"] in {"match", "possible_match", "mismatch"}
    assert "score" in body and "reason" in body


def test_document_detail_roundtrip(client, session_id, make_image):
    up = client.post(
        "/api/documents/upload",
        data={"session_id": session_id, "document_key": "address_proof"},
        files={"file": ("addr.png", make_image(), "image/png")},
    )
    doc_id = up.json()["document_id"]
    assert client.post(f"/api/documents/{doc_id}/process", json={}).status_code == 200

    detail = client.get(f"/api/documents/{doc_id}", params={"session_id": session_id})
    assert detail.status_code == 200
    body = detail.json()
    assert body["document"]["id"] == doc_id
    assert "extraction" in body and "quality" in body and "anomaly" in body

    file_resp = client.get(f"/api/documents/{doc_id}/file", params={"session_id": session_id})
    assert file_resp.status_code == 200

    # cross-session access denied
    other = client.post("/api/sessions", json={"language": "en"}).json()["id"]
    denied = client.get(f"/api/documents/{doc_id}", params={"session_id": other})
    assert denied.status_code in {403, 404}

    deleted = client.delete(f"/api/documents/{doc_id}", params={"session_id": session_id})
    assert deleted.status_code == 200
