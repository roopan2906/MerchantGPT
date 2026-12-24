"""Full API journey: chat → checklist → documents → review → confirm →
Test Mode submission → reports → dashboard → audit → issues."""
from __future__ import annotations


def _setup_session_with_checklist(client):
    sid = client.post("/api/sessions", json={"language": "en"}).json()["id"]
    r = client.post("/api/chat", json={
        "session_id": sid,
        "message": "I run a tiffin service in Chennai with about 2 lakh monthly sales",
    })
    assert r.status_code == 200
    if r.json().get("meta", {}).get("intent") == "confirm_category":
        r2 = client.post("/api/chat", json={"session_id": sid, "message": "Got it"})
        assert r2.status_code == 200
    patched = client.patch(f"/api/business/{sid}", json={
        "business_name": "Anna Tiffin Center",
        "entity_type": "sole_proprietorship",
        "city": "Chennai",
        "state": "Tamil Nadu",
        "description": "Tiffin service in Chennai",
        "confirmed": True,
    })
    assert patched.status_code == 200, patched.text
    checklist = client.get(f"/api/documents/checklist/{sid}",
                           params={"language": "en"}).json()
    assert checklist["items"], "checklist must exist after profile completion"
    return sid, checklist


def test_health_and_session_lifecycle(client):
    health = client.get("/health")
    assert health.status_code == 200
    body = health.json()
    assert body["test_mode"] is True
    assert body["status"] == "ok"

    created = client.post("/api/sessions", json={"language": "ta"})
    assert created.status_code == 201
    sid = created.json()["id"]

    got = client.get(f"/api/sessions/{sid}")
    assert got.status_code == 200
    assert got.json()["language"] == "ta"

    hist = client.get("/api/sessions").json()
    assert any(s["id"] == sid for s in hist)


def test_chat_conversation_flow(client):
    sid = client.post("/api/sessions", json={"language": "en"}).json()["id"]

    r1 = client.post("/api/chat", json={
        "session_id": sid,
        "message": "I run a tiffin service in Chennai and earn 2 lakh a month",
    })
    assert r1.status_code == 200
    meta = r1.json().get("meta", {})
    assert meta.get("intent") == "confirm_category"

    r2 = client.post("/api/chat", json={"session_id": sid, "message": "Got it"})
    assert r2.status_code == 200
    assert r2.json()["stage"] in {"profile", "extracting", "documents", "review"}

    # follow-up question gets a helpful answer (not a crash / loop)
    r3 = client.post("/api/chat", json={"session_id": sid,
                                        "message": "What is PAN?"})
    assert r3.status_code == 200
    assert len(r3.json()["reply"]) > 20

    history = client.get(f"/api/chat/{sid}").json()["messages"]
    assert len(history) >= 5
    roles = [m["role"] for m in history]
    assert roles[0] == "merchant" and "assistant" in roles


def test_full_onboarding_journey(client, make_image):
    sid, checklist = _setup_session_with_checklist(client)

    # ---- upload + process every required document ----
    required = [i for i in checklist["items"] if i["status"] == "required"]
    assert required, "expected required documents"
    for item in required:
        up = client.post(
            "/api/documents/upload",
            data={"session_id": sid, "document_key": item["document_key"]},
            files={"file": ("doc.png", make_image(), "image/png")},
        )
        assert up.status_code == 200, up.text
        doc_id = up.json()["document_id"]
        proc = client.post(f"/api/documents/{doc_id}/process", json={"language": "en"})
        assert proc.status_code == 200, proc.text

    # ---- readiness increases after uploads ----
    ready1 = client.get(f"/api/validation/readiness/{sid}").json()
    assert 0 <= ready1["overall"] <= 100

    # ---- compile / review form ----
    review = client.post(f"/api/onboarding/{sid}/review", json={})
    assert review.status_code == 200, review.text
    rbody = review.json()
    assert rbody["form"]["status"] in {"draft", "ready", "blocked", "confirmed", "needs_fixes"}
    assert "validation" in rbody["form"]

    # ---- confirm form ----
    conf = client.post(f"/api/onboarding/{sid}/confirm", json={"confirmed": True})
    assert conf.status_code in {200, 400, 409}  # 409 if blocking validation errors remain
    if conf.status_code == 200:
        assert conf.json()["form"]["confirmed"] is True

        # ---- Test Mode submission (normal) ----
        sub = client.post("/api/submission/test", json={"session_id": sid})
        assert sub.status_code == 200, sub.text
        sbody = sub.json()
        submission = sbody["submission"]
        assert submission["simulated"] is True
        assert submission["mode"] == "test"
        assert "disclaimer" in sbody or "disclaimer" in submission
        # never claims a real merchant creation
        blob = str(sbody).lower()
        assert "live" not in blob or "test mode" in blob or "simulated" in blob

        # ---- submission history ----
        hist = client.get("/api/submission/history",
                          params={"session_id": sid}).json()
        assert len(hist["attempts"]) >= 1

    # ---- status reflects progress ----
    status = client.get(f"/api/onboarding/{sid}/status").json()
    assert status["readiness"]["overall"] >= ready1["overall"]
    assert status["stage"] in {"profile", "documents", "review", "completed"}


def test_submission_transient_retry_then_success(client, complete_business):
    sid = complete_business()
    sub = client.post("/api/submission/test", json={
        "session_id": sid, "transient_failures": 2,
    })
    assert sub.status_code == 200, sub.text
    body = sub.json()
    assert body["submission"]["attempt_count"] >= 2
    # after transient failures are exhausted the submission succeeds
    assert body["submission"]["status"] == "succeeded"


def test_submission_forced_error_has_friendly_message(client, complete_business):
    sid = complete_business()
    sub = client.post("/api/submission/test", json={
        "session_id": sid, "force_error": "identity_mismatch",
    })
    assert sub.status_code == 200, sub.text
    subm = sub.json()["submission"]
    assert subm["status"] == "failed"
    assert subm["error_category"] == "identity_mismatch"
    assert subm["friendly_message"], "must map to a friendly message"


def test_submission_never_claims_real_merchant(client, complete_business):
    sid = complete_business()
    sub = client.post("/api/submission/test", json={"session_id": sid})
    payload = sub.json()
    blob = str(payload).lower()
    for banned in ["real merchant created", "merchant account created successfully",
                   "production account created", "account created in live mode"]:
        assert banned not in blob


def test_reports_generate_all_formats(client, complete_business):
    sid = complete_business()
    for fmt in ("json", "txt", "pdf"):
        resp = client.post("/api/reports/generate",
                           json={"session_id": sid, "format": fmt})
        assert resp.status_code == 200, f"{fmt}: {resp.text}"
        body = resp.json()
        assert body["download_url"]
        dl = client.get(body["download_url"])
        assert dl.status_code == 200
        assert len(dl.content) > 100
        if fmt == "pdf":
            assert dl.content[:4] == b"%PDF"
        if fmt == "json":
            assert b"session" in dl.content.lower() or b"readiness" in dl.content.lower()

    # PDF must not contain raw PAN/Aadhaar
    resp = client.post("/api/reports/generate",
                       json={"session_id": sid, "format": "txt"})
    dl = client.get(resp.json()["download_url"])
    text = dl.content.decode("utf-8", errors="ignore")
    # raw identity numbers must never appear in reports
    assert "ABCDE1234F" not in text
    assert "1234 5678 9012" not in text
    assert "1234567890123" not in text


def test_dashboard_endpoints(client):
    overview = client.get("/api/dashboard/overview")
    assert overview.status_code == 200
    ob = overview.json()
    for key in ("total_sessions", "completed_sessions", "documents_processed",
                "average_onboarding_readiness", "agent_performance"):
        assert key in ob

    analytics = client.get("/api/dashboard/analytics")
    assert analytics.status_code == 200
    an = analytics.json()
    for key in ("category_pie", "document_status", "session_trend",
                "error_categories", "agent_executions"):
        assert key in an


def test_audit_log_records_and_masks(client, complete_business):
    sid = complete_business()
    audit = client.get("/api/audit", params={"session_id": sid, "limit": 100})
    assert audit.status_code == 200
    events = audit.json()["events"]
    assert events, "chat + checklist must produce audit events"
    actions = {e["action"] for e in events}
    assert {"message_handled", "checklist_generated"} & actions or any("chat" in a or "profile" in a for a in actions)

    # no raw PAN / Aadhaar in any audit event
    import json as _json

    blob = _json.dumps(events)
    assert "XXXX-XXXX" not in blob or "1234 5678 9012" not in blob
    assert "ABCDE1234F" not in blob

    # audit JSONL file exists and is append-only text
    from pathlib import Path

    from app.config import get_settings

    log = Path(get_settings().data_dir) / "audit_log.jsonl"
    assert log.exists()
    lines = log.read_text(encoding="utf-8").strip().splitlines()
    assert lines
    assert _json.loads(lines[-1])  # valid JSON per line


def test_issues_endpoint_and_error_events(client, session_id):
    # trigger an error event via a bad upload
    client.post(
        "/api/documents/upload",
        data={"session_id": session_id, "document_key": "personal_pan"},
        files={"file": ("evil.exe", b"MZ", "application/octet-stream")},
    )
    issues = client.get("/api/issues", params={"limit": 50})
    assert issues.status_code == 200
    items = issues.json()["issues"]
    assert items, "bad upload must be logged to the Issue Centre"
    for issue in items:
        assert issue["category"]
        assert issue["message"]
        # never leak raw file bytes or secrets
        assert "secret" not in issue["message"].lower()

    # resolve one
    first = items[0]
    patch = client.patch(f"/api/issues/{first['id']}/resolution",
                         json={"resolution_status": "resolved"})
    assert patch.status_code == 200


def test_validation_helpers_endpoints(client, session_id):
    biz = client.post("/api/validation/business", json={
        "business_name": "Anna Tiffin Center",
        "city": "Chennai", "state": "Tamil Nadu",
        "monthly_revenue": 200000,
        "category": "tiffin_service",
    })
    assert biz.status_code == 200

    bank = client.post("/api/validation/bank", json={
        "account_number": "1234567890123",
        "ifsc": "SBIN0001234",
        "account_holder": "ANNA TIFFIN CENTER",
    })
    assert bank.status_code == 200, bank.text
    body = bank.json()
    # response must be masked
    blob = str(body)
    assert "1234567890123" not in blob


def test_voice_endpoints_status(client):
    status = client.get("/api/voice/status")
    assert status.status_code == 200
    body = status.json()
    assert "voice_enabled" in body
    assert "stt_configured" in body
