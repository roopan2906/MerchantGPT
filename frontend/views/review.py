"""Review & Submit page — form preview, edit, confirm, Test Mode submission."""
from __future__ import annotations

import json

import streamlit as st

import api_client
from components import design


def render() -> None:
    sid = st.session_state.get("sid")
    st.markdown(
        f'<div style="font-size:1.35rem;font-weight:700;color:{design.NAVY};">'
        f"✅ Review &amp; Submit</div>",
        unsafe_allow_html=True,
    )
    st.markdown(
        '<span class="mgpt-badge badge-test">TEST MODE — submissions are simulated</span>',
        unsafe_allow_html=True,
    )
    if not sid:
        design.empty_state("No session yet", "Start onboarding from the Welcome page first.")
        return

    # ---------------- readiness + status ----------------
    try:
        status = api_client.get(f"/api/onboarding/{sid}/status")
    except api_client.ApiError as exc:
        st.error(exc.message)
        return

    readiness = status.get("readiness", {})
    design.stage_tracker(status.get("stage_index", 0))

    r1, r2 = st.columns([1, 3])
    with r1:
        st.plotly_chart(
            __import__("components.charts", fromlist=["readiness_gauge"]).readiness_gauge(
                readiness.get("overall", 0)
            ),
            width="stretch", key="gauge_review",
        )
    with r2:
        design.markdown_header("Outstanding actions")
        issues = readiness.get("outstanding_issues") or []
        if not issues:
            st.success("Everything looks complete ✓")
        for issue in issues[:6]:
            st.markdown(f"- {issue}")
        design.muted(readiness.get("disclaimer", ""))

    st.markdown("")
    design.markdown_header("Merchant form")

    # ---------------- compile / refresh ----------------
    col_a, col_b = st.columns([2, 1])
    if col_a.button("🧾 Compile / refresh form", type="primary"):
        with st.spinner("Compiling MerchantFormData…"):
            try:
                st.session_state["review_result"] = api_client.post(
                    f"/api/onboarding/{sid}/review", {}
                )
                st.rerun()
            except api_client.ApiError as exc:
                st.error(exc.message)

    review = st.session_state.get("review_result")
    if not review:
        # Try loading current state from status
        if status.get("form_status") not in {"absent", "draft"}:
            st.info("A compiled form exists — click refresh to view it.")
        design.muted("The form compiler combines your profile, OCR extractions, checklist and "
                     "name-match results into a single structured MerchantFormData.")
        return

    form = review["form"]
    data = form.get("data", {})
    validation = form.get("validation", {})

    # ---------------- validation summary ----------------
    v1, v2, v3 = st.columns(3)
    errors = validation.get("errors", [])
    warnings = validation.get("warnings", [])
    v1.markdown(f"**Status**<br/>{design.status_badge(form['status'])}", unsafe_allow_html=True)
    v2.metric("Blocking errors", len(errors))
    v3.metric("Warnings", len(warnings))

    if errors:
        st.markdown("**Blocking issues**")
        for e in errors:
            st.error(f"**{e.get('field')}** — {e.get('message')}")
    if warnings:
        st.markdown("**Warnings (non-blocking)**")
        for w in warnings:
            st.warning(f"**{w.get('field', '')}** — {w.get('message')}")

    # ---------------- preview (masked) ----------------
    with st.expander("📄 MerchantFormData preview (sensitive values masked)", expanded=True):
        st.json(data)

    # ---------------- confirm ----------------
    st.markdown("")
    design.markdown_header("Merchant confirmation")
    if form.get("confirmed"):
        st.success(f"Form confirmed ✓ (version {form.get('version')})")
    else:
        st.caption("Confirm that the information above is correct before Test Mode submission.")
        confirm = st.checkbox("I confirm the information is correct and may be used for the "
                              "simulated submission")
        if st.button("✅ Confirm form", type="primary", disabled=not confirm or bool(errors)):
            try:
                resp = api_client.post(f"/api/onboarding/{sid}/confirm", {"confirmed": True})
                st.session_state["review_result"]["form"] = resp["form"]
                st.success("Confirmed ✓ — you can submit in Test Mode.")
                st.rerun()
            except api_client.ApiError as exc:
                detail = exc.detail if isinstance(exc.detail, dict) else {}
                st.error(exc.message)
                for e in detail.get("errors", []):
                    st.caption(f"• {e.get('message')}")

    # ---------------- submission ----------------
    st.markdown("")
    design.markdown_header("Test Mode submission")
    st.markdown(
        '<div class="mgpt-card">'
        "<p style='margin:0 0 6px 0;'>This prepares the merchant onboarding payload, validates it, "
        "and performs a <b>simulated</b> submission. It does <b>not</b> create a real Razorpay "
        "merchant account.</p>"
        '<span class="mgpt-badge badge-test">SIMULATED</span>'
        '<span class="mgpt-badge badge-info">Retryable errors: max 3 retries · 2s exponential backoff</span>'
        "</div>",
        unsafe_allow_html=True,
    )

    sub1, sub2 = st.columns([3, 1])
    scenario = sub1.selectbox(
        "Demo scenario",
        ["Normal success", "Inject: rate limit (retries then succeeds)",
         "Inject: service unavailable (retries then succeeds)",
         "Inject error: identity_mismatch", "Inject error: bank_details_issue",
         "Inject error: invalid_document", "Inject error: missing_required_field"],
        key="sub_scenario",
    )
    submitted = sub2.button("🚀 Submit (Test)", type="primary",
                            disabled=not form.get("confirmed"))

    if submitted:
        body = {"session_id": sid, "transient_failures": 0, "force_error": None}
        if "rate limit" in scenario:
            body["transient_failures"] = 2
        elif "service unavailable" in scenario:
            body["transient_failures"] = 3
        elif "Inject error" in scenario:
            body["force_error"] = scenario.split(": ")[1]
        with st.spinner("Submitting (simulated)…"):
            try:
                result = api_client.post("/api/submission/test", body)
                st.session_state["last_submission"] = result
                st.rerun()
            except api_client.ApiError as exc:
                st.error(exc.message)

    last = st.session_state.get("last_submission")
    if last:
        sub = last["submission"]
        if sub["status"] == "succeeded":
            st.success(
                f"✅ Simulated submission succeeded — reference `{sub.get('merchant_reference')}` "
                f"(attempts: {sub.get('attempt_count')})"
            )
        else:
            st.error(
                f"❌ Submission failed: **{sub.get('error_category')}** — {sub.get('friendly_message')}"
            )
        st.caption(sub.get("disclaimer", ""))
        with st.expander("Payload preview (masked)"):
            st.json(last.get("payload_preview", {}))

    # ---------------- history ----------------
    st.markdown("")
    design.markdown_header("Submission history")
    try:
        history = api_client.get("/api/submission/history", params={"session_id": sid})
        attempts = history.get("attempts", [])
    except api_client.ApiError:
        attempts = []
    if not attempts:
        st.caption("No submissions yet.")
    else:
        st.dataframe(
            [
                {
                    "time": a["created_at"][:19].replace("T", " ") if a.get("created_at") else "",
                    "mode": a["mode"],
                    "status": a["status"],
                    "category": a.get("error_category") or "—",
                    "attempts": a["attempt_count"],
                    "simulated": a["simulated"],
                }
                for a in attempts
            ],
            width="stretch", hide_index=True,
        )
        st.caption(history.get("disclaimer", ""))

    # ---------------- report download ----------------
    st.markdown("")
    design.markdown_header("Reports")
    rc1, rc2, rc3 = st.columns(3)
    for col, fmt in zip([rc1, rc2, rc3], ["json", "txt", "pdf"]):
        if col.button(f"⬇️ Download .{fmt.upper()}", key=f"rep_{fmt}", width="stretch"):
            try:
                resp = api_client.post("/api/reports/generate",
                                       {"session_id": sid, "format": fmt})
                content = api_client.download(resp["download_url"])
                st.download_button(
                    f"Save onboarding report.{fmt}", content,
                    file_name=f"merchantgpt_report.{fmt}", key=f"save_{fmt}",
                )
            except api_client.ApiError as exc:
                st.error(exc.message)
