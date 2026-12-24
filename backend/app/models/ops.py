"""Operational models: submissions, audit, errors, notifications, reports,
and versioned reference/rule tables."""
from __future__ import annotations

from datetime import date, datetime, timezone

from sqlalchemy import JSON, Boolean, Date, DateTime, Float, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base
from app.models.core import _now, _uuid


class SubmissionAttempt(Base):
    __tablename__ = "submission_attempts"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    session_id: Mapped[str] = mapped_column(String(32), index=True)
    form_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    mode: Mapped[str] = mapped_column(String(20), default="test")  # test | live (live never enabled without authorised API)
    payload: Mapped[dict] = mapped_column(JSON, default=dict)
    status: Mapped[str] = mapped_column(String(30), index=True)  # submitted | succeeded | failed
    error_category: Mapped[str | None] = mapped_column(String(60), nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    response: Mapped[dict] = mapped_column(JSON, default=dict)
    attempt_count: Mapped[int] = mapped_column(Integer, default=1)
    retryable: Mapped[bool] = mapped_column(Boolean, default=False)
    simulated: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class AuditEvent(Base):
    __tablename__ = "audit_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, index=True)
    session_id: Mapped[str | None] = mapped_column(String(32), index=True, nullable=True)
    agent: Mapped[str] = mapped_column(String(80), default="system")
    action: Mapped[str] = mapped_column(String(120), index=True)
    input_ref: Mapped[str | None] = mapped_column(String(255), nullable=True)
    output_summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    method: Mapped[str | None] = mapped_column(String(60), nullable=True)
    confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    status: Mapped[str] = mapped_column(String(20), default="ok")
    error_category: Mapped[str | None] = mapped_column(String(60), nullable=True)


class ErrorEvent(Base):
    __tablename__ = "error_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, index=True)
    session_id: Mapped[str | None] = mapped_column(String(32), index=True, nullable=True)
    category: Mapped[str] = mapped_column(String(60), index=True)
    agent: Mapped[str | None] = mapped_column(String(80), nullable=True)
    message: Mapped[str] = mapped_column(Text, default="")  # safe for display
    technical: Mapped[str | None] = mapped_column(Text, nullable=True)  # safe for display
    suggested_fix: Mapped[str | None] = mapped_column(Text, nullable=True)
    resolution_status: Mapped[str] = mapped_column(String(20), default="open", index=True)
    meta: Mapped[dict] = mapped_column(JSON, default=dict)


class NotificationEvent(Base):
    __tablename__ = "notification_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    session_id: Mapped[str | None] = mapped_column(String(32), index=True, nullable=True)
    level: Mapped[str] = mapped_column(String(20), default="info")  # info | success | warning | error
    title: Mapped[str] = mapped_column(String(255))
    body: Mapped[str | None] = mapped_column(Text, nullable=True)
    read: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class OnboardingReport(Base):
    __tablename__ = "onboarding_reports"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    session_id: Mapped[str] = mapped_column(String(32), index=True)
    format: Mapped[str] = mapped_column(String(10))  # json | txt | pdf
    path: Mapped[str | None] = mapped_column(String(512), nullable=True)
    summary: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class BusinessTaxonomy(Base):
    __tablename__ = "business_taxonomy"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    category_key: Mapped[str] = mapped_column(String(120), unique=True, index=True)
    name: Mapped[dict] = mapped_column(JSON, default=dict)  # language -> display name
    subcategories: Mapped[list] = mapped_column(JSON, default=list)
    keywords: Mapped[dict] = mapped_column(JSON, default=dict)  # language -> [keywords]
    synonyms: Mapped[list] = mapped_column(JSON, default=list)
    entity_hints: Mapped[list] = mapped_column(JSON, default=list)
    gst_nature: Mapped[str | None] = mapped_column(String(20), nullable=True)  # goods | services | both
    mcc_hint: Mapped[str | None] = mapped_column(String(10), nullable=True)
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    version: Mapped[str] = mapped_column(String(20), default="1.0.0")
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, onupdate=_now)


class OnboardingRule(Base):
    __tablename__ = "onboarding_rules"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    rule_key: Mapped[str] = mapped_column(String(120), unique=True, index=True)
    rule_type: Mapped[str] = mapped_column(String(60), index=True)
    # document_requirement | gst_guidance | mcc_mapping | validation_pattern |
    # name_matching | error_explanation | freshness
    version: Mapped[str] = mapped_column(String(40), default="1.0.0")
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    source: Mapped[str | None] = mapped_column(String(255), nullable=True)
    effective_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    last_updated: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, onupdate=_now)
    active: Mapped[bool] = mapped_column(Boolean, default=True, index=True)
    config: Mapped[dict] = mapped_column(JSON, default=dict)


class MerchantEducationContent(Base):
    __tablename__ = "merchant_education_content"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    topic_key: Mapped[str] = mapped_column(String(80), unique=True, index=True)
    title: Mapped[dict] = mapped_column(JSON, default=dict)  # language -> title
    body: Mapped[dict] = mapped_column(JSON, default=dict)  # language -> explanation
    links: Mapped[list] = mapped_column(JSON, default=list)
    active: Mapped[bool] = mapped_column(Boolean, default=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, onupdate=_now)
