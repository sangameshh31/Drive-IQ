from __future__ import annotations

import os
from typing import Any

import requests

try:
    import streamlit as st
except Exception:  # allows non-Streamlit imports (tests/scripts)
    st = None


def _resolve_api_base() -> str:
    # Priority: env var > Streamlit secrets > local default.
    env = os.environ.get("DRIVEIQ_API_BASE")
    if env:
        return env
    if st is not None:
        try:
            secret = st.secrets.get("DRIVEIQ_API_BASE")  # type: ignore[attr-defined]
            if secret:
                return str(secret)
        except Exception:
            pass
    return "http://127.0.0.1:8000"


DEFAULT_API_BASE = _resolve_api_base()


class APIError(RuntimeError):
    pass


def _url(path: str) -> str:
    base = DEFAULT_API_BASE.rstrip("/")
    path = path if path.startswith("/") else "/" + path
    return base + path


def get(path: str, **kwargs) -> dict[str, Any]:
    try:
        r = requests.get(_url(path), timeout=kwargs.pop("timeout", 30), **kwargs)
    except Exception as e:
        raise APIError(f"Could not reach DriveIQ API at {DEFAULT_API_BASE}. Is the backend running? ({e})")
    return _handle(r)


def post(path: str, **kwargs) -> dict[str, Any]:
    try:
        r = requests.post(_url(path), timeout=kwargs.pop("timeout", 120), **kwargs)
    except Exception as e:
        raise APIError(f"Could not reach DriveIQ API at {DEFAULT_API_BASE}. Is the backend running? ({e})")
    return _handle(r)


def delete(path: str, **kwargs) -> dict[str, Any]:
    try:
        r = requests.delete(_url(path), timeout=kwargs.pop("timeout", 30), **kwargs)
    except Exception as e:
        raise APIError(f"Could not reach DriveIQ API at {DEFAULT_API_BASE}. Is the backend running? ({e})")
    return _handle(r)


def _handle(r: requests.Response) -> dict[str, Any]:
    content_type = r.headers.get("content-type", "")
    data: dict[str, Any]
    if "application/json" in content_type:
        try:
            data = r.json()
        except Exception:
            data = {"raw": r.text}
    else:
        data = {"raw": r.text}

    if r.status_code >= 400:
        detail = data.get("detail") if isinstance(data, dict) else None
        raise APIError(detail or f"API error {r.status_code}: {r.text[:500]}")
    if isinstance(data, dict):
        return data
    return {"data": data}
