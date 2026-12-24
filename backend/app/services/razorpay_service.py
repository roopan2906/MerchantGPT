"""Razorpay integration layer — TEST MODE / simulation.

Research note: Razorpay's public REST API does NOT expose merchant account
creation or KYC onboarding endpoints for third parties (the dashboard-based
onboarding flow is not available as a public API). Therefore this module:

1. prepares and validates a merchant onboarding payload,
2. simulates submission locally with clearly labelled responses,
3. maps failures to the documented error categories,
4. retries only retryable failures (max 3 attempts, 2s exponential backoff),
5. never exposes secret keys and never claims a real merchant was created.

If an authorised onboarding API becomes available, replace `_simulate`
with the verified real call — the surrounding contract stays the same.
"""
from __future__ import annotations

import secrets
import time
from dataclasses import dataclass, field

import structlog
from tenacity import RetryError, retry, retry_if_exception, stop_after_attempt, wait_exponential

from app.config import get_settings
from app.utils.errors import ErrorCategory
from app.utils.masking import mask_account_number, mask_pan, sanitize_mapping

logger = structlog.get_logger(__name__)

ERROR_CATEGORIES = [
    ErrorCategory.INVALID_BUSINESS_INFO,
    ErrorCategory.MISSING_FIELD,
    ErrorCategory.INVALID_DOCUMENT,
    ErrorCategory.IDENTITY_MISMATCH,
    ErrorCategory.BANK_DETAILS,
    ErrorCategory.AUTH_FAILURE,
    ErrorCategory.RATE_LIMIT,
    ErrorCategory.SERVICE_UNAVAILABLE,
    ErrorCategory.UNKNOWN,
]

RETRYABLE = {ErrorCategory.RATE_LIMIT, ErrorCategory.SERVICE_UNAVAILABLE}

FRIENDLY_SUBMISSION_ERRORS: dict[str, str] = {
    "invalid_business_information": "Some business details look incomplete or inconsistent. Please review your profile and try again.",
    "missing_required_field": "A required field is missing from the form. Fill the highlighted fields and resubmit.",
    "invalid_document": "One of the attached documents failed validation. Replace it with a clearer, valid document.",
    "identity_mismatch": "Names on your documents do not match. Resolve the mismatch in the Mismatch Centre first.",
    "bank_details_issue": "Bank details could not be accepted. Check your account number and IFSC code.",
    "authentication_failure": "Authentication with the payment provider failed. This is a configuration issue — contact support.",
    "rate_limit": "Too many requests were sent. Please wait a few seconds and retry.",
    "service_unavailable": "The payment service is temporarily unavailable. Your progress is saved — please retry.",
    "unknown_error": "An unexpected error occurred. Please retry; if it continues, check the Issue Centre.",
}


class TransientSubmissionError(Exception):
    """Retryable simulated failure (rate limit / service unavailable)."""


class PermanentSubmissionError(Exception):
    """Non-retryable failure (validation / auth / mismatch)."""

    def __init__(self, category: ErrorCategory, message: str):
        super().__init__(message)
        self.category = category
        self.message = message


@dataclass
class SubmissionResult:
    status: str  # succeeded | failed
    mode: str = "test"
    simulated: bool = True
    merchant_reference: str | None = None
    error_category: str | None = None
    error_message: str | None = None
    friendly_message: str | None = None
    attempt_count: int = 1
    response: dict = field(default_factory=dict)

    def as_dict(self) -> dict:
        return {
            "status": self.status,
            "mode": self.mode,
            "simulated": self.simulated,
            "disclaimer": (
                "SIMULATED TEST-MODE result. No real Razorpay merchant account was created "
                "and no real onboarding was submitted."
            ),
            "merchant_reference": self.merchant_reference,
            "error_category": self.error_category,
            "error_message": self.error_message,
            "friendly_message": self.friendly_message,
            "attempt_count": self.attempt_count,
            "response": self.response,
        }


# --------------------------------------------------------------------------- #
# Payload preparation & validation
# --------------------------------------------------------------------------- #
def prepare_payload(form_data: dict, profile: dict) -> dict:
    """Build the merchant onboarding payload from confirmed form data.

    Accepts both BusinessProfile-shaped dicts (flat city/state) and
    MerchantFormData-shaped dicts (nested location dict).
    """
    city = profile.get("city") or (profile.get("location") or {}).get("city")
    state = profile.get("state") or (profile.get("location") or {}).get("state")
    payload = {
        "business": {
            "name": (profile.get("business_name") or "").strip(),
            "legal_name": (profile.get("legal_name") or profile.get("business_name") or "").strip(),
            "category": profile.get("category"),
            "entity_type": profile.get("entity_type"),
            "description": profile.get("description"),
            "location": {
                "city": city,
                "state": state,
            },
            "sales_channel": profile.get("sales_channel"),
            "presence": profile.get("presence"),
        },
        "owner": {
            "name": (form_data.get("pan_holder_name") or "").strip(),
            "pan": (form_data.get("pan_number") or "").strip().upper(),
            "contact_phone": form_data.get("contact_phone"),
            "contact_email": form_data.get("contact_email"),
        },
        "bank": {
            "account_number": (form_data.get("account_number") or "").strip(),
            "ifsc": (form_data.get("ifsc") or "").strip().upper(),
            "bank_name": form_data.get("bank_name"),
            "account_holder_name": form_data.get("account_holder_name"),
        },
        "gst": {
            "gstin": (form_data.get("gstin") or "").strip().upper() or None,
        },
        "mcc_recommendation": (profile.get("mcc_recommendation") or {}).get("recommended"),
        "documents": [d for d in form_data.get("document_references", [])],
        "metadata": {
            "source": "merchantgpt",
            "mode": "test",
            "rule_versions": form_data.get("rule_versions", {}),
        },
    }
    return payload


def validate_payload(payload: dict) -> list[dict]:
    """Deterministic payload validation → list of {category, field, message}."""
    problems: list[dict] = []

    def _req(container: dict, key: str, label: str, category: ErrorCategory):
        val = container.get(key)
        if val is None or (isinstance(val, str) and not val.strip()):
            problems.append({"category": category.value, "field": key, "message": f"{label} is required."})

    biz = payload.get("business", {})
    owner = payload.get("owner", {})
    bank = payload.get("bank", {})

    _req(biz, "name", "Business name", ErrorCategory.MISSING_FIELD)
    _req(biz, "category", "Business category", ErrorCategory.MISSING_FIELD)
    _req(biz, "entity_type", "Entity type", ErrorCategory.MISSING_FIELD)
    _req(biz, "description", "Business description", ErrorCategory.MISSING_FIELD)

    loc = biz.get("location", {})
    if not loc.get("city"):
        problems.append({"category": ErrorCategory.MISSING_FIELD.value, "field": "city", "message": "City is required."})
    if not loc.get("state"):
        problems.append({"category": ErrorCategory.MISSING_FIELD.value, "field": "state", "message": "State is required."})

    _req(owner, "name", "Owner name (PAN holder)", ErrorCategory.MISSING_FIELD)
    _req(owner, "pan", "PAN number", ErrorCategory.MISSING_FIELD)
    if owner.get("pan") and not _is_pan(owner["pan"]):
        problems.append({"category": ErrorCategory.INVALID_BUSINESS_INFO.value, "field": "pan", "message": "PAN format is invalid."})

    _req(bank, "account_number", "Bank account number", ErrorCategory.BANK_DETAILS)
    _req(bank, "ifsc", "IFSC code", ErrorCategory.BANK_DETAILS)
    _req(bank, "account_holder_name", "Account holder name", ErrorCategory.BANK_DETAILS)
    if bank.get("ifsc") and not _is_ifsc(bank["ifsc"]):
        problems.append({"category": ErrorCategory.BANK_DETAILS.value, "field": "ifsc", "message": "IFSC format is invalid."})
    if bank.get("account_number") and not bank["account_number"].isdigit():
        problems.append({"category": ErrorCategory.BANK_DETAILS.value, "field": "account_number", "message": "Account number must be numeric."})

    gstin = (payload.get("gst") or {}).get("gstin")
    if gstin and not _is_gstin(gstin):
        problems.append({"category": ErrorCategory.INVALID_BUSINESS_INFO.value, "field": "gstin", "message": "GSTIN format is invalid."})

    return problems


def _is_pan(v: str) -> bool:
    import re

    return bool(re.fullmatch(r"[A-Z]{5}[0-9]{4}[A-Z]", v.strip().upper()))


def _is_ifsc(v: str) -> bool:
    import re

    return bool(re.fullmatch(r"[A-Z]{4}0[A-Z0-9]{6}", v.strip().upper()))


def _is_gstin(v: str) -> bool:
    import re

    return bool(re.fullmatch(r"[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z]{1}[1-9A-Z]{1}Z[0-9A-Z]{1}", v.strip().upper()))


# --------------------------------------------------------------------------- #
# Submission with bounded retries
# --------------------------------------------------------------------------- #
def _is_retryable(exc: Exception) -> bool:
    return isinstance(exc, TransientSubmissionError)


def _build_retryer(max_attempts: int, backoff: float):
    return retry(
        reraise=False,
        stop=stop_after_attempt(max_attempts),
        wait=wait_exponential(multiplier=backoff, min=backoff, max=backoff * 8),
        retry=retry_if_exception(_is_retryable),
    )


def submit_test(
    payload: dict,
    *,
    transient_failures: int = 0,
    force_error: ErrorCategory | None = None,
) -> SubmissionResult:
    """Simulate a test-mode submission.

    `transient_failures` injects N retryable failures first (used by the demo
    scenario controls and tests). `force_error` injects a permanent failure.
    """
    settings = get_settings()
    problems = validate_payload(payload)

    if force_error is not None:
        permanent = PermanentSubmissionError(force_error, FRIENDLY_SUBMISSION_ERRORS.get(force_error.value, "Submission failed."))
        attempts_box = {"n": 0}
        return _run_with_retries(_always_permanent(permanent, attempts_box), settings, problems)
    elif problems:
        first = problems[0]
        permanent = PermanentSubmissionError(
            ErrorCategory(first["category"]), first["message"]
        )
        return _run_with_retries(lambda: _raise_permanent(permanent), settings, problems)

    box = {"remaining": transient_failures, "attempts": 0}

    def _attempt() -> SubmissionResult:
        box["attempts"] += 1
        if box["remaining"] > 0:
            box["remaining"] -= 1
            raise TransientSubmissionError("simulated rate limit / service unavailability")
        return SubmissionResult(
            status="succeeded",
            merchant_reference=f"sim_mrch_{secrets.token_hex(8)}",
            attempt_count=box["attempts"],
            response={
                "id": f"sim_onb_{secrets.token_hex(6)}",
                "state": "test_mode_acknowledged",
                "created": int(time.time()),
            },
        )

    return _run_with_retries(_attempt, settings, problems, attempts_box=box)


def _raise_permanent(exc: PermanentSubmissionError) -> SubmissionResult:
    raise exc


def _always_permanent(exc: PermanentSubmissionError, box: dict):
    def _fn():
        box["n"] += 1
        raise exc

    return _fn


def _run_with_retries(fn, settings, problems, attempts_box: dict | None = None) -> SubmissionResult:
    max_attempts = settings.max_retries + 1  # 1 initial + up to 3 retries
    retryer = _build_retryer(max_attempts, settings.retry_backoff_seconds)
    attempts = 1
    try:
        result = retryer(fn)()
        if attempts_box:
            result.attempt_count = attempts_box.get("attempts", result.attempt_count)
        else:
            result.attempt_count = attempts
        if result.status == "succeeded" and problems:
            result.response["validation_warnings"] = problems
        return result
    except RetryError as retry_exc:
        last = retry_exc.last_attempt.exception()
        attempts = settings.max_retries + 1
        if isinstance(last, PermanentSubmissionError):
            return SubmissionResult(
                status="failed",
                error_category=last.category.value,
                error_message=last.message,
                friendly_message=FRIENDLY_SUBMISSION_ERRORS.get(last.category.value, last.message),
                attempt_count=attempts,
                response={"problems": problems} if problems else {},
            )
        # exhausted retries on transient errors
        return SubmissionResult(
            status="failed",
            error_category=ErrorCategory.SERVICE_UNAVAILABLE.value,
            error_message="Service unavailable after retries.",
            friendly_message=FRIENDLY_SUBMISSION_ERRORS["service_unavailable"],
            attempt_count=attempts,
            response={"problems": problems, "retries_exhausted": True},
        )
    except PermanentSubmissionError as exc:
        return SubmissionResult(
            status="failed",
            error_category=exc.category.value,
            error_message=exc.message,
            friendly_message=FRIENDLY_SUBMISSION_ERRORS.get(exc.category.value, exc.message),
            attempt_count=attempts,
            response={"problems": problems} if problems else {},
        )


def mask_payload(payload: dict) -> dict:
    """Mask a payload for storage/display/download."""
    masked = sanitize_mapping(payload)
    owner = masked.get("owner", {})
    if isinstance(owner, dict) and owner.get("pan"):
        owner["pan"] = mask_pan(owner["pan"])
    bank = masked.get("bank", {})
    if isinstance(bank, dict) and bank.get("account_number"):
        bank["account_number"] = mask_account_number(bank["account_number"])
    return masked
