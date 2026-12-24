"""Conversational Agent — smart onboarding conversation.

Handles: language detection, context-aware extraction into the business
profile, missing-information detection, follow-up question generation,
conversation state / session persistence, and proactive checklist generation.

An optional LLM may polish replies when external AI is enabled; the
deterministic flow (extraction + rules) always runs first and the LLM can
never override it. Without an LLM, localised templates drive the conversation.
"""
from __future__ import annotations

import structlog
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agents import business_identification as biz
from app.agents.document_advisor import generate_checklist
from app.data.messages import MESSAGES
from app.models import (
    ConversationMessage,
    MerchantConversation,
    OnboardingSession,
)
from app.services.audit_service import record_event
from app.services.language_service import detect_language, localise

logger = structlog.get_logger(__name__)

# Order in which missing profile facts are requested
_MISSING_ORDER = [
    ("category", "ask_category"),
    ("entity_type", "ask_entity_type"),
    ("city", "ask_city"),
    ("monthly_revenue", "ask_revenue"),
    ("business_name", "ask_business_name"),
]

_DOC_INTENT_CUES = [
    "document", "documents", "doc", "checklist", "papers", "proof",
    "ஆவண", "ஆவணங்கள்", "ஆவணப்", "தேவை", "सम्बन्धी", "दस्तावेज़", "दस्तावेज",
    "పత్రాలు", "దస్తావేజు", "ದಾಖಲೆ", "ಪತ್ರಗಳು",
]

_EDU_INTENT_CUES = {
    "what is pan": "what_is_pan",
    "pan enna": "what_is_pan",
    "pan kya": "what_is_pan",
    "what is gst": "what_is_gst",
    "gst enna": "what_is_gst",
    "gst kya": "what_is_gst",
    "what is ifsc": "what_is_ifsc",
    "ifsc enna": "what_is_ifsc",
    "ifsc kya": "what_is_ifsc",
    "what is kyc": "what_is_kyc",
    "kyc enna": "what_is_kyc",
    "kyc kya": "what_is_kyc",
    "cancelled cheque": "cancelled_cheque",
    "why name": "why_name_match",
    "name match": "why_name_match",
    "mcc": "what_is_mcc",
    "merchant category": "what_is_mcc",
    "onboarding": "onboarding_process",
    "payment gateway": "onboarding_process",
    "test mode": "test_mode",
}

_THANKS_CUES = ["thanks", "thank you", "thanks a lot", "nandri", "நன்றி", "धन्यवाद", "shukriya", "abhar"]
_BYE_CUES = ["bye", "goodbye", "see you", "விடைபெற", "अलविदा"]


def get_or_create_conversation(db: Session, session: OnboardingSession) -> MerchantConversation:
    conv = db.scalars(
        select(MerchantConversation).where(MerchantConversation.session_id == session.id)
        .order_by(MerchantConversation.created_at.desc())
    ).first()
    if conv is None:
        conv = MerchantConversation(session_id=session.id, language=session.language, title="Onboarding chat")
        db.add(conv)
        db.commit()
        db.refresh(conv)
    return conv


def _get_profile(db: Session, session_id: str) -> dict | None:
    from app.models import BusinessProfile

    profile = db.scalars(select(BusinessProfile).where(BusinessProfile.session_id == session_id)).first()
    return profile


def _missing_fields(profile: dict | None) -> list[tuple[str, str]]:
    profile = profile or {}
    missing = []
    for field_key, template_key in _MISSING_ORDER:
        value = profile.get(field_key)
        if value in (None, "", 0):
            missing.append((field_key, template_key))
    return missing


def handle_message(
    db: Session,
    session: OnboardingSession,
    text: str,
    manual_language: str | None = None,
) -> dict:
    """Process one merchant message → assistant reply (deterministic core)."""
    # 1. Language detection — an explicit manual choice (per-message or the
    #    session-level language the merchant picked in the UI) always wins;
    #    otherwise auto-detect and keep the session language in sync.
    manual = manual_language or (session.language if session.conversation_state.get("language_manual") else None)
    lang_result = detect_language(text, manual=manual)
    language = lang_result.language
    if not manual:
        session.language = language

    conv = get_or_create_conversation(db, session)

    db.add(ConversationMessage(conversation_id=conv.id, role="merchant", content=text[:4000], language=language, agent="merchant"))
    db.commit()

    # 2. Extract into profile (deterministic; runs every time)
    from app.models import BusinessProfile

    profile_row = _get_profile(db, session.id)
    profile = biz.build_profile(db, text=text, language=language, existing=(profile_row.__dict__ if profile_row else None))

    if profile_row is None:
        profile_row = BusinessProfile(session_id=session.id)
        db.add(profile_row)
    _apply_profile(profile_row, profile)

    # 3. Intents
    lowered = text.lower().strip()
    reply_key = None
    reply_text = None
    meta: dict = {"language": language, "detection": lang_result.as_dict(), "agent": "conversational"}

    if any(c in lowered for c in _BYE_CUES):
        reply_text = localise(MESSAGES["goodbye"], language)
        session.stage = "paused"
    elif any(c in lowered for c in _THANKS_CUES) and len(lowered) < 60:
        reply_text = localise(MESSAGES["acknowledge"], language) + " " + localise(MESSAGES["stage_documents_hint"], language)
    else:
        edu_topic = _detect_education_intent(lowered)
        if edu_topic:
            topic = _education_content(db, edu_topic, language)
            if topic:
                reply_text = topic
                meta["intent"] = "education"
                meta["topic"] = edu_topic
        if reply_text is None and _detect_document_intent(lowered):
            reply_text = _documents_reply(db, session, profile, language)
            meta["intent"] = "documents"

    # 4. Core onboarding flow (missing-information detection)
    state: dict | None = None  # local copy; assigned back at persist time
    if reply_text is None:
        missing = _missing_fields(profile)
        category_just_classified = False

        state = dict(session.conversation_state or {})
        if not profile.get("category") and not profile.get("description"):
            reply_key = "ask_category"
        elif profile.get("category") and not state.get("category_confirmed") and not state.get("category_confirm_pending"):
            # Ask for confirmation of the classification once
            from app.data.taxonomy import TAXONOMY

            entry = next((e for e in TAXONOMY if e["key"] == profile.get("category")), None)
            display_name = (entry or {}).get("name", {}).get("en", profile.get("category"))
            reply_text = localise(MESSAGES["category_confirm"], language, category=display_name)
            state["category_confirm_pending"] = True
            meta["intent"] = "confirm_category"
        elif state.get("category_confirm_pending"):
            # merchant answered the confirmation — treat affirmatively unless negated
            negated = any(w in lowered for w in ["no", "not ", "incorrect", "wrong", "illa", "இல்லை", "नहीं", "kadu", "కాదు", "ಇಲ್ಲ"])
            state["category_confirm_pending"] = False
            if negated:
                state["category_confirmed"] = False
                state.pop("checklist_generated", None)
                profile["category"] = None
                row_now = _get_profile(db, session.id)
                if row_now is not None:
                    row_now.category = None
                reply_key = "ask_category"
            else:
                state["category_confirmed"] = True
                reply_text = localise(MESSAGES["acknowledge"], language)
        elif missing:
            _field, template_key = missing[0]
            reply_key = template_key
            meta["missing_field"] = _field
        else:
            # All key info present → finalise profile + generate checklist
            reply_text = _finalise_profile(db, session, profile, language)
            meta["intent"] = "profile_ready"
            category_just_classified = True

        if reply_key:
            reply_text = localise(MESSAGES[reply_key], language)

    # 5. Optional LLM polish (never changes extracted data or rules)
    if reply_text and __import__("app.config", fromlist=["get_settings"]).get_settings().openai_configured:
        polished = _llm_polish(text, reply_text, profile, language)
        if polished:
            reply_text = polished
            meta["llm_polished"] = True

    # 6. Persist assistant message + state
    db.add(ConversationMessage(
        conversation_id=conv.id, role="assistant", content=reply_text,
        language=language, agent="conversational_agent", meta=meta,
    ))
    session.last_activity = __import__("datetime").datetime.now(__import__("datetime").timezone.utc)
    if session.stage in {"welcome", "active"}:
        session.stage = "extracting" if profile.get("category") else "welcome"
    if state is not None:
        # Assign the (new) dict object so SQLAlchemy records the JSON change
        session.conversation_state = state
    db.commit()

    record_event(
        db, agent="conversational_agent", action="message_handled",
        session_id=session.id, input_ref=f"msg:{len(text)}chars",
        output_summary=f"stage={session.stage}, lang={language}, intent={meta.get('intent', 'flow')}",
        method=meta.get("llm_polished") and "llm+rules" or "rules",
        confidence=profile.get("confidence"), status="ok", commit=True,
    )

    return {
        "reply": reply_text,
        "language": language,
        "language_name": __import__("app.services.language_service", fromlist=["SUPPORTED_LANGUAGES"]).SUPPORTED_LANGUAGES.get(language, language),
        "stage": session.stage,
        "meta": meta,
        "profile": _public_profile(profile_row),
    }


def _apply_profile(row, profile: dict) -> None:
    """Copy extracted values onto the ORM row (only non-None new values)."""
    scalar_fields = [
        "business_name", "legal_name", "description", "category", "subcategory", "entity_type",
        "city", "state", "monthly_revenue", "annual_revenue", "revenue_period",
        "sales_channel", "presence", "contact_phone", "contact_email",
        "classification_method", "explanation",
    ]
    for key in scalar_fields:
        value = profile.get(key)
        if value is not None:
            setattr(row, key, value)
    if profile.get("matched_keywords"):
        row.matched_keywords = profile["matched_keywords"]
    if profile.get("confidence"):
        row.confidence = profile["confidence"]
    if profile.get("mcc_recommendation"):
        row.mcc_recommendation = profile["mcc_recommendation"]
    if profile.get("gst_guidance"):
        row.gst_guidance = profile["gst_guidance"]
    return row


def _public_profile(row) -> dict:
    if row is None:
        return {}
    return {
        "business_name": row.business_name,
        "category": row.category,
        "entity_type": row.entity_type,
        "city": row.city,
        "state": row.state,
        "monthly_revenue": row.monthly_revenue,
        "annual_revenue": row.annual_revenue,
        "description": (row.description or "")[:300],
        "confidence": row.confidence,
        "presence": row.presence,
        "sales_channel": row.sales_channel,
        "mcc": (row.mcc_recommendation or {}).get("recommended"),
        "gst_status": (row.gst_guidance or {}).get("status"),
    }


def _detect_document_intent(lowered: str) -> bool:
    return any(cue in lowered for cue in _DOC_INTENT_CUES)


def _detect_education_intent(lowered: str) -> str | None:
    for cue, topic in _EDU_INTENT_CUES.items():
        if cue in lowered:
            return topic
    return None


def _education_content(db: Session, topic_key: str, language: str) -> str | None:
    from app.models import MerchantEducationContent

    row = db.scalars(select(MerchantEducationContent).where(MerchantEducationContent.topic_key == topic_key)).first()
    if row is None:
        return None
    title = (row.title or {}).get(language) or (row.title or {}).get("en", topic_key)
    body = (row.body or {}).get(language) or (row.body or {}).get("en", "")
    return f"📚 **{title}**\n\n{body}"


def _documents_reply(db: Session, session: OnboardingSession, profile: dict, language: str) -> str:
    from app.models import DocumentChecklistItem

    items = list(db.scalars(select(DocumentChecklistItem).where(DocumentChecklistItem.session_id == session.id)))
    if not items:
        if profile.get("entity_type"):
            items = generate_checklist(db, session.id, profile, language)
            db.commit()
        else:
            return localise(MESSAGES["ask_entity_type"], language)

    required = [i for i in items if i.status == "required"]
    lines = [localise({
        "en": "Here are the documents you need:",
        "ta": "உங்களுக்குத் தேவையான ஆவணங்கள்:",
        "hi": "आपको ये दस्तावेज़ चाहिए:",
        "hinglish": "Aapko ye documents chahiye:",
        "te": "మీకు ఈ పత్రాలు కావాలి:",
        "kn": "ನಿಮ್ಮಗೆ ಈ ದಾಖಲೆಗಳು ಬೇಕು:",
    }, language)]
    for item in required[:8]:
        mark = "✅" if item.upload_status in {"validated", "needs_review"} and item.document_id else "•"
        lines.append(f"{mark} {item.document_name}")
    lines.append("")
    lines.append(localise(MESSAGES["stage_documents_hint"], language))
    return "\n".join(lines)


def _finalise_profile(db: Session, session: OnboardingSession, profile: dict, language: str) -> str:
    """All key facts present: generate checklist, mark stage, return summary."""
    from app.models import BusinessProfile

    row = _get_profile(db, session.id)
    if row is None:
        row = BusinessProfile(session_id=session.id)
        db.add(row)
        _apply_profile(row, profile)
        db.commit()
        row = _get_profile(db, session.id)

    items = generate_checklist(db, session.id, _profile_dict(row), language)
    session.stage = "profile_ready"
    session.conversation_state = {**(session.conversation_state or {}), "checklist_generated": True}
    db.commit()

    record_event(
        db, agent="document_advisor", action="checklist_generated", session_id=session.id,
        input_ref=f"entity:{row.entity_type}", output_summary=f"{len(items)} checklist items",
        method="deterministic_rules", status="ok", commit=True,
    )

    summary = biz.profile_summary(_profile_dict(row), language)
    return localise(MESSAGES["profile_confirm"], language, summary=summary) + "\n\n" + localise(MESSAGES["profile_ready"], language)


def _profile_dict(row) -> dict:
    if row is None:
        return {}
    return {c.name: getattr(row, c.name) for c in row.__table__.columns}


def _llm_polish(user_text: str, draft_reply: str, profile: dict, language: str) -> str | None:
    """Optional LLM polish of the draft reply. Never invents requirements or
    changes extracted identity/financial values."""
    settings = __import__("app.config", fromlist=["get_settings"]).get_settings()
    try:
        from openai import OpenAI

        client = OpenAI(api_key=settings.openai_api_key)
        lang_name = {"en": "English", "ta": "Tamil", "hi": "Hindi", "te": "Telugu", "kn": "Kannada", "hinglish": "Hinglish (romanised Hindi)"}.get(language, "English")
        resp = client.chat.completions.create(
            model=settings.openai_model,
            messages=[
                {
                    "role": "system",
                    "content": (
                        f"You are MerchantGPT, a friendly merchant-onboarding assistant for small Indian businesses. "
                        f"Reply in {lang_name}. Keep it short (<=80 words), simple, and friendly. "
                        "You may ONLY rephrase the draft reply — never invent legal, tax or KYC requirements, "
                        "never change numbers or names, and always keep the draft's facts."
                    ),
                },
                {"role": "user", "content": f"Merchant said: {user_text}\nDraft reply: {draft_reply}"},
            ],
            temperature=0.3,
            max_tokens=300,
        )
        content = (resp.choices[0].message.content or "").strip()
        return content or None
    except Exception as exc:  # noqa: BLE001
        logger.warning("llm_polish_failed", error=str(exc)[:200])
        return None  # fall back to deterministic reply
