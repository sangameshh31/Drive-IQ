from __future__ import annotations

import os
from functools import lru_cache

import numpy as np

from app.config import get_settings

# Embedding dimensionality. 384 matches all-MiniLM-L6-v2, so a FAISS
# index built locally and one built on Render have the same shape.
EMBEDDING_DIM = 384
GEMINI_EMBEDDING_MODEL = "gemini-embedding-001"


@lru_cache(maxsize=1)
def get_embedding_model():
    """Load and cache the sentence-transformers model (local provider)."""
    from sentence_transformers import SentenceTransformer  # lazy import

    settings = get_settings()
    model = SentenceTransformer(settings.embedding_model_name)
    return model


def _provider() -> str:
    """DRIVEIQ_EMBEDDING_PROVIDER: auto (default) | local | gemini.

    auto uses sentence-transformers when it is installed (local dev)
    and falls back to the Gemini embedding API when it is not
    (Render free tier, where PyTorch does not fit in 512 MB RAM).
    """
    choice = os.environ.get("DRIVEIQ_EMBEDDING_PROVIDER", "auto").strip().lower()
    if choice in {"local", "gemini"}:
        return choice
    try:
        import sentence_transformers  # noqa: F401
    except Exception:
        return "gemini"
    return "local"


def _embed_local(texts: list[str]) -> np.ndarray:
    model = get_embedding_model()
    vectors = model.encode(
        texts,
        show_progress_bar=False,
        convert_to_numpy=True,
        normalize_embeddings=True,
    )
    return np.asarray(vectors, dtype="float32")


def _embed_gemini(texts: list[str], task_type: str) -> np.ndarray:
    settings = get_settings()
    if not settings.gemini_configured:
        raise RuntimeError(
            "Gemini embeddings need GEMINI_API_KEY configured on the backend."
        )
    from google import genai
    from google.genai import types

    client = genai.Client(api_key=settings.resolved_gemini_api_key)
    vectors: list[list[float]] = []
    for start in range(0, len(texts), 100):
        batch = texts[start : start + 100]
        resp = client.models.embed_content(
            model=GEMINI_EMBEDDING_MODEL,
            contents=batch,
            config=types.EmbedContentConfig(
                task_type=task_type,
                output_dimensionality=EMBEDDING_DIM,
            ),
        )
        for embedding in resp.embeddings:
            vectors.append(list(embedding.values))
    arr = np.asarray(vectors, dtype="float32")
    norms = np.linalg.norm(arr, axis=1, keepdims=True)
    norms[norms == 0] = 1.0
    return arr / norms


def embed_texts(texts: list[str]) -> np.ndarray:
    """Return L2-normalized embeddings for a list of texts."""
    if not texts:
        return np.empty((0, 0), dtype="float32")
    if _provider() == "gemini":
        return _embed_gemini(texts, task_type="RETRIEVAL_DOCUMENT")
    return _embed_local(texts)


def embed_query(text: str) -> np.ndarray:
    if _provider() == "gemini":
        return _embed_gemini([text], task_type="RETRIEVAL_QUERY")
    return embed_texts([text])
