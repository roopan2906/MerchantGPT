"""Smart Mismatch Resolution Centre."""
from __future__ import annotations

import streamlit as st

import api_client
from components import design


def render() -> None:
    sid = st.session_state.get("sid")
    st.markdown(
        f'<div style="font-size:1.35rem;font-weight:700;color:{design.NAVY};">'
        f"🧩 Smart Mismatch Resolution Centre</div>",
        unsafe_allow_html=True,
    )
    design.muted(
        "Every document inconsistency in one workspace — explained in plain language, "
        "with original values, suggested corrections and tracked resolution status. "
        "Source documents are never modified automatically."
    )
    if not sid:
        design.empty_state("No session yet", "Start onboarding from the Welcome page first.")
        return

    try:
        data = api_client.get(f"/api/validation/issues/{sid}")
    except api_client.ApiError as exc:
        st.error(exc.message)
        return

    issues = data.get("issues", [])
    open_count = data.get("open_count", 0)

    m1, m2, m3 = st.columns(3)
    m1.metric("Open issues", open_count)
    m2.metric("Total tracked", len(issues))
    m3.metric("Resolved / dismissed",
              sum(1 for i in issues if i["resolution_status"] in {"resolved", "dismissed"}))

    if not issues:
        design.empty_state(
            "No inconsistencies found ✓",
            "Once you process multiple documents, any name mismatches, format problems "
            "or missing items will appear here.",
        )
        return

    for issue in issues:
        sev = issue.get("severity", "warning")
        badge_cls = "badge-error" if sev == "error" else "badge-warn"
        with st.container():
            st.markdown(
                f'<div class="mgpt-card">'
                f'<div style="display:flex;justify-content:space-between;align-items:center;">'
                f'<b style="color:{design.NAVY};">{issue["title"]}</b>'
                f'<span><span class="mgpt-badge {badge_cls}">{sev}</span> '
                f'{design.status_badge(issue["resolution_status"])}</span></div>'
                f'<p style="margin:10px 0 4px 0;"><b>The problem:</b> {issue.get("explanation") or "—"}</p>'
                f'<p style="margin:0 0 4px 0;"><b>Why it matters:</b> {issue.get("why_it_matters") or ""}</p>'
                f'<p style="margin:0;"><b>Suggested action:</b> {issue.get("suggested_correction") or "—"}</p>'
                f"</div>",
                unsafe_allow_html=True,
            )
            with st.expander("Original values & resolution"):
                st.json(issue.get("original_values", {}))
                if issue.get("resolution_note"):
                    st.caption(f"Note: {issue['resolution_note']}")
                rc1, rc2, rc3 = st.columns([3, 2, 1])
                new_status = rc1.selectbox(
                    "Status",
                    ["open", "in_review", "resolved", "dismissed"],
                    index=["open", "in_review", "resolved", "dismissed"].index(
                        issue["resolution_status"]
                    ),
                    key=f"mm_status_{issue['type']}_{issue['id']}",
                )
                note = rc2.text_input(
                    "Note (optional)",
                    key=f"mm_note_{issue['type']}_{issue['id']}",
                    placeholder="e.g. Confirmed both names are correct",
                )
                if rc3.button("💾 Save", key=f"mm_save_{issue['type']}_{issue['id']}",
                              width="stretch"):
                    path = (
                        f"/api/validation/name-matches/{issue['id']}/resolution"
                        if issue["type"] == "name_match"
                        else f"/api/validation/validations/{issue['id']}/resolution"
                    )
                    try:
                        api_client.patch(path, {
                            "resolution_status": new_status,
                            "note": note or None,
                        })
                        st.success("Saved ✓")
                        st.rerun()
                    except api_client.ApiError as exc:
                        st.error(exc.message)
            st.markdown("")
