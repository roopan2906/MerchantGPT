"""Business Profile page — review, edit and confirm extracted information."""
from __future__ import annotations

import streamlit as st

import api_client
from components import design
from components import charts


def render() -> None:
    sid = st.session_state.get("sid")
    st.markdown(
        f'<div style="font-size:1.35rem;font-weight:700;color:{design.NAVY};">'
        f"🏪 Business Profile</div>",
        unsafe_allow_html=True,
    )
    if not sid:
        design.empty_state("No session yet", "Start onboarding from the Welcome page first.")
        return

    try:
        profile = api_client.get(f"/api/business/{sid}").get("profile", {})
    except api_client.ApiError as exc:
        st.error(exc.message)
        return

    if not profile:
        design.empty_state(
            "Nothing extracted yet",
            "Describe your business in the AI Chat and I'll build your profile automatically.",
        )
        if st.button("💬 Go to Chat"):
            st.session_state.page = "AI Chat"
            st.rerun()
        return

    # ---- summary cards ----
    cols = st.columns(4)
    with cols[0]:
        design.kpi(profile.get("category") or "—", "Category")
    with cols[1]:
        design.kpi((profile.get("entity_type") or "—").replace("_", " ").title(), "Entity type")
    with cols[2]:
        design.kpi(profile.get("city") or "—", "City")
    with cols[3]:
        rev = profile.get("monthly_revenue")
        design.kpi(f"₹{rev:,.0f}" if rev else "—", "Monthly revenue")

    design.markdown_header("Classification details")
    expl = profile.get("explanation") or "No classification explanation yet."
    design.card(
        "How we classified your business",
        f'<p style="margin:0;">{expl}</p>'
        f'<div class="mgpt-muted">Method: <b>{profile.get("classification_method", "—")}</b> · '
        f'Confidence: <b>{round((profile.get("confidence") or 0) * 100)}%</b> · '
        f'Matched keywords: <b>{", ".join(profile.get("matched_keywords") or []) or "—"}</b></div>',
        badge="Agent 1",
    )

    # ---- GST + MCC guidance ----
    g1, g2 = st.columns(2)
    with g1:
        try:
            guide = api_client.get(f"/api/business/{sid}/guidance")
            gst = guide.get("gst", {})
            design.card(
                "GST guidance (indicative)",
                f'<p style="margin:0 0 6px 0;"><b>Status:</b> {gst.get("status", "—")}</p>'
                f'<p style="margin:0 0 6px 0;font-size:0.88rem;">{gst.get("indication", "")}</p>'
                f'<div class="mgpt-badge badge-warn">Rule version: {gst.get("version", "—")}</div>'
                f'<p class="mgpt-muted" style="margin-top:8px;">⚠️ {gst.get("disclaimer", "")}</p>',
                badge="Versioned rules",
            )
        except api_client.ApiError as exc:
            st.warning(exc.message)
    with g2:
        mcc = profile.get("mcc_recommendation") or {}
        design.card(
            "MCC recommendation",
            f'<p style="margin:0 0 6px 0;"><b>{mcc.get("recommended") or "—"}</b> — '
            f'{mcc.get("description") or "No candidate yet"}</p>'
            f'<p class="mgpt-muted" style="margin:0;">{mcc.get("reason", "")}</p>'
            f'<div class="mgpt-badge badge-warn">Manual review required</div> '
            f'<div class="mgpt-badge badge-neutral">Confidence: {mcc.get("confidence", 0)}</div>'
            f'<p class="mgpt-muted" style="margin-top:8px;">ℹ️ {mcc.get("disclaimer", "")}</p>',
            badge="Agent 1",
        )

    # ---- edit form ----
    design.markdown_header("Edit & confirm")
    with st.form("profile_edit"):
        e1, e2 = st.columns(2)
        business_name = e1.text_input("Business name", value=profile.get("business_name") or "")
        legal_name = e1.text_input("Legal name", value=profile.get("legal_name") or "")
        category = e2.text_input("Category (taxonomy key)", value=profile.get("category") or "")
        entity_type = e2.selectbox(
            "Entity type",
            ["individual", "sole_proprietorship", "partnership", "llp", "private_limited",
             "public_limited", "trust", "cooperative"],
            index=["individual", "sole_proprietorship", "partnership", "llp", "private_limited",
                   "public_limited", "trust", "cooperative"].index(profile["entity_type"])
            if profile.get("entity_type") in
            ["individual", "sole_proprietorship", "partnership", "llp", "private_limited",
             "public_limited", "trust", "cooperative"] else 0,
        )
        e3, e4 = st.columns(2)
        city = e3.text_input("City", value=profile.get("city") or "")
        state = e4.text_input("State", value=profile.get("state") or "")
        e5, e6 = st.columns(2)
        monthly = e5.number_input(
            "Monthly revenue (₹)", min_value=0.0, step=10000.0,
            value=float(profile.get("monthly_revenue") or 0),
        )
        phone = e6.text_input("Contact phone", value=profile.get("contact_phone") or "")
        description = st.text_area("Description", value=profile.get("description") or "", height=80)
        confirmed = st.checkbox("I confirm this information is correct", value=bool(profile.get("confirmed")))
        if st.form_submit_button("💾 Save profile", type="primary"):
            body = {
                "business_name": business_name or None,
                "legal_name": legal_name or None,
                "category": category or None,
                "entity_type": entity_type,
                "city": city or None,
                "state": state or None,
                "monthly_revenue": monthly or None,
                "annual_revenue": (monthly * 12) if monthly else None,
                "description": description or None,
                "contact_phone": phone or None,
                "confirmed": confirmed,
            }
            try:
                api_client.patch(f"/api/business/{sid}", body)
                st.success("Profile saved — guidance recalculated.")
                st.rerun()
            except api_client.ApiError as exc:
                st.error(exc.message)
