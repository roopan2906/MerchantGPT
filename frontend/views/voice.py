"""Voice Assistant page — record → transcribe → converse → speak back."""
from __future__ import annotations

import streamlit as st

import api_client
from components import design


def render() -> None:
    sid = st.session_state.get("sid")
    st.markdown(
        f'<div style="font-size:1.35rem;font-weight:700;color:{design.NAVY};">'
        f"🎙️ Voice Assistant</div>",
        unsafe_allow_html=True,
    )
    design.muted(
        "Recordings are processed transiently for transcription and are never stored. "
        "You can always continue with text."
    )

    if not sid:
        design.empty_state("No session yet", "Start onboarding from the Welcome page first.")
        return

    try:
        vstatus = api_client.get("/api/voice/status")
    except api_client.ApiError:
        vstatus = {"voice_enabled": False}

    b1, b2, b3 = st.columns(3)
    b1.metric("Voice enabled", "Yes" if vstatus.get("voice_enabled") else "No")
    b2.metric("Speech-to-text", "Ready" if vstatus.get("stt_configured") else "Not configured")
    b3.metric("Text fallback", "Always available")

    if not vstatus.get("voice_enabled"):
        st.warning("Voice is disabled in settings (ENABLE_VOICE=false). Text input still works.")
        return

    st.markdown("")
    design.markdown_header("1 · Speak your message")

    tab_rec, tab_up = st.tabs(["🎤 Record now", "📁 Upload audio file"])

    transcript = None
    with tab_rec:
        try:
            from streamlit_mic_recorder import mic_recorder

            audio = mic_recorder(
                start_prompt="🔴 Start recording",
                stop_prompt="⏹️ Stop & transcribe",
                format="webm",
                key="voice_mic",
            )
            if audio and audio.get("bytes"):
                st.audio(audio["bytes"], format="audio/webm")
                with st.spinner("Transcribing your voice…"):
                    try:
                        resp = api_client.post(
                            "/api/voice/transcribe",
                            data={"language": st.session_state.get("language", "en")},
                            files={"file": ("recording.webm", audio["bytes"], "audio/webm")},
                        )
                        transcript = resp.get("text")
                        st.session_state["voice_transcript"] = transcript or ""
                        st.session_state["voice_engine"] = resp.get("engine")
                    except api_client.ApiError as exc:
                        st.error(f"Transcription failed: {exc.message}")
                        if exc.detail and isinstance(exc.detail, dict):
                            st.caption(exc.detail.get("suggested_fix", ""))
        except ImportError:
            st.info("Mic recorder component not available — upload an audio file instead.")

    with tab_up:
        uploaded = st.file_uploader("Audio file (webm / mp3 / wav / m4a)",
                                    type=["webm", "mp3", "wav", "m4a"], key="voice_upload")
        if uploaded is not None and st.button("Transcribe file", type="primary"):
            with st.spinner("Transcribing…"):
                try:
                    resp = api_client.post(
                        "/api/voice/transcribe",
                        data={"language": st.session_state.get("language", "en")},
                        files={"file": (uploaded.name, uploaded.getvalue(),
                                        uploaded.type or "application/octet-stream")},
                    )
                    st.session_state["voice_transcript"] = resp.get("text") or ""
                    st.session_state["voice_engine"] = resp.get("engine")
                except api_client.ApiError as exc:
                    st.error(f"Transcription failed: {exc.message}")

    # Transcription preview + retry
    st.markdown("")
    design.markdown_header("2 · Transcription preview")
    preview = st.text_area(
        "What I heard (edit if needed)",
        value=st.session_state.get("voice_transcript", ""),
        height=80,
        key="voice_preview",
    )
    pc1, pc2, pc3 = st.columns(3)
    if pc1.button("🔁 Retry recording", width="stretch"):
        st.session_state["voice_transcript"] = ""
        st.rerun()
    if pc2.button("✅ Use this text", type="primary", width="stretch"):
        st.session_state["voice_transcript"] = preview
        st.session_state["voice_send"] = True
        st.rerun()

    # Send to chat agent
    if st.session_state.pop("voice_send", False) and preview.strip():
        with st.spinner("MerchantGPT is thinking…"):
            try:
                result = api_client.post("/api/chat", {"session_id": sid, "message": preview.strip()})
                st.session_state["voice_reply"] = result
                if not st.session_state.get("voice_muted", True):
                    try:
                        audio = api_client.post("/api/voice/synthesize", {
                            "text": result["reply"], "language": result["language"],
                        })
                        st.session_state["voice_audio"] = audio
                    except api_client.ApiError:
                        pass
            except api_client.ApiError as exc:
                st.error(exc.message)

    # Reply + playback
    reply = st.session_state.get("voice_reply")
    if reply:
        st.markdown("")
        design.markdown_header("3 · MerchantGPT replies")
        st.markdown(
            f'<div class="mgpt-card"><p style="font-size:1.02rem;margin:0;">{reply["reply"]}</p>'
            f'<div class="mgpt-muted">Language: {reply.get("language_name", "")} · '
            f'Stage: {reply.get("stage", "")}</div></div>',
            unsafe_allow_html=True,
        )
        r1, r2 = st.columns([6, 2])
        muted_now = st.session_state.get("voice_muted", True)
        if r1.button("🔇 Unmute TTS" if muted_now else "🔊 Mute TTS", width="stretch"):
            st.session_state.voice_muted = not muted_now
            if not muted_now:
                try:
                    st.session_state["voice_audio"] = api_client.post("/api/voice/synthesize", {
                        "text": reply["reply"], "language": reply["language"],
                    })
                except api_client.ApiError as exc:
                    st.warning(f"TTS unavailable: {exc.message} — text shown above.")
            st.rerun()

        if st.session_state.get("voice_audio"):
            st.audio(st.session_state["voice_audio"], format="audio/mp3")
        st.caption("Text is always shown alongside every spoken response.")

    st.markdown("")
    design.muted(
        "🔒 Privacy: audio is sent only for transcription, is never written to disk by this app, "
        "and voice records are not retained."
    )
