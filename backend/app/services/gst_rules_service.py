"""Versioned GST guidance rules engine.

IMPORTANT: this engine produces *indicative* guidance only. It never declares
a merchant GST-exempt based solely on a turnover threshold, and every result
carries an explicit "confirm with an authorized professional" disclaimer.
"""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.data.rules_data import GST_GUIDANCE_CONFIG, GST_RULE_VERSION
from app.models import OnboardingRule

NATURE_LABELS = {
    "goods": "supply of goods",
    "services": "supply of services",
    "both": "supply of goods and services",
}


def _load_config(db: Session | None) -> dict:
    """Prefer the versioned rule row in the DB; fall back to static config."""
    if db is not None:
        row = db.scalars(
            select(OnboardingRule).where(OnboardingRule.rule_key == "gst_guidance", OnboardingRule.active.is_(True))
        ).first()
        if row and row.config:
            cfg = dict(row.config)
            cfg.setdefault("version", row.version)
            return cfg
    return GST_GUIDANCE_CONFIG


def _thresholds_for(cfg: dict, state: str | None, nature: str) -> dict:
    special = state in set(cfg.get("special_category_states", []))
    table = cfg.get("special_category_thresholds", {}) if special else cfg.get("default_thresholds", {})
    if nature in table:
        base = table[nature]
    else:
        # mixed/unknown supply → use the higher (more conservative to register) limit
        base = max(table.values()) if table else 0
    return {"amount": base, "special_category_state": special}


def evaluate_gst(
    db: Session | None,
    *,
    annual_revenue: float | None,
    state: str | None,
    nature: str = "services",
    gst_registered: bool | None = None,
) -> dict:
    """Return indicative GST guidance for a merchant profile.

    Never says "GST is definitely not required" — always returns the
    professional-confirmation disclaimer.
    """
    cfg = _load_config(db)
    disclaimer = cfg.get(
        "disclaimer",
        "Please confirm this requirement with an authorized GST professional or official GST guidance.",
    )

    nature = nature if nature in {"goods", "services", "both"} else "services"
    th = _thresholds_for(cfg, state, nature)
    threshold = th["amount"]

    result: dict = {
        "version": cfg.get("version", GST_RULE_VERSION),
        "source": cfg.get("source", ""),
        "state": state,
        "nature_of_supply": nature,
        "nature_label": NATURE_LABELS.get(nature, nature),
        "threshold": threshold,
        "threshold_display": f"₹{threshold / 100_000:g} lakh",
        "special_category_state": th["special_category_state"],
        "annual_revenue": annual_revenue,
        "disclaimer": disclaimer,
        "status": "unknown",
        "indication": None,
        "notes": [],
        "requires_professional_confirmation": True,
    }

    if gst_registered is True:
        result["status"] = "registered"
        result["indication"] = "GST registered — provide your GST certificate."
        result["notes"].append("If you already hold a GSTIN, upload the registration certificate.")
        return result

    if annual_revenue is None:
        result["status"] = "insufficient_information"
        result["indication"] = (
            "We don't know your annual turnover yet, so we cannot indicate anything about GST. "
            "Please confirm with an authorized GST professional or official GST guidance."
        )
        return result

    if annual_revenue >= threshold:
        result["status"] = "registration_likely_required"
        result["indication"] = (
            f"Your annual turnover appears to be at or above the commonly referenced "
            f"₹{threshold:,} limit for {result['nature_label']}"
            f"{' in ' + state if state else ''}. Registration may be required."
        )
        result["notes"].append(
            "This is indicative only. Rules include exceptions, composition scheme options and state variations."
        )
    else:
        # BELOW threshold — deliberately NOT a declaration of exemption
        result["status"] = "below_threshold_not_a_conclusion"
        result["indication"] = (
            f"Your annual turnover appears to be below the commonly referenced "
            f"₹{threshold:,} limit for {result['nature_label']}"
            f"{' in ' + state if state else ''}. "
            "However, turnover alone does not decide GST registration — exceptions such as "
            "inter-state supply, specific business activities or notifications may still apply."
        )
        result["notes"].append(
            "Do not treat this as 'GST is not required'. " + disclaimer
        )

    result["exceptions_note"] = cfg.get("exceptions_note", "")
    return result
