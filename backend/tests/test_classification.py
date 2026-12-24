"""Business identification agent — multilingual classification tests."""
from __future__ import annotations

from app.agents.business_identification import (
    ClassificationResult,
    classify_business,
    extract_entity_type,
    extract_revenue,
)
from app.data.taxonomy import TAXONOMY

TAXONOMY_KEYS = {t["key"] for t in TAXONOMY}


def test_taxonomy_has_97_entries():
    assert len(TAXONOMY) == 97


def test_tamil_classification(db_session):
    res = classify_business("எனக்கு ஒரு அழகு நிலையம் உள்ளது", db_session)
    assert res.category == "beauty_salon"
    assert 0 < res.confidence <= 1
    assert res.explanation


def test_english_classification(db_session):
    res = classify_business(
        "I run a tiffin service in Chennai with monthly sales of 2 lakh rupees", db_session
    )
    assert res.category == "tiffin_service"


def test_hindi_classification(db_session):
    res = classify_business("हमारी किराने की दुकान है", db_session)
    assert res.category == "kirana_store"


def test_telugu_classification(db_session):
    res = classify_business("మా దగ్గర టైలరింగ్ షాప్ ఉంది", db_session)
    assert res.category == "tailoring_shop"


def test_hinglish_classification(db_session):
    res = classify_business("Mera Chennai mein tiffin service hai", db_session)
    assert res.category == "tiffin_service"


def test_revenue_extraction():
    rev = extract_revenue("My monthly sales are about 1.2 crore rupees")
    assert rev.get("monthly") == 12_000_000

    rev2 = extract_revenue("we make around 2 lakh a month")
    assert rev2.get("monthly") == 200_000


def test_entity_type_extraction():
    ent = extract_entity_type("We are a private limited company")
    assert ent.get("entity_type") == "private_limited"


def test_llm_cannot_invent_category(db_session, monkeypatch):
    """An LLM returning a bogus category must never reach the profile."""
    bogus = ClassificationResult(
        category="definitely_not_a_real_category",
        display_name="Fake",
        method="llm",
        confidence=0.99,
        explanation="invented by llm",
    )
    monkeypatch.setattr(
        "app.agents.business_identification._llm_classify",
        lambda text: bogus,
    )
    # No keyword hits → the (bogus) LLM path is exercised
    res = classify_business("zzz qqq unknown activity xyzzy", db_session)
    assert res.category is None or res.category in TAXONOMY_KEYS
    assert res.category != "definitely_not_a_real_category"


def test_llm_validated_on_ambiguous_path(db_session, monkeypatch):
    valid = ClassificationResult(
        category="kirana_store", display_name="Kirana", method="llm",
        confidence=0.9, explanation="llm pick",
    )
    monkeypatch.setattr(
        "app.agents.business_identification._llm_classify", lambda text: valid
    )
    res = classify_business("general store kirana kirana kirana", db_session)
    assert res.category in TAXONOMY_KEYS


def test_profile_persistence_and_stage(client):
    sid = client.post("/api/sessions", json={"language": "en"}).json()["id"]
    r = client.post("/api/chat", json={
        "session_id": sid,
        "message": "I run a beauty parlour in Coimbatore, turnover about 3 lakh monthly",
    })
    assert r.status_code == 200
    profile = r.json().get("profile") or {}
    assert profile.get("category") == "beauty_salon"
    assert profile.get("city")

    got = client.get(f"/api/business/{sid}")
    assert got.status_code == 200
    assert got.json()["profile"]["category"] == "beauty_salon"


def test_language_manual_override(client):
    sid = client.post("/api/sessions", json={"language": "en"}).json()["id"]
    r = client.post("/api/chat", json={
        "session_id": sid, "message": "எனக்கு ஒரு டிபன் செண்டர் உள்ளது", "language": "en",
    })
    assert r.status_code == 200
    assert r.json()["language"] == "en"
