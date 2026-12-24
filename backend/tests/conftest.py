"""Shared fixtures — isolated in-memory DB + temp upload dir per test session.

Environment must be set BEFORE any app import so Settings picks it up.
"""
from __future__ import annotations

import os
import tempfile

os.environ["DATABASE_URL"] = "sqlite:///:memory:"
os.environ["UPLOAD_DIRECTORY"] = tempfile.mkdtemp(prefix="mgpt_test_uploads_")
os.environ["ENABLE_EXTERNAL_AI"] = "false"
os.environ["ENABLE_VOICE"] = "true"
os.environ["ENABLE_TTS"] = "true"
os.environ["MAX_UPLOAD_MB"] = "5"
os.environ["MAX_RETRIES"] = "3"
os.environ["RETRY_BACKOFF_SECONDS"] = "0.01"  # keep retry tests fast

import io  # noqa: E402
import zipfile  # noqa: E402

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from PIL import Image, ImageDraw  # noqa: E402


@pytest.fixture(scope="session")
def app():
    from app.main import app as fastapi_app

    return fastapi_app


@pytest.fixture(scope="session")
def client(app):
    """TestClient with lifespan (init_db + seed) executed."""
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture(scope="session")
def session_id(client):
    resp = client.post("/api/sessions", json={"language": "en"})
    assert resp.status_code == 201, resp.text
    return resp.json()["id"]


@pytest.fixture()
def make_image():
    """Factory: synthetic PNG bytes of a given size/content (never a real ID)."""
    def _make(text: str = "SYNTHETIC TEST DOCUMENT", size=(600, 400),
              color: str = "black") -> bytes:
        img = Image.new("RGB", size, "white")
        draw = ImageDraw.Draw(img)
        draw.text((30, 30), text, fill=color)
        draw.rectangle([10, 10, size[0] - 10, size[1] - 10], outline="gray", width=3)
        buf = io.BytesIO()
        img.save(buf, format="PNG")
        return buf.getvalue()

    return _make


@pytest.fixture()
def db_session():
    """Direct DB session for unit-level assertions."""
    from app.database import SessionLocal

    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


@pytest.fixture()
def complete_business(client, make_image):
    """Drive the journey to a COMPLETED, confirmed form ready for submission:
    chat → category confirm → profile patched → required documents uploaded,
    processed and field-confirmed → form compiled & confirmed. Returns sid."""
    def _run(message: str = "I run a tiffin service in Chennai and make about 2 lakh rupees a month"):
        sid = client.post("/api/sessions", json={"language": "en"}).json()["id"]
        r1 = client.post("/api/chat", json={"session_id": sid, "message": message})
        assert r1.status_code == 200, r1.text
        meta = r1.json().get("meta", {})
        if meta.get("intent") == "confirm_category":
            r2 = client.post("/api/chat", json={"session_id": sid, "message": "Got it"})
            assert r2.status_code == 200, r2.text

        # Complete the profile deterministically via the API
        patched = client.patch(f"/api/business/{sid}", json={
            "business_name": "Anna Tiffin Center",
            "legal_name": "Anna Tiffin Center",
            "category": "tiffin_service",
            "entity_type": "sole_proprietorship",
            "city": "Chennai",
            "state": "Tamil Nadu",
            "description": "Tiffin service delivering home cooked meals in Chennai",
            "monthly_revenue": 200000,
            "annual_revenue": 2400000,
            "contact_phone": "9876543210",
            "confirmed": True,
        })
        assert patched.status_code == 200, patched.text

        checklist = client.get(f"/api/documents/checklist/{sid}",
                               params={"language": "en"}).json()
        assert checklist["items"], "checklist must be generated"

        field_map = {
            "personal_pan": {"pan_number": "ABCDE1234F",
                             "holder_name": "ANNA TIFFIN CENTER"},
            "business_pan": {"pan_number": "ABCDE1234F",
                             "holder_name": "ANNA TIFFIN CENTER"},
            "bank_proof": {"account_number": "1234567890123",
                           "ifsc": "SBIN0001234",
                           "holder_name": "ANNA TIFFIN CENTER",
                           "bank_name": "State Bank of India"},
            "bank_statement": {"account_number": "1234567890123",
                               "ifsc": "SBIN0001234",
                               "holder_name": "ANNA TIFFIN CENTER"},
            "address_proof": {"address_line": "12 Anna Nagar, Chennai",
                              "name": "ANNA TIFFIN CENTER"},
        }
        for item in checklist["items"]:
            if item["status"] != "required":
                continue
            if item["document_key"] == "bank_account_details":
                continue  # derived from bank_proof extraction
            up = client.post(
                "/api/documents/upload",
                data={"session_id": sid, "document_key": item["document_key"]},
                files={"file": ("doc.png", make_image(), "image/png")},
            )
            assert up.status_code == 200, up.text
            doc_id = up.json()["document_id"]
            assert client.post(f"/api/documents/{doc_id}/process",
                               json={"language": "en"}).status_code == 200
            fields = field_map.get(item["document_key"],
                                   {"name": "ANNA TIFFIN CENTER"})
            conf = client.post(f"/api/documents/{doc_id}/confirm",
                               json={"fields": fields, "confirmed": True})
            assert conf.status_code == 200, conf.text

        # Compile + confirm the form
        review = client.post(f"/api/onboarding/{sid}/review", json={})
        assert review.status_code == 200, review.text
        errors = review.json()["form"]["validation"]["errors"]
        assert errors == [], f"form must compile clean, got: {errors}"
        confirm = client.post(f"/api/onboarding/{sid}/confirm",
                              json={"confirmed": True})
        assert confirm.status_code == 200, confirm.text
        assert confirm.json()["form"]["confirmed"] is True
        return sid

    return _run
