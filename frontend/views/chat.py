"""AI Chat page — multilingual conversation with voice + profile extraction."""
from __future__ import annotations

import json

import streamlit as st

import api_client
from components import design


def _load_history(sid: str) -> list[dict]:
    try:
        return api_client.get(f"/api/chat/{sid}").get("messages", [])
    except api_client.ApiError:
        return []


def _send_message(sid: str, text: str, language: str | None = None) -> dict:
    body = {"session_id": sid, "message": text}
    if language:
        body["language"] = language
    return api_client.post("/api/chat", body)


def _render_messages(messages: list[dict]) -> None:
    for m in messages:
        if m["role"] == "merchant":
            st.markdown(f'<div class="mgpt-msg-user">{m["content"]}</div>', unsafe_allow_html=True)
        else:
            content = m["content"].replace("\n", "<br/>")
            st.markdown(
                f'<div class="mgpt-msg-bot">{content}'
                f'<div class="mgpt-msg-meta">MerchantGPT · {m.get("language", "en")}</div></div>',
                unsafe_allow_html=True,
            )


def render() -> None:
    sid = st.session_state.get("sid")
    if not sid:
        design.empty_state("No session yet", "Start onboarding from the Welcome page first.")
        if st.button("🏠 Go to Welcome"):
            st.session_state.page = "Welcome"
            st.rerun()
        return

    # Header row
    h1, h2, h3 = st.columns([6, 2, 2])
    with h1:
        st.markdown(
            f'<div style="font-size:1.35rem;font-weight:700;color:{design.NAVY};">💬 AI Chat</div>',
            unsafe_allow_html=True,
        )
    with h2:
        if st.button("🗑️ Clear view", help="Reload conversation from server"):
            st.rerun()
    with h3:
        if st.button("📋 Suggested next question"):
            st.session_state.show_suggestions = not st.session_state.get("show_suggestions", False)

    status = None
    try:
        status = api_client.get(f"/api/onboarding/{sid}/status")
        design.stage_tracker(status.get("stage_index", 0))
    except api_client.ApiError:
        pass

    # Profile extraction summary strip
    try:
        profile = api_client.get(f"/api/business/{sid}").get("profile", {})
    except api_client.ApiError:
        profile = {}
    if profile.get("category") or profile.get("business_name"):
        chips = []
        if profile.get("business_name"):
            chips.append(f'<span class="mgpt-badge badge-navy">🏪 {profile["business_name"]}</span>')
        if profile.get("category"):
            chips.append(f'<span class="mgpt-badge badge-info">🗂️ {profile["category"]}</span>')
        if profile.get("entity_type"):
            chips.append(f'<span class="mgpt-badge badge-neutral">📄 {profile["entity_type"]}</span>')
        if profile.get("city"):
            chips.append(f'<span class="mgpt-badge badge-neutral">📍 {profile["city"]}</span>')
        if profile.get("monthly_revenue"):
            chips.append(f'<span class="mgpt-badge badge-ok">💰 ₹{profile["monthly_revenue"]:,.0f}/mo</span>')
        st.markdown("".join(chips), unsafe_allow_html=True)

    messages = _load_history(sid)
    if st.session_state.get("show_suggestions"):
        suggestions = [
            "What documents do I need?",
            "What is PAN?",
            "What is GST?",
            "Why do document names need to match?",
        ]
        st.caption("💡 Suggested questions:")
        scols = st.columns(len(suggestions))
        for col, s in zip(scols, suggestions):
            if col.button(s, key=f"sugg_{s}", width="stretch"):
                st.session_state["pending_message"] = s
                st.session_state.show_suggestions = False
                st.rerun()

    # Conversation area
    chat_box = st.container(height=440)
    with chat_box:
        if not messages:
            design.empty_state(
                "Tell me about your business",
                "Example: “I run a tiffin shop in Chennai and sell breakfast and lunch. "
                "My monthly sales are approximately ₹2 lakh.”",
            )
        else:
            _render_messages(messages)

    # Input row
    with st.form("chat_form", clear_on_submit=True):
        cols = st.columns([8, 2])
        user_text = cols[0].text_input(
            "Message",
            placeholder="Describe your business, or ask about documents…",
            label_visibility="collapsed",
            key="chat_input",
        )
        sent = cols[1].form_submit_button("Send ➤", type="primary", width="stretch")

    # Pending message from suggestion chips
    if not sent and st.session_state.get("pending_message"):
        user_text = st.session_state.pop("pending_message")
        sent = True

    if sent and user_text and user_text.strip():
        with st.spinner("Thinking…"):
            try:
                result = _send_message(sid, user_text.strip())
                st.session_state.language = result.get("language", "en")
                # TTS for the reply when unmuted
                if not st.session_state.get("voice_muted", True):
                    try:
                        audio = api_client.post("/api/voice/synthesize", {
                            "text": result["reply"], "language": result["language"],
                        })
                        if audio:
                            st.session_state["last_audio"] = audio
                    except api_client.ApiError:
                        pass
            except api_client.ApiError as exc:
                st.error(f"Chat failed: {exc.message}")
        st.rerun()

    # Reply audio replay
    if st.session_state.get("last_audio"):
        a1, a2 = st.columns([8, 2])
        a1.audio(st.session_state["last_audio"], format="audio/mp3")
        if a2.button("🔇 Clear audio"):
            del st.session_state["last_audio"]
            st.rerun()

    # Voice quick-record inside chat
    with st.expander("🎙️ Voice input (or use the Voice Assistant page)"):
        try:
            from streamlit_mic_recorder import mic_recorder

            audio = mic_recorder(start_prompt="🎙️ Record", stop_prompt="⏹️ Stop",
                                 format="webm", key="chat_mic")
            if audio and audio.get("bytes"):
                with st.spinner("Transcribing…"):
                    try:
                        resp = api_client.post(
                            "/api/voice/transcribe",
                            data={"language": st.session_state.get("language", "en")},
                            files={"file": ("recording.webm", audio["bytes"], "audio/webm")},
                        )
                        if resp.get("text"):
                            st.session_state["pending_message"] = resp["text"]
                            st.rerun()
                        else:
                            st.warning("I couldn't catch that — please repeat or type instead.")
                    except api_client.ApiError as exc:
                        st.warning(f"Transcription unavailable: {exc.message}")
        except ImportError:
            st.caption("Microphone recorder not installed — use the text box or upload audio "
                       "in the Voice Assistant page.")
