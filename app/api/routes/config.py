from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel

from app.config import get_settings
from app.ai.gemini import reset_client_cache

router = APIRouter(prefix="/api/config", tags=["config"])

# Configuration writes are a local-only convenience. Refuse anything that does
# not originate from this machine so the endpoint is not exposed on a network.
_LOCAL_HOSTS = {"127.0.0.1", "::1", "localhost", "testclient"}


class ReloadResponse(BaseModel):
    reloaded: bool
    gemini_configured: bool
    gemini_model: str


@router.post("/reload", response_model=ReloadResponse)
def reload_config(request: Request) -> ReloadResponse:
    client_host = request.client.host if request.client else ""
    if client_host and client_host not in _LOCAL_HOSTS:
        raise HTTPException(
            status_code=403,
            detail="Configuration reload is limited to the local machine.",
        )
    # Settings are cached for the process lifetime, so clear the cache after the
    # frontend writes a new .env value. The next request re-reads the file.
    get_settings.cache_clear()
    reset_client_cache()
    settings = get_settings()
    return ReloadResponse(
        reloaded=True,
        gemini_configured=settings.gemini_configured,
        gemini_model=settings.gemini_model,
    )
