"""Audit History page — append-only, masked agent activity log."""
from __future__ import annotations

import streamlit as st

import api_client
from components import design


def render() -> None:
    st.markdown(
        f'<div style="font-size:1.35rem;font-weight:700;color:{design.NAVY};">🧾 Audit History</div>',
        unsafe_allow_html=True,
    )
    st.markdown(
        '<span class="mgpt-badge badge-neutral">Append-only</span>'
        '<span class="mgpt-badge badge-ok">PAN / Aadhaar / accounts masked</span>',
        unsafe_allow_html=True,
    )
    design.muted("Every significant agent action is recorded to data/audit_log.jsonl and the "
                 "audit_events table. Raw identity data never appears here.")

    f1, f2, f3 = st.columns([3, 2, 1])
    scope = f1.radio("Scope", ["This session", "All sessions"], horizontal=True, key="audit_scope")
    agent_filter = f2.text_input("Filter by agent", key="audit_agent")
    limit = f3.number_input("Limit", 10, 500, 100, key="audit_limit")

    params = {"limit": int(limit)}
    if scope == "This session" and st.session_state.get("sid"):
        params["session_id"] = st.session_state.sid
    if agent_filter:
        params["agent"] = agent_filter

    try:
        data = api_client.get("/api/audit", params=params)
        events = data.get("events", [])
    except api_client.ApiError as exc:
        st.error(exc.message)
        return

    if not events:
        st.info("No audit events for this filter yet.")
        return

    st.dataframe(
        [
            {
                "time": (e.get("timestamp") or "")[:19].replace("T", " "),
                "agent": e.get("agent"),
                "action": e.get("action"),
                "method": e.get("method") or "—",
                "confidence": e.get("confidence"),
                "status": e.get("status"),
                "error": e.get("error_category") or "—",
                "summary": (e.get("output_summary") or "")[:90],
            }
            for e in events
        ],
        width="stretch", hide_index=True,
    )

    with st.expander("Raw event detail (JSON)"):
        st.json(events[:20])

    st.caption(data.get("note", ""))
