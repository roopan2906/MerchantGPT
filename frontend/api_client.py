"""HTTP client for the MerchantGPT backend API (Streamlit server-side calls)."""
from __future__ import annotations

import os
from typing import Any

import httpx

API_BASE_URL = os.getenv("API_BASE_URL", "http://127.0.0.1:8000").rstrip("/")

_TIMEOUT = httpx.Timeout(30.0, connect=5.0)


class ApiError(Exception):
    def __init__(self, message: str, status_code: int | None = None, detail: Any = None):
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.detail = detail


def _client() -> httpx.Client:
    return httpx.Client(base_url=API_BASE_URL, timeout=_TIMEOUT)


def check_connection() -> dict:
    try:
        with _client() as c:
            r = c.get("/health", timeout=3.0)
            if r.status_code == 200:
                return {"connected": True, **r.json()}
    except Exception:  # noqa: BLE001
        pass
    return {"connected": False, "status": "unreachable"}


def _handle(r: httpx.Response) -> Any:
    if r.status_code >= 400:
        try:
            detail = r.json().get("detail", r.text)
        except Exception:  # noqa: BLE001
            detail = r.text
        if isinstance(detail, dict):
            message = detail.get("message") or str(detail)
        else:
            message = str(detail)
        raise ApiError(message, status_code=r.status_code, detail=detail)
    if r.headers.get("content-type", "").startswith("audio/"):
        return r.content
    return r.json() if r.content else None


def get(path: str, params: dict | None = None) -> Any:
    try:
        with _client() as c:
            return _handle(c.get(path, params=params))
    except httpx.HTTPError as exc:
        raise ApiError(f"Cannot reach backend: {exc}", status_code=None) from exc


def post(path: str, json_body: dict | None = None, data: dict | None = None,
         files: dict | None = None) -> Any:
    try:
        with _client() as c:
            if files or data:
                return _handle(c.post(path, data=data, files=files))
            return _handle(c.post(path, json=json_body or {}))
    except httpx.HTTPError as exc:
        raise ApiError(f"Cannot reach backend: {exc}", status_code=None) from exc


def patch(path: str, json_body: dict) -> Any:
    try:
        with _client() as c:
            return _handle(c.patch(path, json=json_body))
    except httpx.HTTPError as exc:
        raise ApiError(f"Cannot reach backend: {exc}", status_code=None) from exc


def delete(path: str, params: dict | None = None) -> Any:
    try:
        with _client() as c:
            return _handle(c.delete(path, params=params))
    except httpx.HTTPError as exc:
        raise ApiError(f"Cannot reach backend: {exc}", status_code=None) from exc


def download(path: str, params: dict | None = None) -> bytes:
    try:
        with _client() as c:
            r = c.get(path, params=params)
            if r.status_code >= 400:
                raise ApiError(f"Download failed ({r.status_code})", r.status_code)
            return r.content
    except httpx.HTTPError as exc:
        raise ApiError(f"Cannot reach backend: {exc}") from exc
