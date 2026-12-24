"""Document intelligence models: checklist, uploads, extractions, validations,
name matches, quality and anomaly results, compiled form data."""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import JSON, Boolean, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.models.core import _now, _uuid


class DocumentChecklistItem(Base):
    __tablename__ = "document_checklists"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    session_id: Mapped[str] = mapped_column(
        String(32), ForeignKey("onboarding_sessions.id", ondelete="CASCADE"), index=True
    )
    document_key: Mapped[str] = mapped_column(String(60), index=True)
    document_name: Mapped[str] = mapped_column(String(255))
    status: Mapped[str] = mapped_column(String(30), default="required", index=True)
    # required | not_needed | conditional | optional | pending_confirmation
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    explanation: Mapped[dict] = mapped_column(JSON, default=dict)  # language -> text
    applicable_entity: Mapped[str | None] = mapped_column(String(80), nullable=True)
    validation_requirements: Mapped[list] = mapped_column(JSON, default=list)
    rule_source: Mapped[str | None] = mapped_column(String(255), nullable=True)
    rule_version: Mapped[str | None] = mapped_column(String(40), nullable=True)
    upload_status: Mapped[str] = mapped_column(String(30), default="not_uploaded", index=True)
    # not_uploaded | uploaded | processing | validated | needs_review | rejected
    document_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, onupdate=_now)

    session = relationship("OnboardingSession", back_populates="checklist")
    document = relationship("UploadedDocument", back_populates="checklist_item", uselist=False)


class UploadedDocument(Base):
    __tablename__ = "uploaded_documents"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    session_id: Mapped[str] = mapped_column(
        String(32), ForeignKey("onboarding_sessions.id", ondelete="CASCADE"), index=True
    )
    checklist_id: Mapped[str | None] = mapped_column(
        String(32), ForeignKey("document_checklists.id", ondelete="SET NULL"), nullable=True
    )
    document_key: Mapped[str] = mapped_column(String(60), index=True)
    original_filename: Mapped[str] = mapped_column(String(255))
    stored_path: Mapped[str] = mapped_column(String(512))
    file_type: Mapped[str] = mapped_column(String(20))
    file_size: Mapped[int] = mapped_column(Integer, default=0)
    sha256: Mapped[str] = mapped_column(String(64), default="")
    mime_type: Mapped[str | None] = mapped_column(String(100), nullable=True)
    status: Mapped[str] = mapped_column(String(30), default="uploaded", index=True)
    # uploaded | processing | validated | needs_review | rejected
    replaced_from: Mapped[str | None] = mapped_column(String(32), nullable=True)
    consented_external_ai: Mapped[bool] = mapped_column(Boolean, default=False)
    uploaded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, onupdate=_now)

    session = relationship("OnboardingSession", back_populates="documents")
    checklist_item = relationship("DocumentChecklistItem", back_populates="document")
    extraction = relationship(
        "DocumentExtraction", back_populates="document", uselist=False, cascade="all, delete-orphan"
    )
    quality = relationship(
        "DocumentQualityResult", back_populates="document", uselist=False, cascade="all, delete-orphan"
    )
    anomaly = relationship(
        "DocumentAnomaly", back_populates="document", uselist=False, cascade="all, delete-orphan"
    )
    validations = relationship("DocumentValidation", back_populates="document", cascade="all, delete-orphan")


class DocumentExtraction(Base):
    __tablename__ = "document_extractions"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    document_id: Mapped[str] = mapped_column(
        String(32), ForeignKey("uploaded_documents.id", ondelete="CASCADE"), index=True
    )
    detected_type: Mapped[str | None] = mapped_column(String(60), nullable=True)
    engine: Mapped[str | None] = mapped_column(String(60), nullable=True)  # tesseract | vision | manual
    raw_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    fields: Mapped[dict] = mapped_column(JSON, default=dict)
    confidence: Mapped[float] = mapped_column(Float, default=0.0)
    status: Mapped[str] = mapped_column(String(30), default="pending")  # pending | ok | low_confidence | failed
    errors: Mapped[list] = mapped_column(JSON, default=list)
    warnings: Mapped[list] = mapped_column(JSON, default=list)
    confirmed: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)

    document = relationship("UploadedDocument", back_populates="extraction")


class DocumentValidation(Base):
    __tablename__ = "document_validations"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    document_id: Mapped[str] = mapped_column(
        String(32), ForeignKey("uploaded_documents.id", ondelete="CASCADE"), index=True
    )
    session_id: Mapped[str] = mapped_column(String(32), index=True)
    rule_key: Mapped[str] = mapped_column(String(80))
    rule_version: Mapped[str | None] = mapped_column(String(40), nullable=True)
    status: Mapped[str] = mapped_column(String(20), default="pass", index=True)  # pass | warn | fail
    errors: Mapped[list] = mapped_column(JSON, default=list)
    warnings: Mapped[list] = mapped_column(JSON, default=list)
    friendly: Mapped[dict] = mapped_column(JSON, default=dict)
    severity: Mapped[str] = mapped_column(String(20), default="info")
    issue_type: Mapped[str | None] = mapped_column(String(60), nullable=True)
    resolution_status: Mapped[str] = mapped_column(String(20), default="open", index=True)
    # open | in_review | resolved | dismissed
    resolution_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)

    document = relationship("UploadedDocument", back_populates="validations")


class DocumentNameMatch(Base):
    __tablename__ = "document_name_matches"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    session_id: Mapped[str] = mapped_column(String(32), index=True)
    left_document_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    right_document_id: Mapped[str | None] = mapped_column(String(32), nullable=True)
    left_label: Mapped[str] = mapped_column(String(120), default="")
    right_label: Mapped[str] = mapped_column(String(120), default="")
    left_name: Mapped[str] = mapped_column(String(255), default="")
    right_name: Mapped[str] = mapped_column(String(255), default="")
    left_normalized: Mapped[str] = mapped_column(String(255), default="")
    right_normalized: Mapped[str] = mapped_column(String(255), default="")
    field: Mapped[str] = mapped_column(String(60), default="name")
    score: Mapped[float] = mapped_column(Float, default=0.0)
    status: Mapped[str] = mapped_column(String(30), index=True)  # match | possible_match | mismatch | manual_review
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    suggested_action: Mapped[str | None] = mapped_column(Text, nullable=True)
    resolution_status: Mapped[str] = mapped_column(String(20), default="open", index=True)
    resolution_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)


class DocumentQualityResult(Base):
    __tablename__ = "document_quality_results"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    document_id: Mapped[str] = mapped_column(
        String(32), ForeignKey("uploaded_documents.id", ondelete="CASCADE"), index=True, unique=True
    )
    score: Mapped[float] = mapped_column(Float, default=0.0)
    problems: Mapped[list] = mapped_column(JSON, default=list)
    instructions: Mapped[list] = mapped_column(JSON, default=list)
    metrics: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)

    document = relationship("UploadedDocument", back_populates="quality")


class DocumentAnomaly(Base):
    __tablename__ = "document_anomalies"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    document_id: Mapped[str] = mapped_column(
        String(32), ForeignKey("uploaded_documents.id", ondelete="CASCADE"), index=True, unique=True
    )
    status: Mapped[str] = mapped_column(String(30), default="no_issue")  # no_issue | potential_anomaly | manual_review
    indicators: Mapped[list] = mapped_column(JSON, default=list)
    disclaimer: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)

    document = relationship("UploadedDocument", back_populates="anomaly")


class MerchantFormData(Base):
    __tablename__ = "merchant_form_data"

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=_uuid)
    session_id: Mapped[str] = mapped_column(
        String(32), ForeignKey("onboarding_sessions.id", ondelete="CASCADE"), index=True, unique=True
    )
    data: Mapped[dict] = mapped_column(JSON, default=dict)
    validation: Mapped[dict] = mapped_column(JSON, default=dict)
    status: Mapped[str] = mapped_column(String(30), default="draft", index=True)  # draft | needs_fixes | ready | confirmed
    version: Mapped[int] = mapped_column(Integer, default=1)
    confirmed: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, onupdate=_now)
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
