"""Language detection and localisation helpers.

Supports: Tamil, Hindi, English, Hinglish, Telugu, Kannada.
Detection combines Unicode-script analysis with Hinglish lexicon cues, and
always allows the merchant to override manually.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

SUPPORTED_LANGUAGES: dict[str, str] = {
    "en": "English",
    "hi": "हिन्दी (Hindi)",
    "hinglish": "Hinglish",
    "ta": "தமிழ் (Tamil)",
    "te": "తెలుగు (Telugu)",
    "kn": "ಕನ್ನಡ (Kannada)",
}

_SCRIPT_RANGES: dict[str, list[tuple[int, int]]] = {
    "ta": [(0x0B80, 0x0BFF)],
    "hi": [(0x0900, 0x097F)],
    "te": [(0x0C00, 0x0C7F)],
    "kn": [(0x0C80, 0x0CFF)],
}

# High-frequency Hinglish/Hindi romanised function words
_HINGLISH_CUES = {
    "hai", "hain", "hoon", "hun", "ka", "ki", "ke", "ko", "se", "mein", "me", "par",
    "aur", "nahi", "nahin", "nhi", "kya", "kaise", "kaise", "kyun", "kyu", "aap", "ap",
    "mera", "meri", "mere", "tum", "tera", "teri", "chahata", "chahate", "chalata",
    "chalate", "karta", "karte", "karti", "deta", "dete", "dungi", "karunga", "karungi",
    "hoon", "batao", "bata", "bhai", "ji", "haan", "theek", "sahi", "bhi", "toh", "phir",
    "abhi", "wala", "wali", "walon", "dukaan", "dukan", "vyapar", "bechta", "bech",
    "liye", "liya", "wala", "chahiye", "bana", "banaya", "gaya", "gayi", "hoga", "hogi",
}

_ENGLISH_STOPWORDS = {
    "the", "and", "run", "business", "shop", "store", "sell", "sells", "my", "in", "of",
    "to", "we", "i", "a", "an", "is", "are", "for", "with", "from", "on", "at", "by",
}

_LATIN_WORD_RE = re.compile(r"[A-Za-z']+")


@dataclass
class LanguageResult:
    language: str
    confidence: float
    method: str  # script | lexicon | manual | default
    mixed: bool = False

    def as_dict(self) -> dict:
        return {
            "language": self.language,
            "language_name": SUPPORTED_LANGUAGES.get(self.language, self.language),
            "confidence": round(self.confidence, 3),
            "method": self.method,
            "mixed": self.mixed,
        }


def _script_counts(text: str) -> dict[str, int]:
    counts = {code: 0 for code in _SCRIPT_RANGES}
    for ch in text:
        cp = ord(ch)
        for code, ranges in _SCRIPT_RANGES.items():
            if any(start <= cp <= end for start, end in ranges):
                counts[code] += 1
                break
    return counts


def detect_language(text: str, manual: str | None = None) -> LanguageResult:
    """Detect the language of a merchant message.

    Priority: explicit manual choice → script detection → Hinglish lexicon →
    English (default).
    """
    if manual and manual in SUPPORTED_LANGUAGES:
        return LanguageResult(manual, 1.0, "manual")

    if not text or not text.strip():
        return LanguageResult("en", 0.0, "default")

    scripts = _script_counts(text)
    script_total = sum(scripts.values())
    if script_total >= 2:
        dominant = max(scripts, key=scripts.get)
        share = scripts[dominant] / script_total
        # Devanagari + Latin mix → still Hindi family; flag as mixed
        mixed = script_total > 0 and any(v > 0 for k, v in scripts.items() if k != dominant)
        if dominant == "hi" and scripts.get("ta", 0) == 0:
            # Hindi mixed with latin — classify as hi unless heavily romanised Hindi
            return LanguageResult("hi", max(0.7, share), "script", mixed=mixed)
        return LanguageResult(dominant, max(0.7, share), "script", mixed=mixed)

    if script_total == 1:
        code = next(c for c, v in scripts.items() if v > 0)
        return LanguageResult(code, 0.95, "script")

    # Latin-only text: Hinglish vs English
    words = [w.lower() for w in _LATIN_WORD_RE.findall(text)]
    if not words:
        return LanguageResult("en", 0.5, "default")

    hinglish_hits = sum(1 for w in words if w in _HINGLISH_CUES)
    english_hits = sum(1 for w in words if w in _ENGLISH_STOPWORDS)

    if hinglish_hits >= 2 and hinglish_hits >= english_hits:
        confidence = min(0.9, 0.55 + 0.12 * hinglish_hits)
        return LanguageResult("hinglish", confidence, "lexicon")
    if hinglish_hits == 1 and english_hits <= 1 and len(words) <= 6:
        return LanguageResult("hinglish", 0.55, "lexicon")

    confidence = min(0.95, 0.6 + 0.05 * english_hits)
    return LanguageResult("en", confidence, "lexicon")


def localise(template: dict[str, str], language: str, **kwargs) -> str:
    """Pick the best available language from a template dict and format it."""
    text = template.get(language) or template.get("en") or next(iter(template.values()), "")
    try:
        return text.format(**kwargs)
    except (KeyError, IndexError):
        return text


def format_amount(amount: float | None, language: str = "en") -> str:
    """Format an INR amount in lakh/crore terms (India convention)."""
    if amount is None:
        return ""
    if amount >= 10_000_000:
        value = amount / 10_000_000
        suffix = "crore" if language in {"en", "hinglish"} else "கோடி" if language == "ta" else "करोड़" if language == "hi" else "crore"
        return f"₹{value:g} {suffix}"
    if amount >= 100_000:
        value = amount / 100_000
        suffix = "lakh" if language in {"en", "hinglish"} else "லட்சம்" if language == "ta" else "लाख" if language == "hi" else "lakh"
        return f"₹{value:g} {suffix}"
    return f"₹{amount:,.0f}"
