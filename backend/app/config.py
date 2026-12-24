"""Centralised, environment-driven configuration for MerchantGPT.

All secrets come from environment variables / `.env`. Nothing sensitive is ever
hard-coded, and the settings object is the single source of truth used by the
API, agents and services.
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

from dotenv import load_dotenv

# backend/ directory (this file lives at backend/app/config.py)
BASE_DIR = Path(__file__).resolve().parents[1]
load_dotenv(BASE_DIR / ".env")


def _env(name: str, default: str = "") -> str:
    return os.getenv(name, default)


def _env_bool(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def _env_int(name: str, default: int) -> int:
    raw = os.getenv(name)
    try:
        return int(raw) if raw else default
    except ValueError:
        return default


@dataclass
class Settings:
    # Application
    app_env: str = field(default_factory=lambda: _env("APP_ENV", "development"))
    app_name: str = field(default_factory=lambda: _env("APP_NAME", "MerchantGPT"))
    session_secret: str = field(default_factory=lambda: _env("SESSION_SECRET", "dev-only-secret"))

    # Database
    database_url: str = field(default_factory=lambda: _env("DATABASE_URL", "sqlite:///./data/merchantgpt.db"))

    # AI providers (optional — everything degrades gracefully without them)
    openai_api_key: str = field(default_factory=lambda: _env("OPENAI_API_KEY", ""))
    openai_model: str = field(default_factory=lambda: _env("OPENAI_MODEL", "gpt-4o-mini"))
    enable_external_ai: bool = field(default_factory=lambda: _env_bool("ENABLE_EXTERNAL_AI", False))

    # Voice / OCR
    whisper_model: str = field(default_factory=lambda: _env("WHISPER_MODEL", "base"))
    tesseract_cmd: str = field(default_factory=lambda: _env("TESSERACT_CMD", ""))
    enable_voice: bool = field(default_factory=lambda: _env_bool("ENABLE_VOICE", True))
    enable_ocr: bool = field(default_factory=lambda: _env_bool("ENABLE_OCR", True))

    # Payments (test mode only)
    razorpay_key_id: str = field(default_factory=lambda: _env("RAZORPAY_KEY_ID", ""))
    razorpay_key_secret: str = field(default_factory=lambda: _env("RAZORPAY_KEY_SECRET", ""))
    razorpay_mode: str = field(default_factory=lambda: _env("RAZORPAY_MODE", "test"))

    # Storage
    upload_directory: str = field(default_factory=lambda: _env("UPLOAD_DIRECTORY", "./uploads"))
    max_upload_size_mb: int = field(default_factory=lambda: _env_int("MAX_UPLOAD_SIZE_MB", 10))
    document_retention_days: int = field(default_factory=lambda: _env_int("DOCUMENT_RETENTION_DAYS", 30))

    # Translation
    translation_provider: str = field(default_factory=lambda: _env("TRANSLATION_PROVIDER", ""))
    translation_api_key: str = field(default_factory=lambda: _env("TRANSLATION_API_KEY", ""))

    # Retry policy for outbound integrations
    max_retries: int = 3
    retry_backoff_seconds: float = 2.0

    # ------------------------------------------------------------------ paths
    @property
    def data_dir(self) -> Path:
        path = BASE_DIR / "data"
        path.mkdir(parents=True, exist_ok=True)
        return path

    @property
    def uploads_dir(self) -> Path:
        raw = Path(self.upload_directory)
        path = raw if raw.is_absolute() else (BASE_DIR / raw)
        path.mkdir(parents=True, exist_ok=True)
        return path

    @property
    def reports_dir(self) -> Path:
        path = BASE_DIR / "reports"
        path.mkdir(parents=True, exist_ok=True)
        return path

    @property
    def audit_log_path(self) -> Path:
        return self.data_dir / "audit_log.jsonl"

    @property
    def resolved_database_url(self) -> str:
        """Resolve relative sqlite URLs against the backend directory."""
        url = self.database_url
        if url.startswith("sqlite:///") and not url.startswith("sqlite:////"):
            rel = url[len("sqlite:///"):]
            if rel != ":memory:" and not rel.startswith("/"):
                abs_path = (BASE_DIR / rel).resolve()
                abs_path.parent.mkdir(parents=True, exist_ok=True)
                return f"sqlite:///{abs_path}"
        return url

    @property
    def upload_max_bytes(self) -> int:
        return self.max_upload_size_mb * 1024 * 1024

    # --------------------------------------------------------------- helpers
    @property
    def openai_configured(self) -> bool:
        return bool(self.openai_api_key) and self.enable_external_ai

    @property
    def is_test_mode(self) -> bool:
        """Merchant submission is always simulated unless an authorised,
        verified onboarding API is genuinely integrated."""
        return True


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
