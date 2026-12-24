"""MerchantGPT FastAPI application entrypoint.

Run:  uvicorn app.main:app --host 0.0.0.0 --port 8000
"""
from __future__ import annotations

from contextlib import asynccontextmanager

import structlog
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app import __version__
from app.config import get_settings
from app.utils.errors import AppError

structlog.configure(processors=[
    structlog.processors.add_log_level,
    structlog.processors.TimeStamper(fmt="iso"),
    structlog.processors.JSONRenderer(),
])

logger = structlog.get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    from app.database import init_db

    init_db(seed=True)
    settings = get_settings()
    logger.info(
        "merchantgpt_started",
        env=settings.app_env,
        test_mode=settings.is_test_mode,
        ocr_enabled=settings.enable_ocr,
        external_ai=settings.openai_configured,
    )
    yield


app = FastAPI(
    title="MerchantGPT API",
    description=(
        "AI-powered multilingual merchant onboarding assistant. "
        "All payment submissions run in TEST MODE (simulated)."
    ),
    version=__version__,
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # local demo; tighten for production deployment
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(AppError)
async def app_error_handler(_request: Request, exc: AppError):
    return JSONResponse(
        status_code=exc.status_code,
        content={
            "detail": {
                "message": exc.message,
                "category": exc.category.value,
                "suggested_fix": exc.suggested_fix,
                "extra": exc.detail,
            }
        },
    )


@app.exception_handler(Exception)
async def unhandled_error_handler(request: Request, exc: Exception):
    logger.exception("unhandled_error", path=str(request.url.path), error=str(exc)[:500])
    return JSONResponse(
        status_code=500,
        content={"detail": {"message": "Unexpected server error.", "category": "unknown_error"}},
    )


@app.get("/health")
def health():
    settings = get_settings()
    from app.services.ocr_service import tesseract_available

    return {
        "status": "ok",
        "app": settings.app_name,
        "version": __version__,
        "test_mode": settings.is_test_mode,
        "ocr_available": tesseract_available(),
        "external_ai_enabled": settings.openai_configured,
        "voice_enabled": settings.enable_voice,
    }


@app.get("/")
def root():
    return {
        "name": "MerchantGPT",
        "tagline": "Simplifying Merchant Onboarding, One Conversation at a Time.",
        "docs": "/docs",
        "health": "/health",
    }


# --------------------------------------------------------------------------- #
# Routers
# ---------------------------------------------------------------------------
from app.api import (  # noqa: E402
    audit,
    business,
    chat,
    dashboard,
    documents,
    issues,
    onboarding,
    reports,
    rules,
    sessions,
    submission,
    validation,
    voice,
)

app.include_router(sessions.router)
app.include_router(chat.router)
app.include_router(voice.router)
app.include_router(business.router)
app.include_router(documents.router)
app.include_router(validation.router)
app.include_router(onboarding.router)
app.include_router(submission.router)
app.include_router(dashboard.router)
app.include_router(audit.router)
app.include_router(reports.router)
app.include_router(rules.router)
app.include_router(issues.router)
