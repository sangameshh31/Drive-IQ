"""Minimal .env writer used by the Settings page.

DriveIQ runs locally, so the frontend can persist the Gemini key to the same
.env file the backend reads. The key is never echoed back to the browser.
"""

from __future__ import annotations

from pathlib import Path

ENV_PATH = Path(__file__).resolve().parents[1] / ".env"


def _read_lines() -> list[str]:
    if not ENV_PATH.exists():
        return []
    return ENV_PATH.read_text(encoding="utf-8").splitlines()


def read_env_value(key: str) -> str:
    prefix = f"{key}="
    for line in _read_lines():
        stripped = line.strip()
        if stripped.startswith("#"):
            continue
        if stripped.startswith(prefix):
            return stripped[len(prefix):].strip().strip('"').strip("'")
    return ""


def set_env_value(key: str, value: str) -> None:
    value = (value or "").strip()
    lines = _read_lines()
    replaced = False
    out: list[str] = []
    for line in lines:
        stripped = line.strip()
        if not stripped.startswith("#") and stripped.startswith(f"{key}="):
            out.append(f"{key}={value}")
            replaced = True
        else:
            out.append(line)
    if not replaced:
        out.append(f"{key}={value}")
    ENV_PATH.write_text("\n".join(out).rstrip("\n") + "\n", encoding="utf-8", newline="\n")


def mask_key(key: str) -> str:
    key = (key or "").strip()
    if not key:
        return ""
    if len(key) <= 8:
        return "*" * len(key)
    return f"{key[:4]}{'*' * (len(key) - 8)}{key[-4:]}"
