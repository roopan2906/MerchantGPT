"""Secure file handling for uploaded identity/business documents.

- randomised on-disk filenames (original names never used for paths)
- path-traversal protection
- extension + MIME sniffing and size limits
"""
from __future__ import annotations

import hashlib
import io
import mimetypes
import secrets
from pathlib import Path

from app.config import get_settings
from app.utils.errors import AppError, ErrorCategory

ALLOWED_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp", ".pdf"}
ALLOWED_MIME_PREFIXES = ("image/", "application/pdf")

# Basic magic-number signatures for the formats we accept
_SIGNATURES = {
    b"\xff\xd8\xff": ".jpg",
    b"\x89PNG\r\n\x1a\n": ".png",
    b"RIFF": ".webp",  # followed by 'WEBP' at offset 8
    b"%PDF": ".pdf",
}


def validate_upload(filename: str, content: bytes) -> str:
    """Validate type/size; return the normalised extension."""
    settings = get_settings()

    if not filename or "." not in filename:
        raise AppError(
            "File must have an extension.",
            status_code=400,
            category=ErrorCategory.INVALID_DOCUMENT,
            suggested_fix="Upload a PNG, JPG, WEBP or PDF file.",
        )
    ext = Path(filename).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise AppError(
            f"Unsupported file type: {ext}",
            status_code=400,
            category=ErrorCategory.INVALID_DOCUMENT,
            suggested_fix="Allowed types: PNG, JPG, WEBP, PDF.",
        )
    if len(content) > settings.upload_max_bytes:
        raise AppError(
            "File exceeds the maximum allowed size.",
            status_code=413,
            category=ErrorCategory.INVALID_DOCUMENT,
            suggested_fix=f"Keep the file under {settings.max_upload_size_mb} MB.",
        )
    if not content:
        raise AppError(
            "Empty file.",
            status_code=400,
            category=ErrorCategory.INVALID_DOCUMENT,
            suggested_fix="Re-scan or re-photograph the document and upload again.",
        )

    # Magic-number sniffing — extension alone is not trusted
    recognised = False
    for sig, sig_ext in _SIGNATURES.items():
        if content.startswith(sig):
            if sig == b"RIFF" and content[8:12] != b"WEBP":
                continue
            recognised = True
            if sig_ext != ext and not (sig_ext == ".jpg" and ext == ".jpeg"):
                raise AppError(
                    "File content does not match its extension.",
                    status_code=400,
                    category=ErrorCategory.INVALID_DOCUMENT,
                    suggested_fix="Re-export the file with the correct format and upload again.",
                )
            break
    if not recognised:
        # Never trust the extension-derived MIME: a junk file named ".png"
        # would otherwise pass. Content must match a supported signature.
        raise AppError(
            "File content does not match any supported format.",
            status_code=400,
            category=ErrorCategory.INVALID_DOCUMENT,
            suggested_fix="Upload a clear PNG, JPG, WEBP or PDF file.",
        )
    return ext


def store_upload(session_id: str, document_id: str, ext: str, content: bytes) -> tuple[str, str, str]:
    """Persist bytes under a randomised path. Returns (relative_path, sha256, mime)."""
    settings = get_settings()
    # Randomised filename: session/document prefix + entropy; no user input in path
    safe_session = "".join(c for c in session_id if c.isalnum())[:32] or "session"
    safe_doc = "".join(c for c in document_id if c.isalnum())[:32] or "doc"
    random_name = secrets.token_hex(16)
    folder = settings.uploads_dir / safe_session
    folder.mkdir(parents=True, exist_ok=True)

    target = (folder / f"{safe_doc}_{random_name}{ext}").resolve()
    # Path-traversal guard: resolved path must stay inside the uploads root
    if not str(target).startswith(str(settings.uploads_dir.resolve())):
        raise AppError(
            "Invalid storage path.",
            status_code=400,
            category=ErrorCategory.INVALID_DOCUMENT,
        )
    target.write_bytes(content)
    digest = hashlib.sha256(content).hexdigest()
    rel = str(target.relative_to(settings.uploads_dir))
    mime = mimetypes.guess_type(target.name)[0] or "application/octet-stream"
    return rel, digest, mime


def resolve_stored_path(relative_path: str) -> Path:
    """Resolve a stored relative path, guaranteeing it stays inside uploads/."""
    settings = get_settings()
    target = (settings.uploads_dir / relative_path).resolve()
    if not str(target).startswith(str(settings.uploads_dir.resolve())):
        raise AppError(
            "Invalid document path.",
            status_code=400,
            category=ErrorCategory.INVALID_DOCUMENT,
        )
    return target


def delete_stored(relative_path: str) -> None:
    try:
        resolve_stored_path(relative_path).unlink(missing_ok=True)
    except AppError:
        raise
    except OSError:
        pass


def read_stored(relative_path: str) -> bytes:
    path = resolve_stored_path(relative_path)
    if not path.is_file():
        raise AppError(
            "Stored document file is missing.",
            status_code=404,
            category=ErrorCategory.INVALID_DOCUMENT,
            suggested_fix="Upload the document again.",
        )
    return path.read_bytes()


def sha256_of(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def to_image_bytes(content: bytes, ext: str) -> io.BytesIO:
    """Utility for tests / OCR preprocessing."""
    return io.BytesIO(content)
