"""MerchantGPT design system — premium fintech styling for Streamlit.

White/soft-grey surfaces, deep navy primary, teal success accents, subtle
orange warnings, rounded cards, consistent spacing.
"""
from __future__ import annotations

import streamlit as st

NAVY = "#0B2545"
NAVY_LIGHT = "#13315C"
TEAL = "#0FA3B1"
TEAL_DARK = "#0B7C87"
GREEN = "#10B981"
ORANGE = "#F59E0B"
RED = "#EF4444"
SURFACE = "#F5F7FA"
BORDER = "#E2E8F0"
TEXT_MUTED = "#64748B"

LANGUAGES = {
    "en": "English",
    "hi": "हिन्दी (Hindi)",
    "hinglish": "Hinglish",
    "ta": "தமிழ் (Tamil)",
    "te": "తెలుగు (Telugu)",
    "kn": "ಕನ್ನಡ (Kannada)",
}

STAGES = [
    ("welcome", "Welcome"),
    ("extracting", "Business Profile"),
    ("profile_ready", "Documents"),
    ("documents", "Upload & Validate"),
    ("review", "Review & Submit"),
    ("completed", "Completed"),
]

PAGE_ICONS = {
    "Welcome": "🏠",
    "AI Chat": "💬",
    "Voice Assistant": "🎙️",
    "Business Profile": "🏪",
    "Document Upload": "📤",
    "Document Intelligence": "🔍",
    "Review & Submit": "✅",
    "Merchant Dashboard": "📊",
    "Audit History": "🧾",
    "What Broke": "🛠️",
    "Education Centre": "📚",
    "Mismatch Centre": "🧩",
    "Settings": "⚙️",
}


def inject_css() -> None:
    st.markdown(
        f"""
        <style>
        @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap');

        html, body, [class*="css"] {{ font-family: 'Inter', system-ui, sans-serif; }}
        .stApp {{
            background: linear-gradient(180deg, {SURFACE} 0%, #EEF2F7 100%);
        }}
        header[data-testid="stHeader"] {{ background: transparent; }}

        /* ---------- Sidebar ---------- */
        [data-testid="stSidebar"] {{
            background: linear-gradient(180deg, {NAVY} 0%, {NAVY_LIGHT} 100%);
            border-right: 1px solid rgba(255,255,255,0.06);
        }}
        [data-testid="stSidebar"] * {{ color: #E2E8F0 !important; }}
        [data-testid="stSidebar"] .mgpt-brand {{
            font-size: 1.45rem; font-weight: 700; color: #FFFFFF !important;
            letter-spacing: -0.02em; margin-bottom: 0; line-height: 1.2;
        }}
        [data-testid="stSidebar"] .mgpt-tagline {{
            font-size: 0.74rem; color: #93C5FD !important; margin-top: 2px; margin-bottom: 14px;
            font-style: italic;
        }}
        [data-testid="stSidebar"] div[data-baseweb="radio"] > div {{
            background: rgba(255,255,255,0.05); border-radius: 10px; padding: 2px;
        }}
        [data-testid="stSidebar"] label {{
            font-size: 0.86rem !important; font-weight: 500;
            border-radius: 8px; padding: 4px 8px;
        }}

        /* ---------- Cards ---------- */
        .mgpt-card {{
            background: #FFFFFF; border: 1px solid {BORDER}; border-radius: 16px;
            padding: 20px 22px; margin-bottom: 14px;
            box-shadow: 0 1px 3px rgba(11,37,69,0.06), 0 8px 24px rgba(11,37,69,0.05);
        }}
        .mgpt-card h3, .mgpt-card h2 {{ color: {NAVY}; margin-top: 0; }}
        .mgpt-hero {{
            background: linear-gradient(135deg, {NAVY} 0%, {NAVY_LIGHT} 55%, #1B4B7A 100%);
            color: white; border-radius: 20px; padding: 34px 30px; margin-bottom: 18px;
            box-shadow: 0 12px 32px rgba(11,37,69,0.25);
        }}
        .mgpt-hero h1 {{ color: white; margin-bottom: 6px; letter-spacing: -0.03em; }}
        .mgpt-hero p {{ color: #BFDBFE; margin-top: 0; }}

        /* ---------- Badges ---------- */
        .mgpt-badge {{
            display: inline-block; padding: 3px 11px; border-radius: 999px;
            font-size: 0.72rem; font-weight: 600; letter-spacing: 0.03em;
            margin-right: 6px; vertical-align: middle;
        }}
        .badge-test {{ background: #FEF3C7; color: #92400E; border: 1px solid #FDE68A; }}
        .badge-ok {{ background: #D1FAE5; color: #065F46; border: 1px solid #A7F3D0; }}
        .badge-warn {{ background: #FFEDD5; color: #9A3412; border: 1px solid #FED7AA; }}
        .badge-error {{ background: #FEE2E2; color: #991B1B; border: 1px solid #FECACA; }}
        .badge-info {{ background: #DBEAFE; color: #1E40AF; border: 1px solid #BFDBFE; }}
        .badge-neutral {{ background: #F1F5F9; color: #334155; border: 1px solid {BORDER}; }}
        .badge-navy {{ background: {NAVY}; color: white; }}

        /* ---------- KPI ---------- */
        .mgpt-kpi {{
            background: white; border: 1px solid {BORDER}; border-radius: 14px;
            padding: 16px 18px; text-align: center;
            box-shadow: 0 1px 3px rgba(11,37,69,0.05);
        }}
        .mgpt-kpi .value {{ font-size: 1.9rem; font-weight: 700; color: {NAVY}; line-height: 1.1; }}
        .mgpt-kpi .label {{ font-size: 0.75rem; color: {TEXT_MUTED}; text-transform: uppercase;
            letter-spacing: 0.06em; margin-top: 4px; }}

        /* ---------- Progress ---------- */
        .mgpt-progress-track {{
            background: #E2E8F0; border-radius: 999px; height: 10px; overflow: hidden;
        }}
        .mgpt-progress-fill {{
            background: linear-gradient(90deg, {TEAL}, {GREEN}); height: 100%; border-radius: 999px;
            transition: width 0.6s ease;
        }}

        /* ---------- Chat ---------- */
        .mgpt-msg-user {{
            background: {NAVY}; color: white; padding: 10px 16px; border-radius: 16px 16px 4px 16px;
            margin: 6px 0 6px auto; max-width: 78%; display: table; font-size: 0.92rem;
            box-shadow: 0 2px 6px rgba(11,37,69,0.18);
        }}
        .mgpt-msg-bot {{
            background: white; color: #0F172A; padding: 10px 16px; border-radius: 16px 16px 16px 4px;
            margin: 6px auto 6px 0; max-width: 82%; display: table; font-size: 0.92rem;
            border: 1px solid {BORDER}; box-shadow: 0 1px 3px rgba(11,37,69,0.06);
        }}
        .mgpt-msg-meta {{ font-size: 0.7rem; color: {TEXT_MUTED}; margin-top: 3px; }}

        /* ---------- Tables ---------- */
        .stDataFrame {{ border-radius: 12px; overflow: hidden; }}

        /* misc */
        hr {{ border: none; border-top: 1px solid {BORDER}; }}
        .mgpt-section-title {{ color: {NAVY}; font-weight: 700; font-size: 1.05rem;
            margin: 18px 0 8px 0; }}
        .mgpt-muted {{ color: {TEXT_MUTED}; font-size: 0.82rem; }}
        div[data-baseweb="button"] > button {{
            border-radius: 10px; font-weight: 600; transition: all 0.15s ease;
        }}
        div[data-baseweb="button"] > button:hover {{
            box-shadow: 0 4px 14px rgba(15,163,177,0.30); transform: translateY(-1px);
        }}
        .stTabs [data-baseweb="tab-list"] {{ gap: 6px; }}
        .stTabs [data-baseweb="tab"] {{
            background: white; border: 1px solid {BORDER}; border-radius: 10px 10px 0 0;
            font-weight: 600; color: {NAVY};
        }}
        </style>
        """,
        unsafe_allow_html=True,
    )


def card(title: str | None = None, body: str = "", badge: str | None = None) -> None:
    badge_html = f'<span class="mgpt-badge badge-info">{badge}</span>' if badge else ""
    title_html = f"<h3>{title}</h3>" if title else ""
    st.markdown(f'<div class="mgpt-card">{title_html}{badge_html}{body}</div>', unsafe_allow_html=True)


def kpi(value: str, label: str) -> None:
    st.markdown(
        f'<div class="mgpt-kpi"><div class="value">{value}</div><div class="label">{label}</div></div>',
        unsafe_allow_html=True,
    )


def progress_bar(pct: float, label: str = "") -> None:
    pct = max(0.0, min(100.0, pct))
    label_html = f'<div class="mgpt-muted" style="margin-bottom:4px;">{label}</div>' if label else ""
    st.markdown(
        f'{label_html}<div class="mgpt-progress-track"><div class="mgpt-progress-fill" style="width:{pct:.0f}%"></div></div>',
        unsafe_allow_html=True,
    )


def status_badge(status: str) -> str:
    mapping = {
        "validated": ("badge-ok", "Validated"),
        "ready": ("badge-ok", "Ready"),
        "confirmed": ("badge-ok", "Confirmed"),
        "succeeded": ("badge-ok", "Succeeded"),
        "match": ("badge-ok", "Match"),
        "resolved": ("badge-ok", "Resolved"),
        "uploaded": ("badge-info", "Uploaded"),
        "processing": ("badge-info", "Processing"),
        "needs_review": ("badge-warn", "Needs Review"),
        "possible_match": ("badge-warn", "Possible Match"),
        "manual_review": ("badge-warn", "Manual Review"),
        "in_review": ("badge-warn", "In Review"),
        "mismatch": ("badge-error", "Mismatch"),
        "rejected": ("badge-error", "Rejected"),
        "failed": ("badge-error", "Failed"),
        "error": ("badge-error", "Error"),
        "open": ("badge-error", "Open"),
        "not_uploaded": ("badge-neutral", "Not Uploaded"),
        "required": ("badge-info", "Required"),
        "conditional": ("badge-warn", "Conditional"),
        "optional": ("badge-neutral", "Optional"),
        "not_needed": ("badge-neutral", "Not Needed"),
        "pending_confirmation": ("badge-warn", "Pending"),
        "dismissed": ("badge-neutral", "Dismissed"),
    }
    cls, label = mapping.get(status, ("badge-neutral", status.replace("_", " ").title()))
    return f'<span class="mgpt-badge {cls}">{label}</span>'


def stage_tracker(stage_index: int) -> None:
    html = ['<div style="display:flex;gap:6px;margin:10px 0 4px 0;">']
    for i, (_, label) in enumerate(STAGES):
        done = i <= stage_index
        color = TEAL if done else "#CBD5E1"
        html.append(
            f'<div style="flex:1;text-align:center;">'
            f'<div style="height:6px;border-radius:99px;background:{color};"></div>'
            f'<div style="font-size:0.62rem;color:#475569;margin-top:4px;{"font-weight:700" if done else ""}">{label}</div>'
            f"</div>"
        )
    html.append("</div>")
    st.markdown("".join(html), unsafe_allow_html=True)


def markdown_header(text: str) -> None:
    st.markdown(f'<div class="mgpt-section-title">{text}</div>', unsafe_allow_html=True)


def muted(text: str) -> None:
    st.markdown(f'<div class="mgpt-muted">{text}</div>', unsafe_allow_html=True)


def empty_state(title: str, message: str) -> None:
    st.markdown(
        f'<div class="mgpt-card" style="text-align:center;padding:44px 24px;">'
        f'<div style="font-size:2rem;">🛍️</div>'
        f'<h3 style="margin-bottom:4px;">{title}</h3>'
        f'<p style="color:{TEXT_MUTED};margin-top:0;">{message}</p></div>',
        unsafe_allow_html=True,
    )
