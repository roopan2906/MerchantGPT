"""Admin rule-management endpoints (versioned, auditable; LLM cannot modify)."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import BusinessTaxonomy, MerchantEducationContent, OnboardingRule
from app.schemas.api import RuleCreateRequest, RulePatchRequest
from app.services.audit_service import record_event

router = APIRouter(prefix="/api/rules", tags=["rules"])


def _rule_to_dict(row: OnboardingRule) -> dict:
    return {
        "id": row.id,
        "rule_key": row.rule_key,
        "rule_type": row.rule_type,
        "version": row.version,
        "description": row.description,
        "source": row.source,
        "effective_date": row.effective_date.isoformat() if row.effective_date else None,
        "last_updated": row.last_updated.isoformat() if row.last_updated else None,
        "active": row.active,
        "config": row.config,
    }


@router.get("")
def list_rules(db: Session = Depends(get_db), rule_type: str | None = None, active: bool | None = None):
    stmt = select(OnboardingRule).order_by(OnboardingRule.rule_type, OnboardingRule.rule_key)
    if rule_type:
        stmt = stmt.where(OnboardingRule.rule_type == rule_type)
    if active is not None:
        stmt = stmt.where(OnboardingRule.active.is_(active))
    rows = list(db.scalars(stmt))
    return {
        "rules": [_rule_to_dict(r) for r in rows],
        "note": "Legal/compliance rules are versioned. Changes are audited and never applied by the LLM.",
    }


@router.get("/{rule_id}")
def get_rule(rule_id: int, db: Session = Depends(get_db)):
    row = db.get(OnboardingRule, rule_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Rule not found.")
    return _rule_to_dict(row)


@router.post("", status_code=201)
def create_rule(body: RuleCreateRequest, db: Session = Depends(get_db)):
    exists = db.scalars(select(OnboardingRule).where(OnboardingRule.rule_key == body.rule_key)).first()
    if exists:
        raise HTTPException(status_code=409, detail="rule_key already exists.")
    row = OnboardingRule(
        rule_key=body.rule_key, rule_type=body.rule_type, version=body.version,
        description=body.description, source=body.source or "admin-api",
        config=body.config, active=body.active,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    record_event(db, agent="rule_admin", action="rule_created", input_ref=body.rule_key,
                 output_summary=f"type={body.rule_type}, version={body.version}",
                 method="admin_api", status="ok", commit=True)
    return _rule_to_dict(row)


@router.patch("/{rule_id}")
def patch_rule(rule_id: int, body: RulePatchRequest, db: Session = Depends(get_db)):
    row = db.get(OnboardingRule, rule_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Rule not found.")
    if body.active is not None:
        row.active = body.active
    if body.config is not None:
        row.config = body.config
        row.version = _bump_version(row.version)
    if body.description is not None:
        row.description = body.description
    db.commit()
    db.refresh(row)
    record_event(db, agent="rule_admin", action="rule_updated", input_ref=row.rule_key,
                 output_summary=f"version={row.version}, active={row.active}",
                 method="admin_api", status="ok", commit=True)
    return _rule_to_dict(row)


def _bump_version(version: str) -> str:
    try:
        parts = version.split(".")
        parts[-1] = str(int(parts[-1]) + 1)
        return ".".join(parts)
    except (ValueError, AttributeError):
        return version + ".1"


@router.get("/reference/taxonomy")
def taxonomy(db: Session = Depends(get_db)):
    rows = list(db.scalars(select(BusinessTaxonomy).where(BusinessTaxonomy.active.is_(True))))
    return {
        "taxonomy": [
            {
                "category_key": r.category_key, "name": r.name, "keywords": r.keywords,
                "gst_nature": r.gst_nature, "mcc_hint": r.mcc_hint, "version": r.version,
            }
            for r in rows
        ],
        "count": len(rows),
    }


@router.get("/reference/education")
def education(db: Session = Depends(get_db), language: str = "en"):
    rows = list(db.scalars(select(MerchantEducationContent).where(MerchantEducationContent.active.is_(True))))
    return {
        "topics": [
            {
                "topic_key": r.topic_key,
                "title": (r.title or {}).get(language) or (r.title or {}).get("en"),
                "body": (r.body or {}).get(language) or (r.body or {}).get("en"),
                "links": r.links or [],
            }
            for r in rows
        ]
    }
