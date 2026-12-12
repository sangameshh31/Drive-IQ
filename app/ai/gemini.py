from __future__ import annotations

import logging
import os
import time
from dataclasses import dataclass
from threading import Lock
from typing import Any

from app.config import get_settings
from app.database.db import log_event

logger = logging.getLogger("driveiq.gemini")

# Model selected after probing accessible models that support generateContent.
DEFAULT_GEMINI_MODEL = "gemini-flash-latest"
FALLBACK_MODELS = [
    "gemini-flash-latest",
    "gemini-2.5-flash",
    "gemini-2.5-pro",
    "gemini-pro-latest",
]


@dataclass
class GeminiResponse:
    text: str
    latency_ms: int
    model: str
    used_demo: bool
    error: str | None = None
    error_code: str | None = None
    error_status: int | None = None
    usage: dict[str, Any] | None = None


def _extract_error_details(exc: Exception) -> tuple[str | None, int | None, str]:
    """Return (error_code, status, safe_message) without exposing credentials."""
    code = None
    status = None
    msg = str(exc) or type(exc).__name__

    # google.genai errors usually expose .code/.status/.message
    raw_code = getattr(exc, "code", None)
    if isinstance(raw_code, int):
        status = raw_code
    raw_status = getattr(exc, "status", None)
    if isinstance(raw_status, str):
        code = raw_status
    raw_message = getattr(exc, "message", None)
    if isinstance(raw_message, str) and raw_message.strip():
        msg = raw_message

    # Some SDK versions put details in .args[0] dict
    if (status is None or code is None) and exc.args:
        first = exc.args[0]
        if isinstance(first, dict):
            err = first.get("error") if isinstance(first.get("error"), dict) else first
            if isinstance(err, dict):
                if status is None and isinstance(err.get("code"), int):
                    status = err["code"]
                if code is None and isinstance(err.get("status"), str):
                    code = err["status"]
                if isinstance(err.get("message"), str):
                    msg = err["message"]

    # Normalize common cases
    name = type(exc).__name__
    low = msg.lower()
    if status is None:
        if "401" in low or "unauth" in low or ("api key" in low and "invalid" in low):
            status = 401
        elif "403" in low or "permission" in low:
            status = 403
        elif "404" in low or "not found" in low:
            status = 404
        elif "429" in low or "quota" in low or "rate" in low:
            status = 429
        elif "400" in low:
            status = 400
    if code is None:
        code = {
            400: "INVALID_ARGUMENT",
            401: "UNAUTHENTICATED",
            403: "PERMISSION_DENIED",
            404: "NOT_FOUND",
            429: "RESOURCE_EXHAUSTED",
        }.get(status)

    safe = f"{name}: {msg}".strip()
    # never include key-like values
    for env_name in ("GEMINI_API_KEY", "GOOGLE_API_KEY"):
        val = os.environ.get(env_name)
        if val and len(val) > 8 and val in safe:
            safe = safe.replace(val, f"[{env_name}_REDACTED]")
    return code, status, safe[:800]


def _classify(status: int | None, code: str | None, safe_msg: str) -> str:
    if status == 401 or code in {"UNAUTHENTICATED"}:
        return "authentication"
    if status == 403 or code in {"PERMISSION_DENIED"}:
        return "permission"
    if status == 404 or code in {"NOT_FOUND"}:
        return "model_or_endpoint"
    if status == 429 or code in {"RESOURCE_EXHAUSTED"}:
        return "quota_or_rate_limit"
    if status == 400 or code in {"INVALID_ARGUMENT"}:
        return "invalid_request"
    low = safe_msg.lower()
    if any(k in low for k in ["timeout", "timed out", "dns", "connection", "network", "unreachable", "ssl", "proxy"]):
        return "network"
    return "unknown"


def _friendly_message(category: str, *, model: str, safe_msg: str) -> str:
    if category == "authentication":
        return (
            "Gemini rejected the API key (authentication failed). "
            "Check that GEMINI_API_KEY is a valid Google AI Studio key, has no extra spaces/quotes, "
            "and restart the backend. Details: " + safe_msg
        )
    if category == "permission":
        return (
            "Gemini denied access (permission/project issue). "
            "The key may not have access to the Gemini API or the selected model. "
            "Check API restrictions and project access in Google AI Studio. Details: " + safe_msg
        )
    if category == "model_or_endpoint":
        return (
            f"Gemini model/endpoint not available for '{model}'. "
            "The configured model may be unavailable for this API key or SDK. "
            "Set GEMINI_MODEL to an available model (see scripts/test_gemini.py) and restart. Details: " + safe_msg
        )
    if category == "quota_or_rate_limit":
        return (
            "Gemini quota or rate limit reached. Wait and try again, or check quota/billing in Google AI Studio. "
            "Details: " + safe_msg
        )
    if category == "invalid_request":
        return (
            "Gemini rejected the request as invalid. Check model name and request configuration. "
            "Details: " + safe_msg
        )
    if category == "network":
        return (
            "DriveIQ could not reach Gemini due to a network/DNS/timeout issue. "
            "Check internet access, proxy/firewall settings, and try again. Details: " + safe_msg
        )
    return "DriveIQ could not get a response from Gemini. Details: " + safe_msg


_client_lock = Lock()
_shared_client = None
_shared_key: str | None = None
_model_lock = Lock()
_resolved_model: str | None = None


def reset_client_cache() -> None:
    """Clear cached SDK client/model (used after config reload)."""
    global _shared_client, _shared_key, _resolved_model
    with _client_lock:
        _shared_client = None
        _shared_key = None
    with _model_lock:
        _resolved_model = None


def _get_client(api_key: str):
    global _shared_client, _shared_key
    with _client_lock:
        if _shared_client is not None and _shared_key == api_key:
            return _shared_client
        from google import genai  # type: ignore

        # Pass key explicitly (do not rely on ambient env precedence).
        _shared_client = genai.Client(api_key=api_key)
        _shared_key = api_key
        return _shared_client


def _list_generate_models(client) -> list[str]:
    names: list[str] = []
    try:
        for m in client.models.list():
            name = getattr(m, "name", None) or ""
            name = str(name).replace("models/", "").strip()
            if not name:
                continue
            actions = (
                getattr(m, "supported_actions", None)
                or getattr(m, "supported_generation_methods", None)
                or []
            )
            # supported_actions may be objects/strings depending on SDK version
            action_names = set()
            for a in actions:
                action_names.add(str(getattr(a, "name", a)).lower())
            if any("generatecontent" in a.lower().replace("_", "") for a in action_names):
                names.append(name)
    except Exception:
        return []
    # stable preference: flash-latest first, then flash, then pro
    def score(n: str) -> tuple[int, str]:
        nl = n.lower()
        if nl == "gemini-flash-latest":
            return (0, nl)
        if "flash" in nl and "latest" in nl:
            return (1, nl)
        if "flash" in nl and "preview" not in nl and "tts" not in nl:
            return (2, nl)
        if "flash" in nl:
            return (3, nl)
        if "pro" in nl and "latest" in nl:
            return (4, nl)
        if "pro" in nl:
            return (5, nl)
        return (9, nl)
    return sorted(set(names), key=score)


def _resolve_model(client, configured: str) -> str:
    global _resolved_model
    configured = (configured or "").strip() or DEFAULT_GEMINI_MODEL
    with _model_lock:
        if _resolved_model:
            return _resolved_model
        # keep configured model if it is explicitly set and not the old broken default
        # (we still validate by trying it on generation; resolution only picks a better fallback)
        available = _list_generate_models(client)
        if configured in available:
            _resolved_model = configured
            return configured
        # If configured missing/unavailable, pick the best available flash/pro model.
        for candidate in [configured] + FALLBACK_MODELS + available:
            if candidate and candidate in available:
                if candidate != configured:
                    logger.warning("Configured Gemini model '%s' not available; using '%s'", configured, candidate)
                _resolved_model = candidate
                return candidate
        # Couldn't list models (permissions/network) - fall back to configured.
        _resolved_model = configured
        return configured


class GeminiClient:
    def __init__(self) -> None:
        self.settings = get_settings()
        self._init_error: str | None = None

    def _client(self):
        if not self.settings.gemini_configured:
            return None
        try:
            return _get_client(self.settings.resolved_gemini_api_key)
        except Exception as e:
            code, status, safe = _extract_error_details(e)
            self._init_error = safe
            logger.error("Gemini client init failed (%s %s): %s", status, code, safe)
            return None

    @property
    def is_live(self) -> bool:
        return self.settings.gemini_configured and self._client() is not None

    def generate(self, prompt: str, system: str | None = None) -> GeminiResponse:
        start = time.perf_counter()
        configured_model = (self.settings.gemini_model or DEFAULT_GEMINI_MODEL).strip() or DEFAULT_GEMINI_MODEL

        if not self.settings.gemini_configured:
            latency = int((time.perf_counter() - start) * 1000)
            msg = (
                "Gemini API key is not configured. DriveIQ cannot generate a live AI response. "
                "Add GEMINI_API_KEY to your .env file (or save it in Settings) and restart/reload the backend. "
                "This is not a simulated Gemini answer."
            )
            log_event("gemini_generate", "skipped", "Missing GEMINI_API_KEY", latency_ms=latency)
            return GeminiResponse(text=msg, latency_ms=latency, model=configured_model, used_demo=False,
                                  error="missing_api_key", error_code="MISSING_API_KEY")

        client = self._client()
        if client is None:
            latency = int((time.perf_counter() - start) * 1000)
            detail = self._init_error or "SDK init failed"
            msg = (
                "Gemini SDK could not be initialized. Check that google-genai is installed and the key is valid. "
                f"Details: {detail}"
            )
            log_event("gemini_generate", "error", detail[:500], latency_ms=latency)
            return GeminiResponse(text=msg, latency_ms=latency, model=configured_model, used_demo=False,
                                  error="sdk_unavailable")

        model = configured_model
        try:
            # Resolve unavailable model names (e.g. old gemini-2.0-flash) to an accessible one.
            model = _resolve_model(client, configured_model)
        except Exception:
            model = configured_model

        try:
            config = None
            try:
                from google.genai import types  # type: ignore

                config = types.GenerateContentConfig(
                    system_instruction=system or None,
                    temperature=0.2,
                    max_output_tokens=1024,
                )
            except Exception:
                config = None

            if config is not None:
                resp = client.models.generate_content(model=model, contents=prompt, config=config)
            else:
                full_prompt = f"{system}\n\n{prompt}" if system else prompt
                resp = client.models.generate_content(model=model, contents=full_prompt)

            text = (getattr(resp, "text", None) or "").strip()
            if not text:
                # try to surface safety/block reason
                reason = None
                candidates = getattr(resp, "candidates", None) or []
                if candidates:
                    fr = getattr(candidates[0], "finish_reason", None)
                    reason = str(fr) if fr else None
                text = "Gemini returned an empty response." + (f" (finish_reason: {reason})" if reason else " Please try rephrasing the question.")

            usage = None
            meta = getattr(resp, "usage_metadata", None)
            if meta is not None:
                usage = {
                    "prompt_tokens": getattr(meta, "prompt_token_count", None),
                    "response_tokens": getattr(meta, "candidates_token_count", None),
                    "total_tokens": getattr(meta, "total_token_count", None),
                }

            latency = int((time.perf_counter() - start) * 1000)
            log_event("gemini_generate", "success", "Generated response", latency_ms=latency, meta={"model": model})
            return GeminiResponse(text=text, latency_ms=latency, model=model, used_demo=False, usage=usage)
        except Exception as e:
            latency = int((time.perf_counter() - start) * 1000)
            code, status, safe = _extract_error_details(e)
            category = _classify(status, code, safe)
            log_event("gemini_generate", "error", safe[:500], latency_ms=latency,
                      meta={"model": model, "status": status, "code": code, "category": category})
            logger.error("Gemini generate failed (%s %s %s): %s", status, code, category, safe)
            msg = _friendly_message(category, model=model, safe_msg=safe)
            return GeminiResponse(text=msg, latency_ms=latency, model=model, used_demo=False,
                                  error=safe, error_code=code, error_status=status)
