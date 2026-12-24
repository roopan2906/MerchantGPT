"""Agent 2 — Document Requirement Advisor.

Deterministic rules engine (versioned `onboarding_rules` rows). The LLM never
decides mandatory KYC/legal requirements — only entity type, business context
and the rule matrix do.
"""
from __future__ import annotations

import json

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import DocumentChecklistItem, OnboardingRule
from app.services.language_service import localise

# Localised short labels for checklist status (used in the UI)
STATUS_LABELS: dict[str, dict[str, str]] = {
    "required": {"en": "Required", "ta": "தேவை", "hi": "आवश्यक", "hinglish": "Zaroori", "te": "అవసరం", "kn": "ಅಗತ್ಯ"},
    "not_needed": {"en": "Not Needed", "ta": "தேவையில்லை", "hi": "ज़रूरी नहीं", "hinglish": "Nahi chahiye", "te": "అవసరం లేదు", "kn": "ಅಗತ್ಯವಿಲ್ಲ"},
    "conditional": {"en": "Conditionally Required", "ta": "நிபந்தனையுடன்", "hi": "शर्तों पर आवश्यक", "hinglish": "Condition par", "te": "షరతులు", "kn": "ಷರತುಗಳು"},
    "optional": {"en": "Optional", "ta": "விருப்பம்", "hi": "वैकल्पिक", "hinglish": "Optional", "te": "ఐచ్ఛికం", "kn": "ಐಚ್ಛಿಕ"},
    "pending_confirmation": {"en": "Pending Confirmation", "ta": "உறுதிப்பாட்டிற்கு காத்திருக்கிறது", "hi": "पुष्टि बाकी", "hinglish": "Confirm karna baaki", "te": "నిర్ధారణ పెండింగ్", "kn": "ದೃಢೀಕರಣ ಬಾಕಿ"},
}


def _load_rules(db: Session) -> list[dict]:
    rows = list(db.scalars(select(OnboardingRule).where(OnboardingRule.rule_type == "document_requirement")))
    rules = []
    for row in rows:
        cfg = dict(row.config or {})
        cfg["_version"] = row.version
        cfg["_source"] = row.source
        cfg["_active"] = row.active
        rules.append(cfg)
    if not rules:
        # Fallback: load static rules directly (seed may not have run yet)
        from app.data.rules_data import DOC_RULES, RULE_SOURCE, RULE_VERSION

        for rule in DOC_RULES:
            cfg = dict(rule)
            cfg["_version"] = RULE_VERSION
            cfg["_source"] = RULE_SOURCE
            cfg["_active"] = True
            rules.append(cfg)
    return [r for r in rules if r.get("_active", True)]


def _resolve_status(rule: dict, entity_type: str | None) -> str:
    status_map = rule.get("status", {})
    if entity_type and entity_type in status_map:
        return status_map[entity_type]
    if "*" in status_map:
        return status_map["*"]
    if entity_type is None:
        # cannot resolve without an entity type → ask for confirmation
        return "pending_confirmation"
    # entity not covered by this rule at all
    applies = rule.get("applies_to", ["*"])
    if "*" not in applies and entity_type not in applies:
        return "not_needed"
    return "conditional"


def generate_checklist(db: Session, session_id: str, profile: dict, language: str = "en") -> list[DocumentChecklistItem]:
    """Create/refresh the personalised document checklist for a session."""
    entity_type = profile.get("entity_type")
    rules = _load_rules(db)

    existing = {
        item.document_key: item
        for item in db.scalars(select(DocumentChecklistItem).where(DocumentChecklistItem.session_id == session_id))
    }

    items: list[DocumentChecklistItem] = []
    for rule in rules:
        document_key = rule.get("document_key")
        if not document_key:
            continue
        status = _resolve_status(rule, entity_type)
        name = rule.get("name", {})
        explanation = rule.get("explanation", {})
        reason = rule.get("reason", "")

        item = existing.get(document_key)
        if item is None:
            item = DocumentChecklistItem(session_id=session_id, document_key=document_key)
            db.add(item)

        item.document_name = localise(name, language) if name else document_key
        item.status = status
        item.reason = reason
        item.explanation = explanation if isinstance(explanation, dict) else {}
        item.applicable_entity = entity_type
        item.validation_requirements = rule.get("validation_requirements", [])
        item.rule_source = rule.get("_source")
        item.rule_version = rule.get("_version")
        # preserve upload status if a document was already uploaded
        items.append(item)

    db.flush()
    return items


def sync_derived_items(db: Session, session_id: str) -> None:
    """Satisfy checklist items that are derived from other extractions.

    'Bank Account Details' is not an upload — it is satisfied when the bank
    proof extraction (or manual confirmation) provided account number + IFSC.
    """
    from app.models import DocumentExtraction, UploadedDocument

    item = db.scalars(
        select(DocumentChecklistItem).where(
            DocumentChecklistItem.session_id == session_id,
            DocumentChecklistItem.document_key == "bank_account_details",
        )
    ).first()
    if item is None or item.upload_status == "validated":
        return

    docs = list(db.scalars(select(UploadedDocument).where(UploadedDocument.session_id == session_id)))
    for doc in docs:
        if doc.document_key not in {"bank_proof", "bank_statement"}:
            continue
        ext = db.scalars(select(DocumentExtraction).where(DocumentExtraction.document_id == doc.id)).first()
        fields = (ext.fields if ext else {}) or {}
        if fields.get("account_number") or fields.get("account_last4"):
            if fields.get("ifsc"):
                item.upload_status = "validated"
                item.document_id = doc.id
                db.flush()
                return


def checklist_summary(items: list[DocumentChecklistItem], language: str = "en") -> dict:
    required = [i for i in items if i.status == "required"]
    conditional = [i for i in items if i.status == "conditional"]
    optional = [i for i in items if i.status == "optional"]
    not_needed = [i for i in items if i.status == "not_needed"]
    pending = [i for i in items if i.status == "pending_confirmation"]
    return {
        "required": [{"key": i.document_key, "name": i.document_name, "upload_status": i.upload_status} for i in required],
        "conditional": [{"key": i.document_key, "name": i.document_name, "upload_status": i.upload_status} for i in conditional],
        "optional": [{"key": i.document_key, "name": i.document_name, "upload_status": i.upload_status} for i in optional],
        "pending_confirmation": [{"key": i.document_key, "name": i.document_name} for i in pending],
        "not_needed_count": len(not_needed),
        "total": len(items),
        "required_done": sum(1 for i in required if i.upload_status in {"validated", "needs_review"} and i.document_id),
        "required_total": len(required),
    }


def item_to_dict(item: DocumentChecklistItem, language: str = "en") -> dict:
    return {
        "id": item.id,
        "document_key": item.document_key,
        "document_name": item.document_name,
        "status": item.status,
        "status_label": STATUS_LABELS.get(item.status, {}).get(language)
        or STATUS_LABELS.get(item.status, {}).get("en", item.status),
        "reason": item.reason,
        "explanation": localise(item.explanation, language) if item.explanation else "",
        "applicable_entity": item.applicable_entity,
        "validation_requirements": item.validation_requirements,
        "rule_source": item.rule_source,
        "rule_version": item.rule_version,
        "upload_status": item.upload_status,
        "document_id": item.document_id,
        "updated_at": item.updated_at.isoformat() if item.updated_at else None,
    }
