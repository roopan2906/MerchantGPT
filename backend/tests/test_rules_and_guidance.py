"""Versioned rules engine, document checklist, GST guidance, MCC."""
from __future__ import annotations

from app.data.rules_data import DOC_RULES
from app.data.taxonomy import TAXONOMY


def test_doc_rules_count_and_versions():
    assert len(DOC_RULES) == 14
    for rule in DOC_RULES:
        assert rule.get("rule_key")
        assert rule.get("document_key")
        assert rule.get("applies_to")


def _confirmed_sid(client, message, **profile_extra):
    sid = client.post("/api/sessions", json={"language": "en"}).json()["id"]
    r = client.post("/api/chat", json={"session_id": sid, "message": message})
    assert r.status_code == 200
    if r.json().get("meta", {}).get("intent") == "confirm_category":
        client.post("/api/chat", json={"session_id": sid, "message": "Got it"})
    body = {"entity_type": "sole_proprietorship", "city": "Chennai",
            "state": "Tamil Nadu", "description": "small business", "confirmed": True}
    body.update(profile_extra)
    patched = client.patch(f"/api/business/{sid}", json=body)
    assert patched.status_code == 200, patched.text
    return sid


def test_checklist_generation_for_tiffin(client):
    sid = _confirmed_sid(
        client, "I run a tiffin service in Chennai and earn about 2 lakh a month"
    )
    resp = client.get(f"/api/documents/checklist/{sid}", params={"language": "en"})
    assert resp.status_code == 200
    data = resp.json()
    assert data["items"], "checklist must not be empty"
    keys = {i["document_key"] for i in data["items"]}
    assert "personal_pan" in keys
    summary = data["summary"]
    assert summary["required_total"] >= 1
    assert summary["total"] == len(data["items"])
    # every item carries rule provenance
    for item in data["items"]:
        assert item["rule_source"]
        assert item["rule_version"]


def test_checklist_not_needed_status_present(client):
    sid = _confirmed_sid(
        client,
        "Freelance photographer working from home, around 50 thousand a month",
        entity_type="individual",
    )
    data = client.get(f"/api/documents/checklist/{sid}", params={"language": "en"}).json()
    statuses = {i["status"] for i in data["items"]}
    # at least one non-required category of items (conditional/optional/not_needed)
    assert statuses - {"required"}


def test_gst_guidance_never_claims_exemption(client):
    sid = _confirmed_sid(
        client, "Small tea stall in Madurai, 8 lakh a year, no GST registration",
        city="Madurai", state="Tamil Nadu",
    )
    guide = client.get(f"/api/business/{sid}/guidance").json()
    gst = guide["gst"]
    assert gst["status"] in {"not_needed", "registration_indicated", "likely_required",
                             "recommended", "required", "unknown",
                             "below_threshold_not_a_conclusion"}
    lowered = (gst.get("indication", "") + gst.get("disclaimer", "")).lower()
    # no exemption claim anywhere
    for banned in ["you are exempt", "gst exempt", "no gst needed for you",
                   "legally exempt", "you don't need gst"]:
        assert banned not in lowered
    assert gst.get("disclaimer"), "GST guidance must carry a disclaimer"
    assert gst.get("version")


def test_gst_high_revenue_indicates_registration(client):
    sid = client.post("/api/sessions", json={"language": "en"}).json()["id"]
    r = client.post("/api/chat", json={
        "session_id": sid,
        "message": "Wholesale electronics distributor, turnover 4 crore annually",
    })
    if r.json().get("meta", {}).get("intent") == "confirm_category":
        client.post("/api/chat", json={"session_id": sid, "message": "Got it"})
    gst = client.get(f"/api/business/{sid}/guidance").json()["gst"]
    status = gst["status"]
    assert status not in {"not_needed"}, "high turnover must not be marked exempt"


def test_mcc_recommendation_has_disclaimer(client):
    sid = _confirmed_sid(client, "I run a restaurant in Bangalore",
                         city="Bangalore", state="Karnataka")
    guide = client.get(f"/api/business/{sid}/guidance").json()
    mcc = guide["mcc"]
    assert mcc.get("recommended")
    assert mcc.get("disclaimer")
    assert mcc.get("version")


def test_rules_endpoint_and_taxonomy(client):
    rules = client.get("/api/rules").json()["rules"]
    assert len(rules) >= 6
    types = {r["rule_type"] for r in rules}
    assert "document_requirement" in types

    tax = client.get("/api/rules/reference/taxonomy").json()
    entries = tax.get("taxonomy") or []
    assert len(entries) == 97

    edu = client.get("/api/rules/reference/education", params={"language": "ta"}).json()
    topics = edu.get("topics", [])
    assert len(topics) >= 8
    assert any(t.get("title") for t in topics)


def test_rules_edit_bumps_version_and_is_audited(client):
    rules = client.get("/api/rules").json()["rules"]
    rule = next(r for r in rules if r["rule_type"] == "document_requirement")
    old_version = rule["version"]
    new_config = dict(rule.get("config") or {})
    new_config["demo_flag"] = True
    resp = client.patch(f"/api/rules/{rule['id']}", json={"config": new_config})
    assert resp.status_code == 200
    updated = resp.json()
    assert updated["version"] > old_version

    # audit event recorded
    audit = client.get("/api/audit", params={"limit": 50}).json()["events"]
    assert any(e["action"].startswith("rule.") or "rule" in e["action"] for e in audit)

    # restore
    old_config = rule.get("config") or {}
    client.patch(f"/api/rules/{rule['id']}", json={"config": old_config,
                                                   "active": rule["active"]})


def test_taxonomy_endpoint_has_multilingual_names(client):
    tax = client.get("/api/rules/reference/taxonomy").json()
    entries = tax.get("taxonomy") or tax.get("entries") or []
    tiffin = next(e for e in entries if e.get("category_key") == "tiffin_service")
    name = tiffin.get("name") or {}
    if isinstance(name, dict):
        assert "ta" in name and "hi" in name
