"""Merchant Education Centre — simple multilingual explainers."""
from __future__ import annotations

import streamlit as st

import api_client
from components import design

LANG_LABELS = {
    "en": "English", "hi": "हिन्दी", "hinglish": "Hinglish",
    "ta": "தமிழ்", "te": "తెలుగు", "kn": "ಕನ್ನಡ",
}


def render() -> None:
    st.markdown(
        f'<div style="font-size:1.35rem;font-weight:700;color:{design.NAVY};">'
        f"📚 Merchant Education Centre</div>",
        unsafe_allow_html=True,
    )
    design.muted(
        "Plain-language explanations of onboarding terms — in your language. "
        "This is general information, not legal or tax advice."
    )

    language = st.radio(
        "Language", list(LANG_LABELS.keys()), format_func=lambda k: LANG_LABELS[k],
        horizontal=True, key="edu_lang",
    )

    try:
        data = api_client.get("/api/rules/reference/education", params={"language": language})
        topics = data.get("topics", [])
    except api_client.ApiError as exc:
        st.error(exc.message)
        return

    if not topics:
        st.info("No education content available.")
        return

    # index cards
    cols = st.columns(3)
    for idx, topic in enumerate(topics):
        with cols[idx % 3]:
            st.markdown(
                f'<div class="mgpt-card" style="padding:14px 16px;">'
                f'<b style="color:{design.NAVY};">{topic.get("title") or topic["topic_key"]}</b></div>',
                unsafe_allow_html=True,
            )

    st.markdown("")
    titles = [f"{t.get('title') or t['topic_key']}" for t in topics]
    selected = st.selectbox("Choose a topic", titles, key="edu_topic")
    topic = next(t for t in topics if (t.get("title") or t["topic_key"]) == selected)

    st.markdown(
        f'<div class="mgpt-card">'
        f'<h3 style="margin-top:0;color:{design.NAVY};">📚 {topic.get("title")}</h3>'
        f'<p style="font-size:1rem;line-height:1.75;margin-bottom:8px;">{topic.get("body")}</p>'
        f"</div>",
        unsafe_allow_html=True,
    )
    for link in topic.get("links") or []:
        st.markdown(f"🔗 [{link.get('label')}]({link.get('url')})")

    with st.expander("ℹ️ About this content"):
        st.caption(
            "Explanations are intentionally simple and avoid definitive legal or tax advice. "
            "Regulatory thresholds and requirements change — always confirm with an authorized "
            "professional or official sources (linked above where relevant)."
        )
