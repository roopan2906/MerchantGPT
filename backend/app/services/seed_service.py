"""Idempotent seeding of reference data: taxonomy, versioned rules, education."""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.data.rules_data import (
    DOC_RULES,
    EDUCATION_TOPICS,
    GST_GUIDANCE_CONFIG,
    MCC_CATALOG,
    NAME_MATCH_CONFIG,
    RULE_SOURCE,
    RULE_VERSION,
    VALIDATION_PATTERNS,
)
from app.data.taxonomy import TAXONOMY
from app.models import BusinessTaxonomy, MerchantEducationContent, OnboardingRule
from app.services.mcc_service import DEFAULT_CATEGORY_MCC


def seed_reference_data(db: Session) -> None:
    _seed_taxonomy(db)
    _seed_document_rules(db)
    _seed_gst_rule(db)
    _seed_mcc_rule(db)
    _seed_validation_patterns(db)
    _seed_name_matching_rule(db)
    _seed_freshness_rules(db)
    _seed_education(db)
    db.commit()


def _seed_taxonomy(db: Session) -> None:
    existing = {row.category_key for row in db.scalars(select(BusinessTaxonomy))}
    for item in TAXONOMY:
        if item["key"] in existing:
            continue
        db.add(BusinessTaxonomy(
            category_key=item["key"],
            name=item.get("name", {}),
            subcategories=item.get("subcategories", []),
            keywords=item.get("keywords", {}),
            synonyms=item.get("synonyms", []),
            entity_hints=item.get("entity_hints", []),
            gst_nature=item.get("gst_nature"),
            mcc_hint=item.get("mcc"),
            active=True,
            version=RULE_VERSION,
        ))


def _seed_document_rules(db: Session) -> None:
    existing = {row.rule_key for row in db.scalars(select(OnboardingRule))}
    now = datetime.now(timezone.utc)
    for rule in DOC_RULES:
        if rule["rule_key"] in existing:
            continue
        db.add(OnboardingRule(
            rule_key=rule["rule_key"],
            rule_type="document_requirement",
            version=RULE_VERSION,
            description=rule["reason"],
            source=RULE_SOURCE,
            effective_date=None,
            last_updated=now,
            active=True,
            config=rule,
        ))


def _seed_gst_rule(db: Session) -> None:
    exists = db.scalars(select(OnboardingRule).where(OnboardingRule.rule_key == "gst_guidance")).first()
    if exists:
        return
    db.add(OnboardingRule(
        rule_key="gst_guidance",
        rule_type="gst_guidance",
        version=GST_GUIDANCE_CONFIG["version"],
        description="Indicative GST turnover threshold guidance with mandatory professional-confirmation disclaimer.",
        source=GST_GUIDANCE_CONFIG["source"],
        last_updated=datetime.now(timezone.utc),
        active=True,
        config=GST_GUIDANCE_CONFIG,
    ))


def _seed_mcc_rule(db: Session) -> None:
    exists = db.scalars(select(OnboardingRule).where(OnboardingRule.rule_key == "mcc_mapping")).first()
    if exists:
        return
    db.add(OnboardingRule(
        rule_key="mcc_mapping",
        rule_type="mcc_mapping",
        version="mcc-mapping-1.0.0",
        description="Category → recommended MCC candidate (manual review required; never an official assignment).",
        source=RULE_SOURCE,
        last_updated=datetime.now(timezone.utc),
        active=True,
        config={"category_to_mcc": DEFAULT_CATEGORY_MCC, "catalog": MCC_CATALOG},
    ))


def _seed_validation_patterns(db: Session) -> None:
    existing = {row.rule_key for row in db.scalars(select(OnboardingRule))}
    for key, cfg in VALIDATION_PATTERNS.items():
        rule_key = f"validation_{key}"
        if rule_key in existing:
            continue
        db.add(OnboardingRule(
            rule_key=rule_key,
            rule_type="validation_pattern",
            version=cfg["version"],
            description=cfg["description"],
            source=RULE_SOURCE,
            last_updated=datetime.now(timezone.utc),
            active=True,
            config=cfg,
        ))


def _seed_name_matching_rule(db: Session) -> None:
    exists = db.scalars(select(OnboardingRule).where(OnboardingRule.rule_key == "name_matching_thresholds")).first()
    if exists:
        return
    db.add(OnboardingRule(
        rule_key="name_matching_thresholds",
        rule_type="name_matching",
        version=NAME_MATCH_CONFIG["version"],
        description="Thresholds and weights for cross-document name comparison.",
        source=RULE_SOURCE,
        last_updated=datetime.now(timezone.utc),
        active=True,
        config=NAME_MATCH_CONFIG,
    ))


def _seed_freshness_rules(db: Session) -> None:
    existing = {row.rule_key for row in db.scalars(select(OnboardingRule))}
    for rule in DOC_RULES:
        freshness = rule.get("freshness")
        if not freshness:
            continue
        rule_key = f"freshness_{rule['document_key']}"
        if rule_key in existing:
            continue
        db.add(OnboardingRule(
            rule_key=rule_key,
            rule_type="freshness",
            version=RULE_VERSION,
            description=f"Expiry/freshness expectations for {rule['document_key']}.",
            source=RULE_SOURCE,
            last_updated=datetime.now(timezone.utc),
            active=True,
            config=freshness,
        ))


def _seed_education(db: Session) -> None:
    existing = {row.topic_key for row in db.scalars(select(MerchantEducationContent))}
    for topic in EDUCATION_TOPICS:
        if topic["topic_key"] in existing:
            continue
        db.add(MerchantEducationContent(
            topic_key=topic["topic_key"],
            title=topic.get("title", {}),
            body=topic.get("body", {}),
            links=topic.get("links", []),
            active=True,
        ))
