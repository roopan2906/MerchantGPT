"""Settings — connection, language, voice, rules admin, session data."""
from __future__ import annotations

import streamlit as st

import api_client
from components import design


def render() -> None:
    st.markdown(
        f'<div style="font-size:1.35rem;font-weight:700;color:{design.NAVY};">⚙️ Settings</div>',
        unsafe_allow_html=True,
    )

    tabs = st.tabs(["System", "Rules admin", "Session & data", "About"])

    # ------------------------------------------------------------ system
    with tabs[0]:
        try:
            health = api_client.get("/health")
            conn = {"connected": True, **health}
        except api_client.ApiError:
            conn = {"connected": False}
        s1, s2, s3 = st.columns(3)
        s1.metric("Backend", "Online" if conn.get("connected") else "Offline")
        s2.metric("Test mode", "ON" if conn.get("test_mode") else "OFF")
        s3.metric("OCR engine", "Available" if conn.get("ocr_available") else "Not installed")
        s4, s5, s6 = st.columns(3)
        s4.metric("External AI", "Enabled" if conn.get("external_ai_enabled") else "Disabled")
        s5.metric("Voice", "Enabled" if conn.get("voice_enabled") else "Disabled")
        s6.metric("API version", conn.get("version", "—"))
        st.caption(
            "OCR fallback: without Tesseract you can still enter and confirm document details "
            "manually — all validation stays deterministic. "
            "External AI requires OPENAI_API_KEY + ENABLE_EXTERNAL_AI=true."
        )
        if st.button("🔁 Re-check connection"):
            st.session_state.connection = api_client.check_connection()
            st.rerun()

    # ------------------------------------------------------------ rules
    with tabs[1]:
        st.caption("Versioned, auditable rules. The LLM can never modify these. "
                   "Config changes bump the rule version automatically.")
        try:
            rules_data = api_client.get("/api/rules")
            rules = rules_data.get("rules", [])
        except api_client.ApiError as exc:
            st.error(exc.message)
            rules = []

        f1, f2 = st.columns([2, 1])
        types = sorted({r["rule_type"] for r in rules})
        rtype = f1.selectbox("Rule type", ["All"] + types, key="rule_type_filter")
        active_only = f2.checkbox("Active only", key="rule_active_only")

        shown = [r for r in rules if (rtype == "All" or r["rule_type"] == rtype)
                 and (not active_only or r["active"])]
        st.dataframe(
            [
                {
                    "key": r["rule_key"], "type": r["rule_type"], "version": r["version"],
                    "active": r["active"], "updated": (r.get("last_updated") or "")[:10],
                    "description": (r.get("description") or "")[:60],
                }
                for r in shown
            ],
            width="stretch", hide_index=True,
        )

        with st.expander("View / edit a rule config"):
            if shown:
                rule = st.selectbox("Rule", [r["rule_key"] for r in shown], key="rule_pick")
                row = next(r for r in shown if r["rule_key"] == rule)
                st.json(row.get("config", {}))
                with st.form("rule_edit"):
                    new_config = st.text_area(
                        "Config (JSON)",
                        value=__import__("json").dumps(row.get("config", {}), indent=2, ensure_ascii=False),
                        height=240,
                    )
                    c1, c2 = st.columns(2)
                    activate = c1.checkbox("Active", value=bool(row["active"]))
                    if c2.form_submit_button("💾 Save (bumps version)", type="primary"):
                        import json as _json

                        try:
                            parsed = _json.loads(new_config)
                        except ValueError:
                            st.error("Invalid JSON — not saved.")
                        else:
                            try:
                                api_client.patch(f"/api/rules/{row['id']}",
                                                 {"config": parsed, "active": activate})
                                st.success("Saved ✓ (version bumped)")
                                st.rerun()
                            except api_client.ApiError as exc:
                                st.error(exc.message)

        with st.expander("Create a new rule"):
            with st.form("rule_create"):
                rk = st.text_input("rule_key", placeholder="doc_req_custom_thing")
                rt = st.text_input("rule_type", placeholder="document_requirement")
                rd = st.text_area("description")
                rc = st.text_area("config (JSON)", value="{}")
                if st.form_submit_button("Create", type="primary"):
                    import json as _json

                    try:
                        parsed = _json.loads(rc)
                        api_client.post("/api/rules", {
                            "rule_key": rk, "rule_type": rt,
                            "description": rd, "config": parsed,
                        })
                        st.success("Created ✓")
                        st.rerun()
                    except (ValueError, api_client.ApiError) as exc:
                        st.error(str(exc))

    # ------------------------------------------------------------ session
    with tabs[2]:
        sid = st.session_state.get("sid")
        if not sid:
            st.info("No active session.")
        else:
            st.code(f"Session ID: {sid}", language="text")
            sc1, sc2 = st.columns(2)
            if sc1.button("⬇️ Export onboarding summary (JSON)"):
                try:
                    summary = api_client.get(f"/api/sessions/{sid}/summary")
                    import json as _json

                    st.download_button(
                        "Save summary.json",
                        _json.dumps(summary, indent=2, ensure_ascii=False),
                        file_name="onboarding_summary.json",
                        key="save_summary",
                    )
                except api_client.ApiError as exc:
                    st.error(exc.message)
            if sc2.button("🗑️ Delete session & documents", type="primary"):
                st.session_state["confirm_delete"] = True
            if st.session_state.get("confirm_delete"):
                st.warning("This permanently deletes the session and all stored documents.")
                dc1, dc2 = st.columns(2)
                if dc1.button("Yes, delete everything"):
                    try:
                        api_client.delete(f"/api/sessions/{sid}")
                    except api_client.ApiError:
                        pass
                    st.session_state.sid = None
                    st.session_state.pop("confirm_delete", None)
                    st.session_state.page = "Welcome"
                    st.rerun()
                if dc2.button("Cancel"):
                    st.session_state.pop("confirm_delete", None)
                    st.rerun()

            st.markdown("")
            st.caption("Documents are stored under backend/uploads/ with randomised filenames; "
                       "the audit log is at backend/data/audit_log.jsonl (append-only).")

    # ------------------------------------------------------------ about
    with tabs[3]:
        st.markdown(
            f"""
            <div class="mgpt-card">
            <h3 style="margin-top:0;color:{design.NAVY};">MerchantGPT</h3>
            <p><i>Simplifying Merchant Onboarding, One Conversation at a Time.</i></p>
            <ul style="line-height:1.9;">
                <li><b>Agents:</b> Business Identification · Document Requirement Advisor ·
                Document OCR &amp; Validation · Merchant Form Compiler (+ conversational agent)</li>
                <li><b>Languages:</b> Tamil · Hindi · English · Hinglish · Telugu · Kannada</li>
                <li><b>Payments:</b> Test Mode only — simulated submissions, clearly labelled;
                no real merchant accounts are created</li>
                <li><b>Privacy:</b> Aadhaar always masked · PAN masked in logs/reports ·
                local document storage with randomised names · no unnecessary accounts</li>
            </ul>
            <p class="mgpt-muted">API docs: <code>/docs</code> on the backend port.</p>
            </div>
            """,
            unsafe_allow_html=True,
        )
