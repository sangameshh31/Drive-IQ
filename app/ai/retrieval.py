from __future__ import annotations

import json
from dataclasses import dataclass, asdict
from pathlib import Path
from typing import Any

import numpy as np

from app.config import get_settings


@dataclass
class ChunkRecord:
    chunk_id: str
    doc_id: str
    document_name: str
    page_number: int
    chunk_index: int
    text: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class VectorIndex:
    """FAISS-backed vector index with JSON metadata sidecar."""

    def __init__(self) -> None:
        self.settings = get_settings()
        self.index = None  # faiss index
        self.records: list[ChunkRecord] = []
        self.dimension: int | None = None

    @property
    def size(self) -> int:
        return len(self.records)

    def _index_path(self) -> Path:
        return self.settings.faiss_index_path

    def _meta_path(self) -> Path:
        return self.settings.faiss_meta_path

    def load(self) -> None:
        import faiss  # lazy import

        idx_path = self._index_path()
        meta_path = self._meta_path()
        if idx_path.exists() and meta_path.exists():
            self.index = faiss.read_index(str(idx_path))
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
            self.records = [ChunkRecord(**r) for r in meta.get("records", [])]
            self.dimension = int(meta.get("dimension")) if meta.get("dimension") else None
        else:
            self.index = None
            self.records = []
            self.dimension = None

    def save(self) -> None:
        import faiss

        if self.index is None:
            # remove persisted files if empty
            if self._index_path().exists():
                self._index_path().unlink()
            if self._meta_path().exists():
                self._meta_path().unlink()
            return
        self.settings.vector_dir.mkdir(parents=True, exist_ok=True)
        faiss.write_index(self.index, str(self._index_path()))
        payload = {
            "dimension": self.dimension,
            "records": [r.to_dict() for r in self.records],
        }
        self._meta_path().write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    def _ensure_index(self, dim: int):
        import faiss

        if self.index is None:
            self.dimension = dim
            # cosine similarity via inner product on normalized vectors
            self.index = faiss.IndexFlatIP(dim)
        elif self.dimension != dim:
            raise ValueError(f"Embedding dimension mismatch: index={self.dimension} new={dim}")

    def add(self, vectors: np.ndarray, records: list[ChunkRecord]) -> None:
        if len(records) == 0:
            return
        if vectors.ndim != 2:
            raise ValueError("vectors must be 2D")
        if vectors.shape[0] != len(records):
            raise ValueError("vectors and records length mismatch")
        self._ensure_index(vectors.shape[1])
        # Ensure float32 and normalized (embeddings module normalizes, but be safe)
        vecs = np.asarray(vectors, dtype="float32")
        norms = np.linalg.norm(vecs, axis=1, keepdims=True)
        norms[norms == 0] = 1.0
        vecs = vecs / norms
        self.index.add(vecs)
        self.records.extend(records)

    def search(self, query_vector: np.ndarray, top_k: int = 4) -> list[dict[str, Any]]:
        if self.index is None or self.size == 0:
            return []
        if query_vector.ndim == 1:
            query_vector = query_vector.reshape(1, -1)
        vec = np.asarray(query_vector, dtype="float32")
        norms = np.linalg.norm(vec, axis=1, keepdims=True)
        norms[norms == 0] = 1.0
        vec = vec / norms
        k = min(top_k, self.size)
        scores, indices = self.index.search(vec, k)
        results: list[dict[str, Any]] = []
        for score, idx in zip(scores[0].tolist(), indices[0].tolist()):
            if idx < 0 or idx >= len(self.records):
                continue
            rec = self.records[idx]
            results.append(
                {
                    "score": float(score),
                    "chunk_id": rec.chunk_id,
                    "doc_id": rec.doc_id,
                    "document_name": rec.document_name,
                    "page_number": rec.page_number,
                    "chunk_index": rec.chunk_index,
                    "text": rec.text,
                }
            )
        return results

    def remove_document(self, doc_id: str) -> int:
        """Remove all chunks for a document by rebuilding the index."""
        if self.size == 0:
            return 0
        keep_indices = [i for i, r in enumerate(self.records) if r.doc_id != doc_id]
        removed = self.size - len(keep_indices)
        if removed == 0:
            return 0
        if not keep_indices:
            self.index = None
            self.records = []
            self.dimension = None
            self.save()
            return removed

        # Rebuild index from kept vectors
        import faiss

        # We need to reconstruct vectors. IndexFlatIP supports reconstruct.
        kept_records = [self.records[i] for i in keep_indices]
        vectors = np.vstack([self.index.reconstruct(i) for i in keep_indices]).astype("float32")
        self.index = faiss.IndexFlatIP(vectors.shape[1])
        self.index.add(vectors)
        self.records = kept_records
        self.dimension = vectors.shape[1]
        self.save()
        return removed

    def clear(self) -> None:
        self.index = None
        self.records = []
        self.dimension = None
        self.save()
