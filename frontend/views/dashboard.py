"""Merchant Dashboard — KPIs and Plotly charts from real records."""
from __future__ import annotations

import streamlit as st

import api_client
from components import charts, design


def render() -> None:
    st.markdown(
        f'<div style="font-size:1.35rem;font-weight:700;color:{design.NAVY};">'
        f"📊 Merchant Dashboard</div>",
        unsafe_allow_html=True,
    )
    design.muted("Every number and chart below is computed from actual records — nothing is invented.")

    try:
        overview = api_client.get("/api/dashboard/overview")
        analytics = api_client.get("/api/dashboard/analytics")
    except api_client.ApiError as exc:
        st.error(f"Cannot load dashboard: {exc.message}")
        return

    # ---- KPI row ----
    k1, k2, k3, k4 = st.columns(4)
    k1.metric("Total sessions", overview.get("total_sessions", 0))
    k2.metric("Completed", overview.get("completed_sessions", 0))
    k3.metric("Pending", overview.get("pending_sessions", 0))
    k4.metric("Documents processed", overview.get("documents_processed", 0))

    k5, k6, k7, k8 = st.columns(4)
    k5.metric("Validation success", f"{overview.get('validation_success_rate', 0)}%")
    k6.metric("Mismatches", overview.get("mismatch_count", 0))
    k7.metric("Avg readiness", f"{overview.get('average_onboarding_readiness', 0)}/100")
    k8.metric("Checklist completion", f"{overview.get('checklist_completion', 0)}%")

    st.markdown("")

    # ---- charts ----
    tabs = st.tabs(["Business mix", "Documents", "Sessions & errors", "Agents"])

    with tabs[0]:
        c1, c2 = st.columns(2)
        pie = charts.category_pie(analytics.get("category_pie", []))
        with c1:
            st.markdown("**Business category distribution**")
            if pie:
                st.plotly_chart(pie, width="stretch", key="cat_pie")
            else:
                st.caption("No classified profiles yet.")
        bar = charts.entity_bar(analytics.get("entity_bar", []))
        with c2:
            st.markdown("**Entity types**")
            if bar:
                st.plotly_chart(bar, width="stretch", key="entity_bar")
            else:
                st.caption("No entity types captured yet.")

    with tabs[1]:
        c1, c2 = st.columns(2)
        with c1:
            st.markdown("**Uploaded document status**")
            fig = charts.status_donut(analytics.get("document_status", []))
            if fig:
                st.plotly_chart(fig, width="stretch", key="doc_donut")
            else:
                st.caption("No documents yet.")
        with c2:
            st.markdown("**Checklist upload states**")
            fig2 = charts.status_donut(analytics.get("checklist_status", []))
            if fig2:
                st.plotly_chart(fig2, width="stretch", key="chk_donut")
            else:
                st.caption("No checklist items yet.")

    with tabs[2]:
        c1, c2 = st.columns(2)
        with c1:
            st.markdown("**Session completion trend (14 days)**")
            fig = charts.trend_line(analytics.get("session_trend", []))
            if fig:
                st.plotly_chart(fig, width="stretch", key="trend")
            else:
                st.caption("No sessions in this window.")
        with c2:
            st.markdown("**Error categories**")
            fig2 = charts.horizontal_bar(analytics.get("error_categories", []),
                                         "category", "count", title="")
            if fig2:
                st.plotly_chart(fig2, width="stretch", key="err_bar")
            else:
                st.success("No errors recorded 🎉")
        st.markdown("")
        st.markdown("**Submission outcomes**")
        st.json(analytics.get("submission_outcomes", []))

    with tabs[3]:
        c1, c2 = st.columns(2)
        with c1:
            st.markdown("**Agent executions (audit trail)**")
            fig = charts.horizontal_bar(analytics.get("agent_executions", []),
                                        "agent", "count", title="")
            if fig:
                st.plotly_chart(fig, width="stretch", key="agent_bar")
        with c2:
            st.markdown("**Agent performance**")
            perf = overview.get("agent_performance", [])
            if perf:
                st.dataframe(perf, width="stretch", hide_index=True)
            else:
                st.caption("No agent activity yet.")

    # ---- session list ----
    st.markdown("")
    design.markdown_header("Recent sessions")
    try:
        sessions = api_client.get("/api/sessions", params={"limit": 20})
    except api_client.ApiError:
        sessions = []
    if sessions:
        st.dataframe(
            [
                {
                    "session": s["id"][:10] + "…",
                    "language": s["language"],
                    "stage": s["stage"],
                    "status": s["status"],
                    "last activity": (s.get("last_activity") or "")[:19].replace("T", " "),
                }
                for s in sessions
            ],
            width="stretch", hide_index=True,
        )
    else:
        st.caption("No sessions yet.")
