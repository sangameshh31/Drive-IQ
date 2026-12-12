from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import chat, config as config_routes, diagnostics, documents, evaluation, ocr
from app.config import get_settings
from app.database.db import init_db

settings = get_settings()
logging.basicConfig(level=getattr(logging, settings.driveiq_log_level.upper(), logging.INFO))
logger = logging.getLogger("driveiq")


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    logger.info("DriveIQ database initialized")
    yield


app = FastAPI(
    title="DriveIQ API",
    description="AI-powered connected vehicle intelligence platform (local demo).",
    version="0.1.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins,
    allow_origin_regex=r"https://.*\.(streamlit\.app|onrender\.com)$",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
def health():
    current = get_settings()
    return {
        "status": "ok",
        "service": "driveiq-api",
        "version": "0.1.0",
        "gemini_configured": current.gemini_configured,
        "gemini_model": current.gemini_model,
        "demo_mode": current.driveiq_demo_mode,
    }


app.include_router(chat.router)
app.include_router(config_routes.router)
app.include_router(documents.router)
app.include_router(ocr.router)
app.include_router(diagnostics.router)
app.include_router(evaluation.router)


# RAG query endpoint (explicit, as specified)
from app.api.routes.rag import router as rag_router  # noqa: E402

app.include_router(rag_router)
