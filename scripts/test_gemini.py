from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

# Run from project root: ..\.venv\Scripts\python.exe scripts/test_gemini.py
ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from dotenv import load_dotenv


def mask(value: str) -> str:
    value = (value or "").strip()
    if not value:
        return "(not set)"
    if len(value) <= 8:
        return "*" * len(value)
    return value[:4] + "*" * min(8, len(value) - 8) + value[-4:]


def classify_error(exc: Exception) -> tuple[str, int | None]:
    msg = str(exc).lower()
    code = getattr(exc, "code", None)
    status = code if isinstance(code, int) else None
    name = type(exc).__name__
    if status == 401 or "unauth" in msg or ("api key" in msg and "invalid" in msg):
        return ("401 AUTHENTICATION - API key missing/invalid/rejected", status or 401)
    if status == 403 or "permission" in msg or "denied" in msg:
        return ("403 PERMISSION - key/project lacks access or API restricted", status or 403)
    if status == 404 or "not found" in msg:
        return ("404 NOT FOUND - model or endpoint unavailable for this key/SDK", status or 404)
    if status == 429 or "quota" in msg or "rate" in msg or "resource_exhausted" in msg:
        return ("429 QUOTA/RATE LIMIT - quota exceeded or rate limited", status or 429)
    if status == 400 or "invalid" in msg:
        return ("400 INVALID REQUEST - bad model/request/config", status or 400)
    if any(k in msg for k in ["timeout", "timed out", "dns", "connection", "network", "unreachable", "ssl", "proxy"]):
        return ("NETWORK ERROR - connectivity/DNS/proxy/timeout", status)
    return (f"UNKNOWN ERROR ({name})", status)


def main() -> int:
    parser = argparse.ArgumentParser(description="Test DriveIQ Gemini connection (no secrets printed).")
    parser.add_argument("--model", default=None, help="Model to test (defaults to GEMINI_MODEL or gemini-flash-latest)")
    parser.add_argument("--prompt", default="Reply with the single word OK.", help="Test prompt")
    args = parser.parse_args()

    env_path = ROOT / ".env"
    load_dotenv(env_path)
    api_key = (os.getenv("GEMINI_API_KEY") or "").strip()
    google_key = (os.getenv("GOOGLE_API_KEY") or "").strip()
    configured_model = (args.model or os.getenv("GEMINI_MODEL") or "gemini-flash-latest").strip()

    print("=== DriveIQ Gemini connection test ===")
    print(f"Project root: {ROOT}")
    print(f".env present: {env_path.exists()}")
    print(f"GEMINI_API_KEY: {mask(api_key)} (len={len(api_key)})")
    print(f"GOOGLE_API_KEY: {mask(google_key)} (len={len(google_key)})")
    if google_key and api_key and google_key != api_key:
        print("WARNING: GEMINI_API_KEY and GOOGLE_API_KEY are both set with different values.")
        print("         DriveIQ uses GEMINI_API_KEY explicitly.")
    print(f"Configured model: {configured_model}")

    if not api_key and not google_key:
        print("\nRESULT: NOT CONFIGURED")
        print("Set GEMINI_API_KEY in .env (see .env.example) and restart the backend.")
        return 2

    key_to_use = api_key or google_key
    key_source = "GEMINI_API_KEY" if api_key else "GOOGLE_API_KEY"
    print(f"Using key from: {key_source}")

    try:
        from google import genai
        from google.genai import types
    except Exception as e:
        print(f"\nRESULT: SDK IMPORT FAILED ({type(e).__name__})")
        print(f"Details: {e}")
        print("Install dependencies: ..\\.venv\\Scripts\\python.exe -m pip install -r requirements.txt")
        return 3

    try:
        sdk_version = getattr(genai, "__version__", "unknown")
    except Exception:
        sdk_version = "unknown"
    print(f"google-genai SDK version: {sdk_version}")

    try:
        client = genai.Client(api_key=key_to_use)
    except Exception as e:
        label, _ = classify_error(e)
        print(f"\nRESULT: CLIENT INIT FAILED")
        print(f"Category: {label}")
        print(f"Details: {type(e).__name__}: {e}")
        return 4

    print("\n--- Listing accessible models (generateContent-capable) ---")
    generate_models = []
    try:
        count = 0
        for m in client.models.list():
            count += 1
            name = str(getattr(m, "name", "")).replace("models/", "")
            actions = getattr(m, "supported_actions", None) or getattr(m, "supported_generation_methods", None) or []
            action_names = [str(getattr(a, "name", a)) for a in actions]
            can_generate = any("generatecontent" in a.lower().replace("_", "") for a in action_names)
            marker = "*" if can_generate else " "
            if can_generate and name:
                generate_models.append(name)
            if count <= 30:
                print(f" {marker} {name}  actions={action_names[:4]}")
        if count > 30:
            print(f" ... ({count - 30} more models not shown)")
        if not generate_models:
            print("No generateContent-capable models were reported. The key may lack access.")
    except Exception as e:
        label, _ = classify_error(e)
        print(f"Could not list models: {label}")
        print(f"Details: {type(e).__name__}: {e}")

    # Pick model to test
    model = configured_model
    if generate_models and model not in generate_models:
        # prefer a known-good flash model
        for candidate in [model, "gemini-flash-latest", "gemini-2.5-flash", "gemini-2.5-pro", "gemini-pro-latest"] + generate_models:
            if candidate in generate_models:
                if candidate != model:
                    print(f"\nNOTE: configured model '{model}' not in accessible generateContent models; testing '{candidate}' instead.")
                model = candidate
                break

    print(f"\n--- Testing generation ---")
    print(f"Model: {model}")
    try:
        resp = client.models.generate_content(
            model=model,
            contents=args.prompt,
            config=types.GenerateContentConfig(temperature=0.0, max_output_tokens=32),
        )
        text = (getattr(resp, "text", None) or "").strip()
        print(f"RESULT: SUCCESS")
        print(f"Response text: {text!r}")
        usage = getattr(resp, "usage_metadata", None)
        if usage:
            print(f"Usage: prompt={getattr(usage,'prompt_token_count',None)} response={getattr(usage,'candidates_token_count',None)} total={getattr(usage,'total_token_count',None)}")
        if model != configured_model:
            print(f"\nACTION: update GEMINI_MODEL in .env to '{model}' (current '{configured_model}' did not work).")
        return 0
    except Exception as e:
        label, status = classify_error(e)
        print(f"RESULT: FAILED")
        print(f"Category: {label}")
        print(f"HTTP/status: {status}")
        print(f"Type: {type(e).__name__}")
        print(f"Details: {e}")
        # Helpful next step for 404 model
        if status == 404 and generate_models:
            print("\nSuggested models from this key:")
            for name in generate_models[:10]:
                print(f" - {name}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
