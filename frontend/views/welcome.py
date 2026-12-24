"""Welcome / Onboarding landing page."""
from __future__ import annotations

import streamlit as st

from components import design
import api_client


def render() -> None:
    st.markdown(
        '<div class="mgpt-hero">'
        "<h1>Welcome to MerchantGPT 🏪</h1>"
        "<p>Your multilingual AI assistant for payment-gateway onboarding — "
        "built for small Indian businesses.</p>"
        "</div>",
        unsafe_allow_html=True,
    )

    c1, c2, c3 = st.columns(3)
    with c1:
        design.kpi("6", "Languages supported")
    with c2:
        design.kpi("97", "Business categories")
    with c3:
        design.kpi("4", "AI agents")

    st.markdown("")
    design.markdown_header("How it works")
    steps = [
        ("1️⃣", "Describe your business", "Talk in your own language — Tamil, Hindi, English, Hinglish, Telugu or Kannada."),
        ("2️⃣", "Get your requirements", "A versioned rules engine builds your personal document checklist."),
        ("3️⃣", "Upload documents", "OCR extracts your details, checks quality and compares names across documents."),
        ("4️⃣", "Review & confirm", "You review everything before anything is prepared for submission."),
        ("5️⃣", "Test Mode submission", "Practise the full flow safely — no real merchant account is ever created."),
    ]
    cols = st.columns(len(steps))
    for col, (num, title, desc) in zip(cols, steps):
        with col:
            st.markdown(
                f'<div class="mgpt-card" style="height:100%;">'
                f'<div style="font-size:1.4rem;">{num}</div>'
                f'<h4 style="margin:6px 0 4px 0;color:{design.NAVY};">{title}</h4>'
                f'<p class="mgpt-muted" style="margin:0;">{desc}</p></div>',
                unsafe_allow_html=True,
            )

    st.markdown("")
    design.markdown_header("Start now")

    if not st.session_state.get("sid"):
        if st.button("🚀 Start onboarding", type="primary", width="content"):
            sid = None
            try:
                created = api_client.post("/api/sessions", {"language": st.session_state.get("language", "en")})
                sid = created["id"]
            except api_client.ApiError as exc:
                st.error(f"Could not create session: {exc.message}")
            if sid:
                st.session_state.sid = sid
                st.session_state.page = "AI Chat"
                st.rerun()
        st.info("A local session will be created for you — no account or login required.")
    else:
        status = None
        try:
            status = api_client.get(f"/api/onboarding/{st.session_state.sid}/status")
        except api_client.ApiError:
            pass
        if status:
            design.stage_tracker(status.get("stage_index", 0))
            design.progress_bar(
                (status.get("stage_index", 0) / max(1, len(design.STAGES) - 1)) * 100,
                f"Current stage: {design.STAGES[status.get('stage_index', 0)][1]}",
            )
        col1, col2, col3 = st.columns(3)
        if col1.button("💬 Continue in Chat", type="primary", width="stretch"):
            st.session_state.page = "AI Chat"
            st.rerun()
        if col2.button("📤 Upload documents", width="stretch"):
            st.session_state.page = "Document Upload"
            st.rerun()
        if col3.button("📊 Dashboard", width="stretch"):
            st.session_state.page = "Merchant Dashboard"
            st.rerun()

    st.markdown("")
    design.markdown_header("Good to know")
    st.markdown(
        """
        <div class="mgpt-card">
        <ul style="margin:0;padding-left:18px;line-height:1.9;">
            <li><b>Test Mode:</b> every submission is simulated locally. No real Razorpay merchant
            account is created and no real onboarding is submitted.</li>
            <li><b>Your documents stay local:</b> files are stored on this server only, with
            randomised names and restricted access.</li>
            <li><b>Aadhaar is always masked</b> to the last four digits — in the app, logs and reports.</li>
            <li><b>Guidance, not advice:</b> GST and MCC outputs are indicative and versioned;
            confirm regulatory questions with an authorized professional.</li>
        </ul>
        </div>
        """,
        unsafe_allow_html=True,
    )
