from __future__ import annotations

import re
import time
from pathlib import Path
from typing import Any

from pypdf import PdfReader

from app.ai.embeddings import embed_query, embed_texts
from app.ai.gemini import GeminiClient
from app.ai.prompts import GENERAL_PROMPT_TEMPLATE, RAG_PROMPT_TEMPLATE, SYSTEM_PROMPT
from app.ai.retrieval import ChunkRecord, VectorIndex
from app.config import get_settings
from app.database.db import log_event
from app.services.store import add_chat_message, get_chat_history
from app.utils.files import new_id


_index: VectorIndex | None = None


def get_index() -> VectorIndex:
    global _index
    if _index is None:
        _index = VectorIndex()
        _index.load()
    return _index


def reset_index() -> None:
    global _index
    _index = VectorIndex()
    _index.load()


def clean_text(text: str) -> str:
    # normalize whitespace but keep paragraph breaks
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    # remove hyphenation at line breaks
    text = re.sub(r"-\n(\w)", r"\1", text)
    # join single line breaks inside paragraphs
    lines = [ln.strip() for ln in text.split("\n")]
    rebuilt: list[str] = []
    buf: list[str] = []
    for ln in lines:
        if not ln:
            if buf:
                rebuilt.append(" ".join(buf))
                buf = []
            rebuilt.append("")
        else:
            buf.append(ln)
    if buf:
        rebuilt.append(" ".join(buf))
    text = "\n".join(rebuilt)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def chunk_text(text: str, chunk_size: int, overlap: int) -> list[str]:
    text = clean_text(text)
    if not text:
        return []
    if chunk_size <= 0:
        chunk_size = 900
    if overlap >= chunk_size:
        overlap = max(0, chunk_size // 5)

    chunks: list[str] = []
    start = 0
    n = len(text)
    while start < n:
        end = min(start + chunk_size, n)
        # try to break on paragraph/sentence boundary
        window = text[start:end]
        if end < n:
            # prefer paragraph break
            para = window.rfind("\n\n")
            if para > chunk_size * 0.5:
                end = start + para
            else:
                # prefer sentence end
                for punct in [". ", "? ", "! "]:
                    pos = window.rfind(punct)
                    if pos > chunk_size * 0.5:
                        end = start + pos + 1
                        break
        chunk = text[start:end].strip()
        if chunk and len(chunk) > 30:
            chunks.append(chunk)
        if end >= n:
            break
        next_start = end - overlap
        if next_start <= start:
            next_start = end
        start = next_start
    return chunks


def extract_pdf_pages(file_path: Path) -> list[dict[str, Any]]:
    reader = PdfReader(str(file_path))
    pages: list[dict[str, Any]] = []
    for i, page in enumerate(reader.pages, start=1):
        try:
            text = page.extract_text() or ""
        except Exception:
            text = ""
        pages.append({"page_number": i, "text": text})
    return pages


def ingest_pdf(file_path: Path, doc_id: str, document_name: str) -> dict[str, Any]:
    """Extract, chunk, embed, and index a PDF. Returns ingestion stats."""
    settings = get_settings()
    t0 = time.perf_counter()

    pages = extract_pdf_pages(file_path)
    page_count = len(pages)
    all_text = "\n\n".join(p["text"] for p in pages if p.get("text"))
    if not clean_text(all_text):
        raise ValueError("No extractable text found in the PDF. The file may be scanned/image-only.")

    # Build chunks with page metadata. We chunk per page to preserve page numbers.
    records: list[ChunkRecord] = []
    texts: list[str] = []
    chunk_index = 0
    for p in pages:
        page_text = clean_text(p["text"] or "")
        if not page_text:
            continue
        page_chunks = chunk_text(page_text, settings.rag_chunk_size, settings.rag_chunk_overlap)
        for ch in page_chunks:
            records.append(
                ChunkRecord(
                    chunk_id=f"{doc_id}_c{chunk_index}",
                    doc_id=doc_id,
                    document_name=document_name,
                    page_number=p["page_number"],
                    chunk_index=chunk_index,
                    text=ch,
                )
            )
            texts.append(ch)
            chunk_index += 1

    # Fallback: if per-page chunking produced nothing (weird PDFs), chunk whole doc
    if not records:
        whole = clean_text(all_text)
        for ch in chunk_text(whole, settings.rag_chunk_size, settings.rag_chunk_overlap):
            records.append(
                ChunkRecord(
                    chunk_id=f"{doc_id}_c{chunk_index}",
                    doc_id=doc_id,
                    document_name=document_name,
                    page_number=1,
                    chunk_index=chunk_index,
                    text=ch,
                )
            )
            texts.append(ch)
            chunk_index += 1

    if not records:
        raise ValueError("Document could not be chunked into usable text segments.")

    embed_start = time.perf_counter()
    vectors = embed_texts(texts)
    embed_ms = int((time.perf_counter() - embed_start) * 1000)

    index = get_index()
    # remove existing chunks for same doc_id (reindex case)
    index.remove_document(doc_id)
    index.add(vectors, records)
    index.save()

    total_ms = int((time.perf_counter() - t0) * 1000)
    log_event(
        "document_ingest",
        "success",
        f"Ingested {document_name}",
        latency_ms=total_ms,
        meta={"doc_id": doc_id, "chunks": len(records), "pages": page_count, "embed_ms": embed_ms},
    )
    return {
        "doc_id": doc_id,
        "document_name": document_name,
        "page_count": page_count,
        "chunk_count": len(records),
        "embedding_ms": embed_ms,
        "total_ms": total_ms,
    }


def retrieve(query: str, top_k: int | None = None, min_score: float | None = None) -> dict[str, Any]:
    settings = get_settings()
    k = top_k or settings.rag_top_k
    threshold = settings.rag_min_score if min_score is None else min_score

    t0 = time.perf_counter()
    index = get_index()
    if index.size == 0:
        return {
            "results": [],
            "retrieval_ms": int((time.perf_counter() - t0) * 1000),
            "query": query,
            "top_k": k,
            "min_score": threshold,
            "index_size": 0,
        }

    qvec = embed_query(query)
    results = index.search(qvec, top_k=k)
    # annotate which passed threshold
    for r in results:
        r["meets_threshold"] = r["score"] >= threshold
    filtered = [r for r in results if r["score"] >= threshold]
    retrieval_ms = int((time.perf_counter() - t0) * 1000)
    return {
        "results": filtered,
        "all_results": results,
        "retrieval_ms": retrieval_ms,
        "query": query,
        "top_k": k,
        "min_score": threshold,
        "index_size": index.size,
    }


def format_context(chunks: list[dict[str, Any]]) -> str:
    if not chunks:
        return "(no relevant context retrieved)"
    parts = []
    for i, c in enumerate(chunks, start=1):
        parts.append(
            f"[Source {i}] Document: {c['document_name']} | Page: {c['page_number']} | "
            f"Similarity: {c['score']:.3f}\n{c['text']}"
        )
    return "\n\n---\n\n".join(parts)


def answer_question(
    question: str,
    session_id: str = "default",
    use_rag: bool = True,
    top_k: int | None = None,
) -> dict[str, Any]:
    settings = get_settings()
    total_start = time.perf_counter()

    # store user message
    add_chat_message(session_id, "user", question, mode="rag" if use_rag else "general")

    retrieval_info: dict[str, Any] = {"results": [], "retrieval_ms": 0, "index_size": 0}
    mode = "general"
    sources: list[dict[str, Any]] = []

    if use_rag:
        retrieval_info = retrieve(question, top_k=top_k)
        sources = retrieval_info.get("results", [])
        if sources:
            mode = "rag"
            prompt = RAG_PROMPT_TEMPLATE.format(question=question, context=format_context(sources))
        else:
            # No relevant docs found - be honest
            mode = "general_no_context"
            prompt = (
                f"User question:\n{question}\n\n"
                "No relevant passages were retrieved from the indexed vehicle manuals for this question. "
                "If the question requires manufacturer-specific or document-specific information, say the knowledge base does not contain enough information. "
                "Otherwise give a cautious general answer and clearly label it as general knowledge, not grounded in uploaded manuals. "
                "End with: \"Sources: None (no relevant manual passages retrieved).\""
            )
    else:
        prompt = GENERAL_PROMPT_TEMPLATE.format(question=question)

    gemini = GeminiClient()
    gen = gemini.generate(prompt=prompt, system=SYSTEM_PROMPT)

    total_ms = int((time.perf_counter() - total_start) * 1000)

    # compact sources for storage/response
    source_payload = [
        {
            "document_name": s["document_name"],
            "page_number": s["page_number"],
            "score": round(float(s["score"]), 4),
            "chunk_id": s["chunk_id"],
            "excerpt": s["text"][:300] + ("..." if len(s["text"]) > 300 else ""),
        }
        for s in sources
    ]

    answer_text = gen.text
    add_chat_message(
        session_id,
        "assistant",
        answer_text,
        mode=mode,
        sources=source_payload,
        latency_ms=total_ms,
    )

    status = "success" if not gen.error else "error"
    log_event(
        "rag_query" if use_rag else "chat",
        status,
        "Answered question",
        latency_ms=total_ms,
        meta={
            "mode": mode,
            "retrieval_ms": retrieval_info.get("retrieval_ms", 0),
            "generation_ms": gen.latency_ms,
            "sources_count": len(source_payload),
            "model": gen.model,
        },
    )

    return {
        "answer": answer_text,
        "mode": mode,
        "sources": source_payload,
        "retrieval_ms": retrieval_info.get("retrieval_ms", 0),
        "generation_ms": gen.latency_ms,
        "total_ms": total_ms,
        "model": gen.model,
        "used_demo": gen.used_demo,
        "error": gen.error,
        "usage": gen.usage,
        "index_size": retrieval_info.get("index_size", 0),
        "retrieval_scores_note": "Similarity scores indicate semantic closeness to the query, not guaranteed factual correctness.",
    }


def get_sources_for_query(question: str, top_k: int | None = None) -> dict[str, Any]:
    return retrieve(question, top_k=top_k)
