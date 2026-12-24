"""Cross-document name matching engine.

Handles exact/case-insensitive matches, initials, name order, common
abbreviations, punctuation and OCR-style spelling differences. A low score
alone never rejects a document — the engine returns 'manual_review' when the
signal is ambiguous, and always shows originals + reason + suggested action.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from app.data.rules_data import NAME_MATCH_CONFIG

_PUNCT_RE = re.compile(r"[^\w\s]", re.UNICODE)
_WS_RE = re.compile(r"\s+")

# Common OCR confusions: digit/letter pairs that frequently swap
_OCR_CONFUSIONS = {
    "0": "o", "1": "l", "8": "b", "5": "s", "2": "z", "6": "g",
    "o": "0", "l": "1", "s": "5", "z": "2", "g": "6", "b": "8",
}


@dataclass
class NameMatchResult:
    left_name: str
    right_name: str
    left_normalized: str
    right_normalized: str
    score: float
    status: str  # match | possible_match | mismatch | manual_review
    reason: str
    suggested_action: str
    method: str = "deterministic"

    def as_dict(self) -> dict:
        return {
            "left_name": self.left_name,
            "right_name": self.right_name,
            "left_normalized": self.left_normalized,
            "right_normalized": self.right_normalized,
            "score": round(self.score, 3),
            "status": self.status,
            "reason": self.reason,
            "suggested_action": self.suggested_action,
            "method": self.method,
        }


def normalize_name(name: str, *, strip_honorifics: bool = True) -> str:
    if not name:
        return ""
    text = name.strip().upper()
    text = _PUNCT_RE.sub(" ", text)
    text = _WS_RE.sub(" ", text).strip()
    if strip_honorifics:
        honorifics = {h.upper() for h in NAME_MATCH_CONFIG.get("common_honorifics", [])}
        tokens = [t for t in text.split() if t not in honorifics]
        text = " ".join(tokens)
    return text


def _ocr_fold(token: str) -> str:
    return "".join(_OCR_CONFUSIONS.get(ch, ch) for ch in token)


def _tokens(name: str) -> list[str]:
    return name.split()


def _sequence_ratio(a: str, b: str) -> float:
    from difflib import SequenceMatcher

    return SequenceMatcher(None, a, b).ratio()


def _initials_match(tokens_a: list[str], tokens_b: list[str]) -> bool:
    """True when one side's initials map onto the other side's tokens
    (e.g. 'PRIYA SHARMA' vs 'P. SHARMA')."""
    if not tokens_a or not tokens_b:
        return False
    # initial-form check: every token of the shorter list is a single letter
    # matching the first letter of a token in the longer list
    if len(tokens_a) <= len(tokens_b):
        short, long = tokens_a, tokens_b
    else:
        short, long = tokens_b, tokens_a
    if all(len(t) == 1 for t in short):
        used = set()
        for s in short:
            found = next((i for i, t in enumerate(long) if t[0] == s and i not in used), None)
            if found is None:
                return False
            used.add(found)
        return True
    return False


def _token_similarity(tokens_a: list[str], tokens_b: list[str]) -> float:
    if not tokens_a or not tokens_b:
        return 0.0
    folded_a = [_ocr_fold(t) for t in tokens_a]
    folded_b = [_ocr_fold(t) for t in tokens_b]
    matched = 0
    used: set[int] = set()
    for ta in folded_a:
        best, best_ratio = 0.0, -1.0
        for i, tb in enumerate(folded_b):
            if i in used:
                continue
            r = _sequence_ratio(ta, tb)
            if r > best_ratio:
                best, best_ratio = i, r
        if best_ratio >= 0.84 or (len(ta) > 1 and best_ratio >= 0.75):
            used.add(best)
            matched += 1
        elif best_ratio >= 0.6 and ta[0] == folded_b[best][0]:
            # partial credit for same first letter + moderate similarity (OCR errors)
            used.add(best)
            matched += 0.6
    return matched / max(len(tokens_a), len(tokens_b))


def compare_names(left: str, right: str, *, field: str = "name") -> NameMatchResult:
    """Compare two names and classify the relationship."""
    cfg = NAME_MATCH_CONFIG
    norm_left = normalize_name(left)
    norm_right = normalize_name(right)
    l_tokens, r_tokens = _tokens(norm_left), _tokens(norm_right)

    def _result(score: float, status: str, reason: str, action: str) -> NameMatchResult:
        return NameMatchResult(left, right, norm_left, norm_right, score, status, reason, action)

    if not norm_left or not norm_right:
        return _result(
            0.0, "manual_review",
            "One of the names could not be read from the document.",
            "Please confirm the name manually or re-upload a clearer image.",
        )

    if norm_left == norm_right:
        return _result(1.0, "match", "Names are identical after normalisation.", "No action needed.")

    # Same first letters + shared surname → e.g. PRIYA SHARMA vs P SHARMA
    if _initials_match(l_tokens, r_tokens):
        return _result(
            0.95, "match",
            "One name uses initials that expand to the other name (e.g. 'P. SHARMA' vs 'PRIYA SHARMA').",
            "No action needed — initials are accepted as a match.",
        )

    # Order-insensitive full comparison
    if sorted(l_tokens) == sorted(r_tokens):
        return _result(
            0.97, "match",
            "Same name in a different order (name parts swapped).",
            "No action needed — name order differences are accepted.",
        )

    token_score = _token_similarity(l_tokens, r_tokens)
    seq_score = _sequence_ratio(norm_left.replace(" ", ""), norm_right.replace(" ", ""))
    # order-insensitive sequence bonus
    seq_sorted = _sequence_ratio(" ".join(sorted(l_tokens)), " ".join(sorted(r_tokens)))

    score = (
        cfg.get("token_weight", 0.6) * token_score
        + cfg.get("sequence_weight", 0.4) * max(seq_score, seq_sorted)
    )

    if token_score >= 1.0:
        score = max(score, 0.93)

    match_th = cfg.get("match_threshold", 0.92)
    possible_th = cfg.get("possible_match_threshold", 0.75)
    review_th = cfg.get("manual_review_threshold", 0.55)

    if score >= match_th:
        return _result(score, "match", "Names match closely after normalisation and OCR-tolerance.", "No action needed.")

    if score >= possible_th:
        return _result(
            score, "possible_match",
            "Names are similar — small spelling or abbreviation differences found. "
            f"Normalised forms: '{norm_left}' vs '{norm_right}'.",
            "Please confirm both names refer to the same person. If yes, no change is needed.",
        )

    if score >= review_th:
        return _result(
            score, "manual_review",
            "Names are partially similar; automatic comparison is not confident. "
            f"Normalised forms: '{norm_left}' vs '{norm_right}'.",
            "Please check both documents. If the names are correct as-is, confirm manually; "
            "otherwise re-upload the document with the correct name.",
        )

    # Low score: never auto-reject — requires human confirmation
    return _result(
        score, "mismatch",
        "Names appear different between documents. "
        f"'{norm_left}' vs '{norm_right}'.",
        "Please verify the names on both documents. If both are genuinely different "
        "(e.g. name changed after marriage), provide a supporting document and confirm — "
        "we never change your details automatically.",
    )
