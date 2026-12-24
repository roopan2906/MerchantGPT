"""Business classification / profile endpoints."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.sessions import get_session_or_404
from app.agents import business_identification as biz
from app.database import get_db
from app.models import BusinessProfile, OnboardingSession
from app.schemas.api import BusinessClassifyRequest, BusinessPatchRequest
from app.services.audit_service import record_event
from app.services.gst_rules_service import evaluate_gst
from app.services.mcc_service import recommend_mcc

router = APIRouter(prefix="/api/business", tags=["business"])


@router.post("/classify")
def classify(body: BusinessClassifyRequest, db: Session = Depends(get_db)):
    """Stateless classification of a business description."""
    result = biz.classify_business(body.text, db)
    revenue = biz.extract_revenue(body.text)
    location = biz.extract_location(body.text)
    entity = biz.extract_entity_type(body.text)
    category_key = result.category
    return {
        "classification": result.as_dict(),
        "revenue": revenue,
        "location": location,
        "entity": entity,
        "mcc": recommend_mcc(db, category_key, classification_confidence=result.confidence),
        "gst_guidance": evaluate_gst(
            db,
            annual_revenue=revenue.get("annual"),
            state=location.get("state"),
            nature=biz._guess_nature(category_key),
        ),
    }


def _profile_dict(row: BusinessProfile) -> dict:
    return {c.name: getattr(row, c.name) for c in row.__table__.columns}


@router.get("/{session_id}")
def get_profile(session_id: str, db: Session = Depends(get_db)):
    get_session_or_404(db, session_id)
    row = db.scalars(select(BusinessProfile).where(BusinessProfile.session_id == session_id)).first()
    if row is None:
        return {"session_id": session_id, "profile": {}}
    return {"session_id": session_id, "profile": _profile_dict(row)}


@router.patch("/{session_id}")
def patch_profile(session_id: str, body: BusinessPatchRequest, db: Session = Depends(get_db)):
    """Merchant edits/confirms extracted information (review step)."""
    get_session_or_404(db, session_id)
    row = db.scalars(select(BusinessProfile).where(BusinessProfile.session_id == session_id)).first()
    if row is None:
        row = BusinessProfile(session_id=session_id)
        db.add(row)

    updates = body.model_dump(exclude_none=True)
    for key, value in updates.items():
        setattr(row, key, value)

    # Recompute derived guidance after edits
    if row.category:
        row.mcc_recommendation = recommend_mcc(db, row.category, classification_confidence=row.confidence or 0.0)
    row.gst_guidance = evaluate_gst(
        db,
        annual_revenue=row.annual_revenue or (row.monthly_revenue * 12 if row.monthly_revenue else None),
        state=row.state,
        nature=biz._guess_nature(row.category),
    )
    db.commit()
    db.refresh(row)

    record_event(db, agent="business_identification", action="profile_updated",
                 session_id=session_id, input_ref="profile_patch",
                 output_summary=f"fields_updated={sorted(updates.keys())}",
                 method="merchant_edit", status="ok", commit=True)
    return {"session_id": session_id, "profile": _profile_dict(row)}


@router.get("/{session_id}/guidance")
def guidance(session_id: str, db: Session = Depends(get_db)):
    """GST + MCC guidance for the current profile."""
    get_session_or_404(db, session_id)
    row = db.scalars(select(BusinessProfile).where(BusinessProfile.session_id == session_id)).first()
    if row is None:
        raise HTTPException(status_code=404, detail="No business profile yet.")
    return {
        "gst": row.gst_guidance or evaluate_gst(db, annual_revenue=row.annual_revenue, state=row.state, nature=biz._guess_nature(row.category)),
        "mcc": row.mcc_recommendation or recommend_mcc(db, row.category, classification_confidence=row.confidence or 0.0),
    }
