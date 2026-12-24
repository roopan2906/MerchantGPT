"""Agent 1 — Business Identification Agent.

Pipeline: rule-based classification first (word-boundary keyword matching with
synonyms and multilingual normalisation), LLM fallback only for ambiguous
descriptions when external AI is explicitly enabled, then revenue / location /
entity extraction, GST guidance and MCC recommendation.

Output: a structured BusinessProfile dict.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

import structlog
from sqlalchemy.orm import Session

from app.config import get_settings
from app.data.taxonomy import CITY_STATE, ENTITY_PHRASES, TAXONOMY
from app.services.gst_rules_service import evaluate_gst
from app.services.language_service import detect_language, format_amount, localise
from app.services.mcc_service import recommend_mcc

logger = structlog.get_logger(__name__)

# City name aliases (local scripts + common spellings) → canonical key
_CITY_ALIASES: dict[str, str] = {
    "சென்னை": "chennai", "madras": "chennai",
    "கோயம்புத்தூர்": "coimbatore", "coimbatore": "coimbatore",
    "மதுரை": "madurai",
    "मुंबई": "mumbai", "bombay": "mumbai",
    "पुणे": "pune",
    "बेंगलुरु": "bangalore", "बंगलौर": "bangalore", "ಬೆಂಗಳೂರು": "bangalore",
    "मैसूर": "mysore", "ಮೈಸೂರು": "mysore",
    "हैदराबाद": "hyderabad", "హైదరాబాద్": "hyderabad",
    "दिल्ली": "delhi", "న్యూఢిల్లీ": "delhi", "న్యూ ఢిల్లీ": "delhi",
    "కోయంబత్తూరు": "coimbatore", "చెన్నై": "chennai",
    "मदुरै": "madurai", "तिरुपूर": "tiruppur",
    "విజయవాడ": "vijayawada", "విశాఖపట్నం": "visakhapatnam",
    "कोयंबटूर": "coimbatore", "चेन्नई": "chennai",
    "कोच्चि": "kochi", "கொச்சி": "kochi",
    "तिरुवनंतपुरम": "thiruvananthapuram", "திருவனந்தபுரம்": "thiruvananthapuram",
    "जयपुर": "jaipur", "लखनऊ": "lucknow", "अहमदाबाद": "ahmedabad",
    "कोलकाता": "kolkata", "चंडीगढ़": "chandigarh", "पटना": "patna",
    "इंदौर": "indore", "भोपाल": "bhopal", "रांची": "ranchi",
    "भुवनेश्वर": "bhubaneswar", "गुवाहाटी": "guwahati",
}

_REVENUE_NUMBER_RE = re.compile(
    r"(?:₹|rs\.?|inr)?\s*([0-9]+(?:[.,][0-9]+)?)\s*"
    r"(crore|करोड़|கோடி|cr\b|lakh|लाख|லட்சம்|lac\b|lakhs|thousand|हज़ार|हजार|ஆயிரம்|k\b)?",
    re.I,
)

_ANNUAL_CUES = ["per year", "yearly", "annual", "annually", "per annum", "salaana", "सालाना", "வருடம்", "prati varsh", "year"]
_MONTHLY_CUES = ["per month", "monthly", "mahine", "महीने", "மாதம்", "ஒரு மாதம்", "month"]

_ENTITY_ORDER = ["private_limited", "public_limited", "sole_proprietorship", "partnership", "llp", "trust", "cooperative", "individual"]


@dataclass
class ClassificationResult:
    category: str | None
    display_name: str | None
    matched_keywords: list[str] = field(default_factory=list)
    method: str = "keyword"          # keyword | llm | none
    confidence: float = 0.0
    explanation: str = ""
    candidates: list[dict] = field(default_factory=list)
    ambiguous: bool = False

    def as_dict(self) -> dict:
        return {
            "category": self.category,
            "display_name": self.display_name,
            "matched_keywords": self.matched_keywords,
            "method": self.method,
            "confidence": round(self.confidence, 3),
            "explanation": self.explanation,
            "candidates": self.candidates,
            "ambiguous": self.ambiguous,
        }


def _normalise(text: str) -> str:
    import unicodedata

    text = text.lower()
    out: list[str] = []
    for ch in text:
        cat = unicodedata.category(ch)
        # keep letters/digits (incl. Indic scripts), whitespace, currency/%/., and
        # combining marks (Tamil/Hindi vowel signs are category Mn and must survive)
        if ch.isalnum() or ch.isspace() or ch in "₹%." or cat.startswith("M"):
            out.append(ch)
        else:
            out.append(" ")
    return re.sub(r"\s+", " ", "".join(out)).strip()


def _word_boundary_match(keyword: str, normalised_text: str) -> bool:
    kw = keyword.lower().strip()
    if not kw:
        return False
    pattern = r"(?<!\w)" + re.escape(kw).replace(r"\ ", r"\s+") + r"(?!\w)"
    return bool(re.search(pattern, normalised_text, flags=re.UNICODE))


def classify_business(text: str, db: Session | None = None) -> ClassificationResult:
    """Rule-based classification with word-boundary keyword matching."""
    if not text or not text.strip():
        return ClassificationResult(None, None, [], "none", 0.0, "No description provided.")

    normalised = _normalise(text)
    scores: dict[str, dict] = {}

    for entry in TAXONOMY:
        hits: list[str] = []
        score = 0.0
        for _lang, keywords in entry.get("keywords", {}).items():
            if isinstance(keywords, str):
                keywords = [keywords]
            for kw in keywords:
                if _word_boundary_match(kw, normalised):
                    phrase_bonus = 2.0 if " " in kw else 1.0
                    # longer keywords are more specific
                    specificity = 1.0 + min(0.5, len(kw) / 40)
                    score += phrase_bonus * specificity
                    hits.append(kw)
        for kw in entry.get("synonyms", []):
            if _word_boundary_match(kw, normalised):
                score += 1.5
                hits.append(kw)
        if score > 0:
            scores[entry["key"]] = {"score": score, "hits": hits, "entry": entry}

    if not scores:
        # Ambiguous / no keyword hit → LLM fallback when explicitly enabled.
        # Deterministic guard: the LLM may only ever propose an EXISTING taxonomy key.
        llm = _llm_classify(text)
        if llm and llm.category in {e["key"] for e in TAXONOMY}:
            return llm
        return ClassificationResult(
            None, None, [], "none", 0.0,
            "Could not identify the business type from the description.",
            ambiguous=True,
        )

    ranked = sorted(scores.items(), key=lambda kv: kv[1]["score"], reverse=True)
    top_key, top = ranked[0]
    top_score = top["score"]
    second_score = ranked[1][1]["score"] if len(ranked) > 1 else 0.0

    # Confidence: absolute strength + margin over the runner-up
    absolute = min(1.0, top_score / 6.0)
    margin = 1.0 if top_score > 0 else 0.0
    if second_score > 0:
        margin = max(0.0, min(1.0, (top_score - second_score) / top_score))
    confidence = round(min(0.98, 0.45 * absolute + 0.55 * margin + (0.1 if top_score >= 4 else 0.0)), 3)
    confidence = max(confidence, 0.35)  # a hit always carries some signal

    ambiguous = bool(second_score > 0 and (top_score - second_score) / top_score < 0.25 and confidence < 0.75)

    if ambiguous:
        llm = _llm_classify(text)
        if llm and llm.category in {e["key"] for e in TAXONOMY}:
            llm.candidates = _candidates(ranked)
            return llm

    entry = top["entry"]
    display = entry.get("name", {}).get("en", top_key)
    explanation = (
        f"Matched business category '{display}' using keywords: "
        + ", ".join(sorted(set(top["hits"]))[:6])
        + f" (score {top_score:.1f})."
    )
    return ClassificationResult(
        category=top_key,
        display_name=display,
        matched_keywords=sorted(set(top["hits"])),
        method="keyword",
        confidence=confidence,
        explanation=explanation,
        candidates=_candidates(ranked),
        ambiguous=ambiguous,
    )


def _candidates(ranked: list[tuple[str, dict]], n: int = 3) -> list[dict]:
    out = []
    for key, data in ranked[:n]:
        out.append({
            "category": key,
            "display_name": data["entry"].get("name", {}).get("en", key),
            "score": round(data["score"], 2),
        })
    return out


def _llm_classify(text: str) -> ClassificationResult | None:
    """LLM fallback — output is validated against the taxonomy; the LLM can
    only pick an existing category, never invent one or override rules."""
    settings = get_settings()
    if not settings.openai_configured:
        return None
    try:
        from openai import OpenAI

        client = OpenAI(api_key=settings.openai_api_key)
        keys = [e["key"] for e in TAXONOMY]
        resp = client.chat.completions.create(
            model=settings.openai_model,
            messages=[
                {
                    "role": "system",
                    "content": (
                        "You classify Indian businesses into exactly one category from this list: "
                        + ", ".join(keys)
                        + ". Reply with JSON: {\"category\": \"<key>\"}. If none fits, reply {\"category\": null}."
                    ),
                },
                {"role": "user", "content": text[:1500]},
            ],
            temperature=0,
            max_tokens=100,
        )
        import json

        raw = (resp.choices[0].message.content or "").strip()
        raw = raw[raw.find("{"): raw.rfind("}") + 1] if "{" in raw else raw
        data = json.loads(raw)
        key = data.get("category")
        if key and key in {e["key"] for e in TAXONOMY}:
            entry = next(e for e in TAXONOMY if e["key"] == key)
            return ClassificationResult(
                category=key,
                display_name=entry.get("name", {}).get("en", key),
                matched_keywords=[],
                method="llm",
                confidence=0.7,
                explanation="Classified by the configured AI model (validated against the fixed taxonomy).",
            )
    except Exception as exc:  # noqa: BLE001
        logger.warning("llm_classify_failed", error=str(exc)[:200])
    return None


# --------------------------------------------------------------------------- #
# Extraction helpers
# --------------------------------------------------------------------------- #
def extract_revenue(text: str) -> dict:
    """Extract monthly/annual revenue and normalise to INR floats."""
    if not text:
        return {"monthly": None, "annual": None, "period": None, "raw": None, "confidence": 0.0}

    normalised = text.lower().replace(",", "")
    m = _REVENUE_NUMBER_RE.search(normalised)
    if not m:
        return {"monthly": None, "annual": None, "period": None, "raw": None, "confidence": 0.0}

    raw_number = float(m.group(1).replace(",", ""))
    unit = (m.group(2) or "").lower()

    multiplier = 1.0
    if unit.startswith("crore") or unit == "cr" or unit == "करोड़" or unit == "கோடி":
        multiplier = 10_000_000
    elif unit.startswith("lakh") or unit.startswith("lac") or unit == "लाख" or unit == "லட்சம்":
        multiplier = 100_000
    elif unit.startswith("thousand") or unit in {"हज़ार", "हजार", "ஆயிரம்"} or unit == "k":
        multiplier = 1_000

    amount = raw_number * multiplier
    if amount <= 0 or amount > 100_000_000_000:
        return {"monthly": None, "annual": None, "period": None, "raw": m.group(0).strip(), "confidence": 0.0}

    is_annual = any(cue in normalised for cue in _ANNUAL_CUES) and not any(cue in normalised for cue in _MONTHLY_CUES)
    is_monthly = any(cue in normalised for cue in _MONTHLY_CUES)

    if is_annual and not is_monthly:
        annual = amount
        monthly = round(amount / 12, 2)
        period = "annual"
    elif is_monthly or not is_annual:
        monthly = amount
        annual = round(amount * 12, 2)
        period = "monthly"
    else:
        monthly = amount
        annual = round(amount * 12, 2)
        period = "monthly"

    confidence = 0.9 if unit else 0.6
    return {"monthly": monthly, "annual": annual, "period": period, "raw": m.group(0).strip(), "confidence": confidence}


def extract_location(text: str) -> dict:
    """Extract city (and state when derivable) from free text."""
    if not text:
        return {"city": None, "state": None, "confidence": 0.0}

    normalised = _normalise(text)

    # alias scan (covers local scripts since _normalise strips little of them)
    for alias, canonical in _CITY_ALIASES.items():
        if alias in text:
            state = CITY_STATE.get(canonical)
            return {"city": canonical.title(), "state": state, "confidence": 0.9}

    # direct city scan on both raw and normalised text
    for city, state in CITY_STATE.items():
        if _word_boundary_match(city, normalised) or city in text.lower():
            return {"city": city.title(), "state": state, "confidence": 0.85}

    # explicit state mention
    for state_name in set(CITY_STATE.values()):
        if state_name.lower() in normalised:
            return {"city": None, "state": state_name, "confidence": 0.6}

    return {"city": None, "state": None, "confidence": 0.0}


def extract_entity_type(text: str) -> dict:
    """Detect the business entity type via multilingual phrase matching."""
    if not text:
        return {"entity_type": None, "matched": [], "confidence": 0.0}

    lowered = text.lower()
    normalised = _normalise(text)
    best: dict = {"entity_type": None, "matched": [], "confidence": 0.0}

    # longer/more specific phrases first
    for entity in _ENTITY_ORDER:
        phrases = ENTITY_PHRASES.get(entity, {})
        matched: list[str] = []
        for _lang, values in phrases.items():
            if isinstance(values, str):
                values = [values]
            for phrase in values:
                if " " in phrase:
                    if phrase in lowered or _word_boundary_match(phrase, normalised):
                        matched.append(phrase)
                else:
                    if _word_boundary_match(phrase, normalised):
                        matched.append(phrase)
        if matched:
            # individual cues like "myself"/"own name" are weaker signals
            confidence = 0.9 if entity != "individual" else 0.7
            return {"entity_type": entity, "matched": matched, "confidence": confidence}
    return best


def extract_business_name(text: str) -> str | None:
    patterns = [
        r"(?:business|shop|store|brand)\s*(?:name\s*)?(?:is|called|named)\s+[\"']?([A-Z][\w&'s -]{2,60})",
        r"(?:named|called)\s+[\"']([^\"']{3,60})[\"']",
        r"[\"']([A-Z][\w&'s -]{2,60})[\"']\s+(?:is\s+)?(?:my|our)\s+(?:business|shop|store)",
    ]
    for pat in patterns:
        m = re.search(pat, text, flags=re.I)
        if m:
            name = m.group(1).strip().strip("\"'.,")
            if name and len(name) >= 3:
                return name[:255]
    return None


def extract_contact(text: str) -> dict:
    phone = re.search(r"\b([6-9][0-9]{9})\b", text)
    email = re.search(r"\b([A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,})\b", text)
    return {
        "phone": phone.group(1) if phone else None,
        "email": email.group(1) if email else None,
    }


def extract_presence(text: str) -> dict:
    online_cues = ["instagram", "online", "website", "whatsapp", "zomato", "swiggy", "amazon",
                   "flipkart", "facebook", "meesho", "youtube", "google my business", "app"]
    offline_cues = ["shop", "store", "stall", "counter", "street", "market", "physical", "offline"]
    lowered = text.lower()
    online = any(c in lowered for c in online_cues)
    offline = any(c in lowered for c in offline_cues)
    if online and offline:
        presence, channel = "both", "both"
    elif online:
        presence, channel = "online", "online"
    elif offline:
        presence, channel = "offline", "offline"
    else:
        presence, channel = None, None
    return {"presence": presence, "sales_channel": channel}


# --------------------------------------------------------------------------- #
# Full profile builder
# --------------------------------------------------------------------------- #
def build_profile(
    db: Session,
    *,
    text: str,
    language: str = "en",
    existing: dict | None = None,
) -> dict:
    """Merge everything we can learn from `text` into a profile dict.

    Existing values are never overwritten with weaker signals: only fields the
    text actually contains are updated.
    """
    profile: dict = dict(existing or {})

    classification = classify_business(text, db)
    if classification.category and (not profile.get("category") or classification.confidence >= 0.6):
        profile["category"] = classification.category
        profile["subcategory"] = profile.get("subcategory")
        profile["matched_keywords"] = classification.matched_keywords
        profile["classification_method"] = classification.method
        profile["confidence"] = classification.confidence
        profile["explanation"] = classification.explanation

    revenue = extract_revenue(text)
    if revenue["monthly"] is not None and revenue["confidence"] >= 0.6:
        if profile.get("monthly_revenue") in (None, 0):
            profile["monthly_revenue"] = revenue["monthly"]
            profile["annual_revenue"] = revenue["annual"]
            profile["revenue_period"] = revenue["period"]

    location = extract_location(text)
    if location["city"] and not profile.get("city"):
        profile["city"] = location["city"]
    if location["state"] and not profile.get("state"):
        profile["state"] = location["state"]

    entity = extract_entity_type(text)
    if entity["entity_type"] and not profile.get("entity_type"):
        profile["entity_type"] = entity["entity_type"]

    name = extract_business_name(text)
    if name and not profile.get("business_name"):
        profile["business_name"] = name

    contact = extract_contact(text)
    if contact["phone"] and not profile.get("contact_phone"):
        profile["contact_phone"] = contact["phone"]
    if contact["email"] and not profile.get("contact_email"):
        profile["contact_email"] = contact["email"]

    presence = extract_presence(text)
    if presence["presence"] and not profile.get("presence"):
        profile["presence"] = presence["presence"]
        profile["sales_channel"] = presence["sales_channel"]

    # Only treat the message as a business description when it carries signal
    # (a category hit or a reasonably full sentence) — greetings must not
    # pollute the description field.
    if text and len(text.split()) >= 5 and (classification.category or not profile.get("description")):
        if not profile.get("description"):
            profile["description"] = text[:2000]
        elif text not in profile["description"]:
            profile["description"] = (profile["description"] + "\n" + text)[:2000]

    # Derived guidance (only when we have enough signal)
    if profile.get("category"):
        profile["mcc_recommendation"] = recommend_mcc(
            db, profile["category"], classification_confidence=profile.get("confidence", 0.0)
        )
    if profile.get("annual_revenue") is not None or profile.get("entity_type"):
        nature = _guess_nature(profile.get("category"))
        profile["gst_guidance"] = evaluate_gst(
            db,
            annual_revenue=profile.get("annual_revenue"),
            state=profile.get("state"),
            nature=nature,
        )

    profile["last_extraction"] = {
        "language": language,
        "classification": classification.as_dict(),
        "revenue": revenue,
        "location": location,
        "entity": entity,
    }
    return profile


def _guess_nature(category: str | None) -> str:
    if not category:
        return "services"
    entry = next((e for e in TAXONOMY if e["key"] == category), None)
    return (entry or {}).get("gst_nature") or "services"


def profile_summary(profile: dict, language: str = "en") -> str:
    lines = []
    if profile.get("business_name"):
        lines.append(f"• {localise({'en': 'Business', 'ta': 'வணிகம்', 'hi': 'व्यवसाय', 'hinglish': 'Business', 'te': 'వ్యాపారం', 'kn': 'ವ್ಯಾಪಾರ'}, language)}: {profile['business_name']}")
    if profile.get("category"):
        lines.append(f"• {localise({'en': 'Category', 'ta': 'வகை', 'hi': 'श्रेणी', 'hinglish': 'Category', 'te': 'వర్గం', 'kn': 'ವರ್ಗ'}, language)}: {profile['category']}")
    if profile.get("entity_type"):
        lines.append(f"• {localise({'en': 'Entity type', 'ta': 'நிறுவன வகை', 'hi': 'इकाई प्रकार', 'hinglish': 'Entity type', 'te': 'సంస్థ రకం', 'kn': 'ಸಂಸ್ಥೆ ಪ್ರಕಾರ'}, language)}: {profile['entity_type']}")
    if profile.get("city") or profile.get("state"):
        lines.append(f"• {localise({'en': 'Location', 'ta': 'இடம்', 'hi': 'स्थान', 'hinglish': 'Location', 'te': 'స్థానం', 'kn': 'ಸ್ಥಳ'}, language)}: {', '.join(x for x in [profile.get('city'), profile.get('state')] if x)}")
    if profile.get("monthly_revenue"):
        lines.append(f"• {localise({'en': 'Monthly revenue', 'ta': 'மாத வருமானம்', 'hi': 'मासिक आय', 'hinglish': 'Monthly income', 'te': 'నెలవారీ ఆదాయం', 'kn': 'ಮಾಸಿಕ ಆದಾಯ'}, language)}: {format_amount(profile['monthly_revenue'], language)}")
    return "\n".join(lines)
