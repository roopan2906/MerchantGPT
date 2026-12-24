"""MerchantGPT — AI Merchant Onboarding Agent (Streamlit frontend).

Run:  streamlit run frontend/app.py
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import streamlit as st

from components import design

st.set_page_config(
    page_title="MerchantGPT — AI Merchant Onboarding",
    page_icon="🏪",
    layout="wide",
    initial_sidebar_state="expanded",
)

design.inject_css()

import api_client  # noqa: E402

# --------------------------------------------------------------------------- #
# Session state bootstrap
# --------------------------------------------------------------------------- #
if "connection" not in st.session_state:
    st.session_state.connection = api_client.check_connection()
if "sid" not in st.session_state:
    st.session_state.sid = None
if "page" not in st.session_state:
    st.session_state.page = "Welcome"
if "voice_muted" not in st.session_state:
    st.session_state.voice_muted = True
if "profile_cache" not in st.session_state:
    st.session_state.profile_cache = {}


def ensure_session() -> str | None:
    """Create a backend session on first use; return session id or None."""
    if st.session_state.sid:
        return st.session_state.sid
    if not st.session_state.connection.get("connected"):
        return None
    try:
        created = api_client.post("/api/sessions", {"language": "en"})
        st.session_state.sid = created["id"]
        st.session_state.stage = created.get("stage", "welcome")
        return st.session_state.sid
    except api_client.ApiError:
        return None


def refresh_connection() -> dict:
    st.session_state.connection = api_client.check_connection()
    return st.session_state.connection


def get_status() -> dict | None:
    sid = st.session_state.sid
    if not sid:
        return None
    try:
        return api_client.get(f"/api/onboarding/{sid}/status")
    except api_client.ApiError:
        return None


# --------------------------------------------------------------------------- #
# Sidebar
# --------------------------------------------------------------------------- #
with st.sidebar:
    st.markdown('<div class="mgpt-brand">🏪 MERCHANTGPT</div>', unsafe_allow_html=True)
    st.markdown(
        '<div class="mgpt-tagline">Simplifying Merchant Onboarding, '
        'One Conversation at a Time.</div>',
        unsafe_allow_html=True,
    )

    conn = st.session_state.connection
    if conn.get("connected"):
        st.markdown('<span class="mgpt-badge badge-ok">● SYSTEM ONLINE</span>', unsafe_allow_html=True)
    else:
        st.markdown('<span class="mgpt-badge badge-error">● BACKEND OFFLINE</span>', unsafe_allow_html=True)
    st.markdown('<span class="mgpt-badge badge-test">TEST MODE</span>', unsafe_allow_html=True)

    st.markdown("---")

    nav_pages = list(design.PAGE_ICONS.keys())
    labels = [f"{design.PAGE_ICONS[p]}  {p}" for p in nav_pages]
    try:
        current_idx = labels.index(
            f"{design.PAGE_ICONS.get(st.session_state.page, '')}  {st.session_state.page}"
        )
    except ValueError:
        current_idx = 0
    choice = st.radio("Navigate", labels, index=current_idx, label_visibility="collapsed")
    page = choice.split("  ", 1)[1]
    st.session_state.page = page

    st.markdown("---")

    # Session / progress card
    status = get_status()
    if status:
        pct = int((status.get("stage_index", 0) / max(1, len(design.STAGES) - 1)) * 100)
        design.progress_bar(pct, f"Onboarding progress — {pct}%")
        try:
            prof = api_client.get(f"/api/business/{st.session_state.sid}").get("profile", {})
            bname = prof.get("business_name") or prof.get("category") or "Not set yet"
        except api_client.ApiError:
            bname = "—"
        st.markdown(
            f'<div class="mgpt-muted" style="color:#CBD5E1 !important;">'
            f"Business: <b style=\"color:#fff;\">{bname}</b><br/>"
            f"Stage: <b style=\"color:#fff;\">{design.STAGES[status.get('stage_index', 0)][1]}</b><br/>"
            f"Readiness: <b style=\"color:#fff;\">{status.get('readiness', {}).get('overall', 0)}/100</b>"
            f"</div>",
            unsafe_allow_html=True,
        )
    else:
        design.progress_bar(0, "Onboarding progress")

    # Language selector (manual override wins over auto-detect)
    st.markdown("**🌐 Language**")
    lang = st.selectbox(
        "Language",
        list(design.LANGUAGES.keys()),
        format_func=lambda k: design.LANGUAGES[k],
        index=list(design.LANGUAGES.keys()).index(
            st.session_state.get("language", "en")
        ) if st.session_state.get("language", "en") in design.LANGUAGES else 0,
        label_visibility="collapsed",
        key="language_select",
    )
    if lang != st.session_state.get("language"):
        st.session_state.language = lang
        if st.session_state.sid:
            try:
                api_client.patch(f"/api/sessions/{st.session_state.sid}",
                                 {"language": lang, "language_manual": True})
            except api_client.ApiError:
                pass

    # Notifications
    if st.session_state.sid:
        try:
            notifs = api_client.get(
                "/api/dashboard/notifications",
                params={"session_id": st.session_state.sid, "unread_only": True},
            )
            unread = notifs.get("unread", 0)
            if unread:
                with st.expander(f"🔔 Notifications ({unread})"):
                    for n in notifs.get("notifications", [])[:6]:
                        level_icon = {"success": "✅", "warning": "⚠️", "error": "❌"}.get(n["level"], "ℹ️")
                        st.markdown(f"**{level_icon} {n['title']}**")
                        if n.get("body"):
                            st.caption(n["body"])
                        if st.button("Mark read", key=f"nr_{n['id']}"):
                            api_client.post(f"/api/dashboard/notifications/{n['id']}/read")
                            st.rerun()
        except api_client.ApiError:
            pass

    st.markdown("---")
    if st.session_state.sid:
        c1, c2 = st.columns(2)
        if c1.button("🔄 Refresh", width="stretch"):
            refresh_connection()
            st.rerun()
        if c2.button("🗑️ New session", width="stretch",
                     help="Start a fresh onboarding session"):
            old = st.session_state.sid
            try:
                api_client.delete(f"/api/sessions/{old}")
            except api_client.ApiError:
                pass
            st.session_state.sid = None
            st.session_state.profile_cache = {}
            st.rerun()
        st.caption(f"Session: `{st.session_state.sid[:12]}…`")
    else:
        if st.button("🔄 Check connection", width="stretch"):
            refresh_connection()
            st.rerun()

    st.caption("🔒 Documents stored locally · Aadhaar always masked · No real submissions")

# --------------------------------------------------------------------------- #
# Connection guard
# --------------------------------------------------------------------------- #
if not st.session_state.connection.get("connected"):
    st.markdown(
        '<div class="mgpt-hero"><h1>⚠️ Backend offline</h1>'
        "<p>MerchantGPT needs its FastAPI backend running. Start it with:</p></div>",
        unsafe_allow_html=True,
    )
    st.code("cd backend && uvicorn app.main:app --host 0.0.0.0 --port 8000", language="bash")
    if st.button("🔁 Re-check connection"):
        refresh_connection()
        st.rerun()
    st.stop()

# --------------------------------------------------------------------------- #
# Page routing
# --------------------------------------------------------------------------- #
import views  # noqa: E402

PAGES = {
    "Welcome": views.welcome.render,
    "AI Chat": views.chat.render,
    "Voice Assistant": views.voice.render,
    "Business Profile": views.profile.render,
    "Document Upload": views.documents.render,
    "Document Intelligence": views.intelligence.render,
    "Review & Submit": views.review.render,
    "Merchant Dashboard": views.dashboard.render,
    "Audit History": views.audit.render,
    "What Broke": views.issues.render,
    "Mismatch Centre": views.mismatches.render,
    "Education Centre": views.education.render,
    "Settings": views.settings.render,
}

renderer = PAGES.get(st.session_state.page, views.welcome.render)
try:
    renderer()
except api_client.ApiError as exc:
    st.error(f"Backend error: {exc.message}")
    if exc.detail:
        with st.expander("Details"):
            st.json(exc.detail if isinstance(exc.detail, dict) else {"detail": str(exc.detail)})
except Exception as exc:  # noqa: BLE001 — surface client errors in the Issue Centre
    st.exception(exc)
    try:
        if st.session_state.sid:
            api_client.post("/api/issues", {
                "session_id": st.session_state.sid,
                "category": "network_error",
                "message": "Frontend rendering error.",
                "technical": str(exc)[:500],
                "agent": "frontend",
            })
    except Exception:  # noqa: BLE001
        pass
