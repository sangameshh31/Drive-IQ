from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.ai.rag import answer_question
from app.services.store import clear_chat_history, get_chat_history, get_metrics_summary

router = APIRouter(prefix="/api", tags=["chat"])


class ChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=4000)
    session_id: str = Field(default="default", min_length=1, max_length=100)
    use_rag: bool = True
    top_k: int | None = Field(default=None, ge=1, le=10)


class ChatResponse(BaseModel):
    answer: str
    mode: str
    sources: list[dict[str, Any]]
    retrieval_ms: int
    generation_ms: int
    total_ms: int
    model: str
    used_demo: bool
    error: str | None = None
    usage: dict[str, Any] | None = None
    index_size: int = 0
    retrieval_scores_note: str


@router.post("/chat", response_model=ChatResponse)
def chat(req: ChatRequest) -> ChatResponse:
    question = req.message.strip()
    if not question:
        raise HTTPException(status_code=400, detail="Message cannot be empty.")
    result = answer_question(
        question=question,
        session_id=req.session_id.strip(),
        use_rag=req.use_rag,
        top_k=req.top_k,
    )
    return ChatResponse(**result)


@router.get("/chat/history")
def chat_history(session_id: str = "default", limit: int = 50):
    return {"session_id": session_id, "messages": get_chat_history(session_id, limit=limit)}


@router.delete("/chat/history")
def chat_clear(session_id: str | None = None):
    deleted = clear_chat_history(session_id)
    return {"cleared": True, "deleted_rows": deleted, "session_id": session_id}


@router.get("/metrics")
def metrics():
    return get_metrics_summary()
