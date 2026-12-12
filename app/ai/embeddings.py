from __future__ import annotations

from functools import lru_cache
from typing import Iterable

import numpy as np

from app.config import get_settings


@lru_cache(maxsize=1)
def get_embedding_model():
    """Load and cache the sentence-transformers model."""
    from sentence_transformers import SentenceTransformer  # lazy import

    settings = get_settings()
    model = SentenceTransformer(settings.embedding_model_name)
    return model


def embed_texts(texts: list[str]) -> np.ndarray:
    """Return L2-normalized embeddings for a list of texts."""
    if not texts:
        return np.empty((0, 0), dtype="float32")
    model = get_embedding_model()
    vectors = model.encode(
        texts,
        show_progress_bar=False,
        convert_to_numpy=True,
        normalize_embeddings=True,
    )
    return np.asarray(vectors, dtype="float32")


def embed_query(text: str) -> np.ndarray:
    return embed_texts([text])
