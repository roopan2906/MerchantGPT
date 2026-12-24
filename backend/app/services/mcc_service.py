"""Merchant Category Code (MCC) recommendation engine.

Produces a *candidate* recommendation with a reason and confidence. It never
claims the MCC is officially assigned — manual review status is always shown.
"""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.data.rules_data import MCC_CATALOG, MCC_RULE_VERSION
from app.models import OnboardingRule

# Fallback mapping used when the DB rule row is absent
DEFAULT_CATEGORY_MCC: dict[str, str] = {
    "tiffin_service": "5814", "restaurant": "5812", "bakery": "5462", "sweet_shop": "5499",
    "tea_cafe": "5814", "ice_cream_parlour": "5499", "juice_center": "5814",
    "street_food_cart": "5814", "catering_service": "5812", "home_food_business": "5814",
    "packaged_food_manufacturing": "2099", "dairy_shop": "5411",
    "kirana_store": "5411", "supermarket": "5411", "general_store": "5411",
    "mobile_shop": "5732", "stationery_shop": "5943", "clothing_store": "5651",
    "footwear_shop": "5661", "jewelry_shop": "5944", "hardware_store": "5251",
    "furniture_shop": "5712", "electronics_store": "5732", "book_shop": "5942",
    "beauty_salon": "7230", "barber_shop": "7230", "spa": "7299", "yoga_class": "7997",
    "gym": "7997", "makeup_artist": "7230", "cosmetics_store": "5977",
    "home_tuition": "8299", "coaching_institute": "8220", "school": "8211",
    "preschool": "8211", "training_institute": "8299", "online_course_creator": "8299",
    "freelance_services": "8999", "consultancy": "8999", "chartered_accountant": "8931",
    "legal_services": "8111", "interior_designer": "7394", "photography": "7221",
    "event_management": "7399", "digital_marketing_agency": "7311",
    "web_development": "7372", "design_studio": "7394",
    "clinic": "8011", "pharmacy": "5912", "diagnostic_lab": "8071", "home_care": "8099",
    "physiotherapy": "8049", "ayurveda_centre": "8099",
    "taxi_service": "4121", "delivery_service": "4215", "transport_logistics": "4214",
    "driving_school": "8299", "vehicle_rental": "7512", "travel_agency": "4722",
    "small_manufacturing": "2099", "textile_manufacturing": "2299",
    "food_processing": "2099", "furniture_manufacturing": "5712",
    "metal_fabrication": "1799", "electrical_works": "1731",
    "handicraft_manufacturing": "5933", "printing_press": "2759",
    "farm": "0199", "poultry": "0199", "dairy_farming": "0199",
    "nursery_florist": "5992", "fisheries": "0199", "seeds_fertilizer_store": "5252",
    "construction": "1521", "painting_contractor": "5231", "plumbing_services": "5986",
    "real_estate_agent": "6531", "architect": "8911",
    "housekeeping": "7349", "ac_repair": "7629", "laundry": "7211",
    "pet_shop": "5995", "security_services": "7399", "water_delivery": "5984",
    "boutique": "5651", "tailoring_shop": "7299", "accessories_shop": "5999",
    "gifting_store": "5947", "toy_shop": "5945",
    "hotel": "7011", "homestay": "7011", "banquet": "7399",
    "insurance_agent": "6411", "financial_advisor": "6211", "recruitment_agency": "7361",
    "mobile_recharge_shop": "4814", "scrap_dealer": "5933",
}


def _category_map(db: Session | None) -> dict[str, str]:
    if db is not None:
        row = db.scalars(
            select(OnboardingRule).where(OnboardingRule.rule_key == "mcc_mapping", OnboardingRule.active.is_(True))
        ).first()
        if row and row.config:
            return row.config.get("category_to_mcc", DEFAULT_CATEGORY_MCC)
    return DEFAULT_CATEGORY_MCC


def recommend_mcc(db: Session | None, category_key: str | None, *, classification_confidence: float = 0.0) -> dict:
    """Return an MCC candidate for a business category (always for manual review)."""
    if not category_key:
        return {
            "recommended": None,
            "description": None,
            "reason": "Business category not identified yet.",
            "confidence": 0.0,
            "manual_review_required": True,
            "official": False,
            "version": MCC_RULE_VERSION,
            "disclaimer": "This is a recommendation only and is not an officially assigned merchant classification.",
        }

    mapping = _category_map(db)
    code = mapping.get(category_key)
    if not code:
        return {
            "recommended": None,
            "description": None,
            "reason": f"No MCC mapping configured for category '{category_key}'.",
            "confidence": 0.0,
            "manual_review_required": True,
            "official": False,
            "version": MCC_RULE_VERSION,
            "disclaimer": "This is a recommendation only and is not an officially assigned merchant classification.",
        }

    description = MCC_CATALOG.get(code, {}).get("description", "")
    confidence = round(min(0.95, 0.55 + 0.4 * classification_confidence), 2)
    return {
        "recommended": code,
        "description": description,
        "reason": f"Mapped from business category '{category_key}' using the configured MCC mapping.",
        "confidence": confidence,
        "manual_review_required": True,
        "official": False,
        "version": MCC_RULE_VERSION,
        "disclaimer": "This is a recommendation only and is not an officially assigned merchant classification.",
    }
