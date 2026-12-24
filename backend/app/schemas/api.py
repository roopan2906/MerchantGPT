"""Pydantic schemas shared across the API."""
from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


# ---------------------------------------------------------------- sessions
class SessionCreateRequest(BaseModel):
    language: str = Field(default="en", description="Preferred language code")
    merchant_label: str | None = Field(default=None, max_length=120)
    meta: dict[str, Any] = Field(default_factory=dict)


class SessionPatchRequest(BaseModel):
    language: str | None = None
    language_manual: bool | None = None
    stage: str | None = None
    status: str | None = None
    meta: dict[str, Any] | None = None


class SessionResponse(BaseModel):
    id: str
    language: str
    stage: str
    status: str
    conversation_state: dict
    created_at: datetime | None = None
    last_activity: datetime | None = None


# ---------------------------------------------------------------- chat
class ChatRequest(BaseModel):
    session_id: str
    message: str = Field(min_length=1, max_length=4000)
    language: str | None = None  # per-message manual override


class ChatResponse(BaseModel):
    reply: str
    language: str
    language_name: str
    stage: str
    meta: dict
    profile: dict


class LanguageDetectRequest(BaseModel):
    text: str = Field(min_length=1, max_length=2000)


# ---------------------------------------------------------------- business
class BusinessClassifyRequest(BaseModel):
    text: str = Field(min_length=1, max_length=4000)
    language: str | None = None


class BusinessPatchRequest(BaseModel):
    business_name: str | None = None
    legal_name: str | None = None
    category: str | None = None
    entity_type: str | None = None
    city: str | None = None
    state: str | None = None
    monthly_revenue: float | None = None
    annual_revenue: float | None = None
    description: str | None = None
    sales_channel: str | None = None
    presence: str | None = None
    contact_phone: str | None = None
    contact_email: str | None = None
    confirmed: bool | None = None


# ---------------------------------------------------------------- documents
class DocumentUploadResponse(BaseModel):
    document_id: str
    checklist_id: str | None
    document_key: str
    status: str
    message: str


class DocumentProcessRequest(BaseModel):
    consent_external_ai: bool = False
    language: str | None = None


class DocumentConfirmRequest(BaseModel):
    fields: dict[str, Any] = Field(default_factory=dict)
    confirmed: bool = True


class ChecklistResponse(BaseModel):
    session_id: str
    items: list[dict]
    summary: dict


# ---------------------------------------------------------------- validation
class NameMatchRequest(BaseModel):
    left_name: str = Field(min_length=1, max_length=255)
    right_name: str = Field(min_length=1, max_length=255)
    field: str = "name"


class ResolutionRequest(BaseModel):
    resolution_status: str = Field(pattern="^(open|in_review|resolved|dismissed)$")
    note: str | None = Field(default=None, max_length=1000)


class ReadinessResponse(BaseModel):
    overall: float
    categories: dict
    completed_requirements: list
    outstanding_issues: list
    next_action: str
    disclaimer: str


# ---------------------------------------------------------------- onboarding
class ReviewRequest(BaseModel):
    notes: str | None = Field(default=None, max_length=2000)


class ConfirmRequest(BaseModel):
    confirmed: bool
    merchant_note: str | None = Field(default=None, max_length=2000)


# ---------------------------------------------------------------- submission
class SubmissionRequest(BaseModel):
    session_id: str
    force_error: str | None = Field(default=None, description="Demo: inject a specific error category")
    transient_failures: int = Field(default=0, ge=0, le=3, description="Demo: inject N retryable failures")


# ---------------------------------------------------------------- reports
class ReportRequest(BaseModel):
    session_id: str
    format: str = Field(default="json", pattern="^(json|txt|pdf)$")
    include_sensitive: bool = False
    confirm_detailed_export: bool = False


# ---------------------------------------------------------------- rules
class RulePatchRequest(BaseModel):
    active: bool | None = None
    config: dict[str, Any] | None = None
    description: str | None = None


class RuleCreateRequest(BaseModel):
    rule_key: str = Field(min_length=3, max_length=120)
    rule_type: str = Field(min_length=3, max_length=60)
    version: str = "1.0.0"
    description: str | None = None
    source: str | None = None
    config: dict[str, Any] = Field(default_factory=dict)
    active: bool = True


# ---------------------------------------------------------------- generic
class OkResponse(BaseModel):
    status: str = "ok"
    detail: dict[str, Any] = Field(default_factory=dict)
