"""Onboarding readiness score (0–100).

Transparent, category-based workflow-readiness score. It is explicitly NOT a
Razorpay approval probability or KYC score.
"""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import (
    BusinessProfile,
    DocumentChecklistItem,
    DocumentNameMatch,
    MerchantFormData,
    UploadedDocument,
)

DISCLAIMER = (
    "This score measures onboarding workflow readiness only. "
    "It is not an approval probability, not a KYC score, and not issued by any payment provider."
)

WEIGHTS = {
    "business_information": 25,
    "document_checklist": 30,
    "ocr_quality": 15,
    "identity_consistency": 15,
    "form_validation": 15,
}


def _business_score(profile: BusinessProfile | None) -> tuple[float, list[str], list[str]]:
    if profile is None:
        return 0.0, [], ["Describe your business in the chat to begin."]
    checks = {
        "category": bool(profile.category),
        "entity_type": bool(profile.entity_type),
        "city": bool(profile.city),
        "state": bool(profile.state),
        "revenue": profile.monthly_revenue is not None or profile.annual_revenue is not None,
        "business_name": bool(profile.business_name),
        "description": bool(profile.description),
    }
    completed = [k for k, v in checks.items() if v]
    missing = [k for k, v in checks.items() if not v]
    score = 100.0 * len(completed) / len(checks)
    actions = []
    labels = {
        "category": "business category",
        "entity_type": "entity type (individual/firm/company)",
        "city": "city",
        "state": "state",
        "revenue": "monthly revenue",
        "business_name": "business name",
        "description": "business description",
    }
    for m in missing:
        actions.append(f"Provide your {labels.get(m, m)} in the chat.")
    return score, completed, actions


def _document_score(db: Session, session_id: str) -> tuple[float, list[str], list[str], dict]:
    items = list(db.scalars(select(DocumentChecklistItem).where(DocumentChecklistItem.session_id == session_id)))
    required = [i for i in items if i.status == "required"]
    if not required:
        # checklist not generated yet
        return 0.0, [], ["Generate your document checklist (finish the chat flow)."], {"distribution": {}}
    done = [i for i in required if i.upload_status in {"validated", "needs_review"} and i.document_id]
    pending = [i for i in required if i not in done]
    score = 100.0 * len(done) / len(required)
    completed = [i.document_name for i in done]
    actions = [f"Upload: {i.document_name}" for i in pending]
    distribution: dict[str, int] = {}
    for i in items:
        distribution[i.upload_status] = distribution.get(i.upload_status, 0) + 1
    return score, completed, actions, {"distribution": distribution, "required_total": len(required), "required_done": len(done)}


def _ocr_score(db: Session, session_id: str) -> tuple[float, list[str], list[str]]:
    docs = list(db.scalars(select(UploadedDocument).where(UploadedDocument.session_id == session_id)))
    if not docs:
        return 0.0, [], ["Upload your documents so we can read them."]
    from app.models import DocumentExtraction

    total, count, failed = 0.0, 0, 0
    for doc in docs:
        ext = db.scalars(select(DocumentExtraction).where(DocumentExtraction.document_id == doc.id)).first()
        if ext is None:
            continue
        count += 1
        if ext.status == "failed":
            failed += 1
        total += ext.confidence
    if count == 0:
        return 0.0, [], ["Process your uploaded documents for OCR extraction."]
    avg = total / count
    score = avg * 100
    if failed:
        score = max(0.0, score - 20 * failed)
    actions = ["Re-upload blurry documents to improve extraction quality."] if avg < 0.5 else []
    if failed:
        actions.append("Retry or manually confirm documents that failed OCR.")
    return score, [], actions


def _identity_score(db: Session, session_id: str) -> tuple[float, list[str], list[str]]:
    matches = list(db.scalars(select(DocumentNameMatch).where(DocumentNameMatch.session_id == session_id)))
    if not matches:
        return 100.0, [], []  # nothing compared yet → neutral, documents dominate
    mism = [m for m in matches if m.status == "mismatch" and m.resolution_status not in {"resolved", "dismissed"}]
    review = [m for m in matches if m.status in {"manual_review", "possible_match"} and m.resolution_status not in {"resolved", "dismissed"}]
    ok = [m for m in matches if m.status == "match"]
    score = (100.0 * len(ok) + 60.0 * len(review)) / max(1, len(matches))
    if mism:
        score = min(score, 40.0)
    actions = []
    for m in mism:
        actions.append(f"Resolve name mismatch: {m.left_label} vs {m.right_label}.")
    for m in review:
        actions.append(f"Confirm possible name difference: {m.left_label} vs {m.right_label}.")
    completed = [f"{m.left_label} ↔ {m.right_label}: {m.status}" for m in ok]
    return score, completed, actions


def _form_score(db: Session, session_id: str) -> tuple[float, list[str], list[str]]:
    form = db.scalars(select(MerchantFormData).where(MerchantFormData.session_id == session_id)).first()
    if form is None:
        return 0.0, [], ["Review and compile your merchant form."]
    if form.confirmed:
        return 100.0, ["Merchant form confirmed"], []
    errors = (form.validation or {}).get("errors", [])
    if form.status == "ready":
        return 85.0, ["Form compiled and ready"], ["Confirm your form in Review & Submit."]
    return 40.0, [], [f"Fix {len(errors)} form issue(s) and recompile."]


def compute_readiness(db: Session, session_id: str) -> dict:
    profile = db.scalars(select(BusinessProfile).where(BusinessProfile.session_id == session_id)).first()

    b_score, b_done, b_actions = _business_score(profile)
    d_score, d_done, d_actions, d_meta = _document_score(db, session_id)
    o_score, o_done, o_actions = _ocr_score(db, session_id)
    i_score, i_done, i_actions = _identity_score(db, session_id)
    f_score, f_done, f_actions = _form_score(db, session_id)

    categories = {
        "business_information": {"score": round(b_score, 1), "weight": WEIGHTS["business_information"], "completed": b_done, "outstanding": b_actions},
        "document_checklist": {"score": round(d_score, 1), "weight": WEIGHTS["document_checklist"], "completed": d_done, "outstanding": d_actions, **d_meta},
        "ocr_quality": {"score": round(o_score, 1), "weight": WEIGHTS["ocr_quality"], "completed": o_done, "outstanding": o_actions},
        "identity_consistency": {"score": round(i_score, 1), "weight": WEIGHTS["identity_consistency"], "completed": i_done, "outstanding": i_actions},
        "form_validation": {"score": round(f_score, 1), "weight": WEIGHTS["form_validation"], "completed": f_done, "outstanding": f_actions},
    }

    overall = sum(categories[k]["score"] * categories[k]["weight"] for k in WEIGHTS) / sum(WEIGHTS.values())
    overall = round(overall, 1)

    # next recommended action: highest-weight category with outstanding items
    next_action = None
    for key in sorted(WEIGHTS, key=lambda k: -WEIGHTS[k]):
        outs = categories[key]["outstanding"]
        if outs:
            next_action = outs[0]
            break
    if next_action is None:
        next_action = "All workflow steps complete — you can submit in Test Mode." if overall >= 95 else "Review and confirm your form."

    outstanding = [a for c in categories.values() for a in c["outstanding"]]

    return {
        "overall": overall,
        "categories": categories,
        "completed_requirements": [x for c in categories.values() for x in c["completed"]],
        "outstanding_issues": outstanding,
        "next_action": next_action,
        "disclaimer": DISCLAIMER,
    }
