from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.ai.rag import answer_question, get_sources_for_query

router = APIRouter(prefix="/api/rag", tags=["rag"])


class RagQueryRequest(BaseModel):
    question: str = Field(..., min_length=1, max_length=4000)
    session_id: str = Field(default="default", min_length=1, max_length=100)
    top_k: int | None = Field(default=None, ge=1, le=10)
    min_score: float | None = Field(default=None, ge=0.0, le=1.0)


@router.post("/query")
def rag_query(req: RagQueryRequest) -> dict[str, Any]:
    question = req.question.strip()
    if not question:
        raise HTTPException(status_code=400, detail="Question cannot be empty.")
    # min_score currently not threaded through answer_question; retrieve separately when needed.
    # For simplicity, answer_question uses configured threshold; we still return retrieval detail.
    result = answer_question(question=question, session_id=req.session_id.strip(), use_rag=True, top_k=req.top_k)
    # also include raw retrieval results for transparency
    retrieval = get_sources_for_query(question, top_k=req.top_k)
    result["retrieval_debug"] = {
        "top_k": retrieval.get("top_k"),
        "min_score": retrieval.get("min_score"),
        "index_size": retrieval.get("index_size"),
        "all_results": [
            {
                "document_name": r["document_name"],
                "page_number": r["page_number"],
                "score": round(float(r["score"]), 4),
                "meets_threshold": r.get("meets_threshold"),
                "chunk_id": r["chunk_id"],
            }
            for r in retrieval.get("all_results", [])
        ],
    }
    return result
