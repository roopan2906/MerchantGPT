"""What Broke — troubleshooting centre with filtering, search and resolution."""
from __future__ import annotations

import streamlit as st

import api_client
from components import design


def render() -> None:
    st.markdown(
        f'<div style="font-size:1.35rem;font-weight:700;color:{design.NAVY};">🛠️ What Broke</div>',
        unsafe_allow_html=True,
    )
    st.markdown(
        '<span class="mgpt-badge badge-neutral">Safe for display — no secrets, no document contents</span>',
        unsafe_allow_html=True,
    )

    try:
        data = api_client.get("/api/issues", params={"limit": 200})
    except api_client.ApiError as exc:
        st.error(exc.message)
        return

    issues = data.get("issues", [])

    # ---- filters ----
    f1, f2, f3 = st.columns([3, 2, 2])
    categories = sorted({i["category"] for i in issues})
    category = f1.selectbox("Category", ["All"] + categories, key="issue_cat")
    status = f2.selectbox("Status", ["All", "open", "in_review", "resolved", "dismissed"],
                          key="issue_status")
    search = f3.text_input("Search", key="issue_search")

    filtered = issues
    if category != "All":
        filtered = [i for i in filtered if i["category"] == category]
    if status != "All":
        filtered = [i for i in filtered if i["resolution_status"] == status]
    if search:
        s = search.lower()
        filtered = [i for i in filtered if s in (i.get("message", "") + i.get("technical", "")).lower()]

    # ---- counts ----
    counts = {}
    for i in issues:
        counts[i["category"]] = counts.get(i["category"], 0) + 1
    if counts:
        st.markdown("".join(
            f'<span class="mgpt-badge badge-neutral">{k}: {v}</span>' for k, v in counts.items()
        ), unsafe_allow_html=True)

    st.markdown("")
    if not filtered:
        st.success("Nothing matches these filters — either no issues, or all resolved 🎉")
        return

    for issue in filtered:
        sev_badge = design.status_badge(issue["resolution_status"])
        with st.container():
            st.markdown(
                f'<div class="mgpt-card">'
                f'<div style="display:flex;justify-content:space-between;align-items:center;">'
                f'<b style="color:{design.NAVY};">{issue["category"].replace("_", " ").title()}</b>'
                f"{sev_badge}</div>"
                f'<p style="margin:8px 0 4px 0;">{issue.get("message")}</p>'
                f'<div class="mgpt-muted">Agent: <b>{issue.get("agent") or "—"}</b> · '
                f'Time: <b>{(issue.get("timestamp") or "")[:19].replace("T", " ")}</b> · '
                f'Session: <b>{(issue.get("session_id") or "—")[:10]}</b></div>'
                f"</div>",
                unsafe_allow_html=True,
            )
            with st.expander(f"Technical detail & fix — {issue['category']}"):
                st.code(issue.get("technical") or "(none)", language="text")
                st.info(f"💡 Suggested fix: {issue.get('suggested_fix') or 'See documentation.'}")
                if issue.get("meta"):
                    st.json(issue["meta"])
                rc1, rc2 = st.columns([3, 1])
                new_status = rc1.selectbox(
                    "Resolution status",
                    ["open", "in_review", "resolved", "dismissed"],
                    index=["open", "in_review", "resolved", "dismissed"].index(
                        issue["resolution_status"]
                    ),
                    key=f"res_{issue['id']}",
                )
                if rc2.button("Update", key=f"resbtn_{issue['id']}", width="stretch"):
                    try:
                        api_client.patch(f"/api/issues/{issue['id']}/resolution",
                                         {"resolution_status": new_status})
                        st.rerun()
                    except api_client.ApiError as exc:
                        st.error(exc.message)
            st.markdown("")

    # ---- client-side error reporting ----
    with st.expander("📮 Report a problem from my browser"):
        msg = st.text_area("What went wrong?", key="report_msg")
        if st.button("Send to Issue Centre", type="primary", disabled=not msg.strip()):
            try:
                api_client.post("/api/issues", {
                    "session_id": st.session_state.get("sid"),
                    "category": "network_error",
                    "message": msg.strip()[:500],
                    "agent": "client",
                })
                st.success("Reported ✓ — thank you!")
                st.rerun()
            except api_client.ApiError as exc:
                st.error(exc.message)
