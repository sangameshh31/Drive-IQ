from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any

from app.database.db import fetch_all, fetch_one, get_conn, log_event
from app.utils.files import new_id


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


# ---------------- Chat ----------------

def add_chat_message(
    session_id: str,
    role: str,
    content: str,
    mode: str = "general",
    sources: list[dict[str, Any]] | None = None,
    latency_ms: int | None = None,
) -> None:
    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO conversations (session_id, role, content, mode, sources_json, latency_ms, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (session_id, role, content, mode, json.dumps(sources or []), latency_ms, utc_now()),
        )


def get_chat_history(session_id: str, limit: int = 50) -> list[dict[str, Any]]:
    rows = fetch_all(
        """
        SELECT role, content, mode, sources_json, latency_ms, created_at
        FROM conversations WHERE session_id = ? ORDER BY id ASC LIMIT ?
        """,
        (session_id, limit),
    )
    for r in rows:
        r["sources"] = json.loads(r.pop("sources_json") or "[]")
    return rows


def clear_chat_history(session_id: str | None = None) -> int:
    with get_conn() as conn:
        if session_id:
            cur = conn.execute("DELETE FROM conversations WHERE session_id = ?", (session_id,))
        else:
            cur = conn.execute("DELETE FROM conversations")
        return cur.rowcount


# ---------------- Documents ----------------

def add_document(record: dict[str, Any]) -> None:
    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO documents (id, filename, original_name, file_path, page_count, chunk_count, size_bytes, status, error_message, created_at)
            VALUES (:id, :filename, :original_name, :file_path, :page_count, :chunk_count, :size_bytes, :status, :error_message, :created_at)
            """,
            record,
        )


def list_documents() -> list[dict[str, Any]]:
    return fetch_all("SELECT * FROM documents ORDER BY created_at DESC")


def get_document(doc_id: str) -> dict[str, Any] | None:
    return fetch_one("SELECT * FROM documents WHERE id = ?", (doc_id,))


def delete_document(doc_id: str) -> bool:
    with get_conn() as conn:
        cur = conn.execute("DELETE FROM documents WHERE id = ?", (doc_id,))
        return cur.rowcount > 0


def delete_all_documents() -> int:
    with get_conn() as conn:
        cur = conn.execute("DELETE FROM documents")
        return cur.rowcount


# ---------------- OCR ----------------

def add_ocr_scan(record: dict[str, Any]) -> None:
    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO ocr_scans (id, image_name, extracted_text, normalized_plate, is_valid_plate, confidence, processing_ms, created_at)
            VALUES (:id, :image_name, :extracted_text, :normalized_plate, :is_valid_plate, :confidence, :processing_ms, :created_at)
            """,
            record,
        )


def list_ocr_scans(limit: int = 20) -> list[dict[str, Any]]:
    return fetch_all("SELECT * FROM ocr_scans ORDER BY created_at DESC LIMIT ?", (limit,))


def clear_ocr_scans() -> int:
    with get_conn() as conn:
        cur = conn.execute("DELETE FROM ocr_scans")
        return cur.rowcount


# ---------------- Diagnostics ----------------

def add_diagnostic(record: dict[str, Any]) -> None:
    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO diagnostics (id, input_json, result_json, overall_status, issue_count, created_at)
            VALUES (:id, :input_json, :result_json, :overall_status, :issue_count, :created_at)
            """,
            record,
        )


def list_diagnostics(limit: int = 20) -> list[dict[str, Any]]:
    rows = fetch_all("SELECT * FROM diagnostics ORDER BY created_at DESC LIMIT ?", (limit,))
    for r in rows:
        r["input"] = json.loads(r.pop("input_json") or "{}")
        r["result"] = json.loads(r.pop("result_json") or "{}")
    return rows


# ---------------- Evaluation ----------------

def save_evaluation_run(record: dict[str, Any]) -> None:
    with get_conn() as conn:
        conn.execute(
            """
            INSERT INTO evaluation_runs (id, total_cases, passed_cases, avg_latency_ms, median_latency_ms,
                avg_retrieval_ms, avg_generation_ms, citation_coverage, retrieval_success_rate,
                unsupported_answer_rate, results_json, created_at)
            VALUES (:id, :total_cases, :passed_cases, :avg_latency_ms, :median_latency_ms,
                :avg_retrieval_ms, :avg_generation_ms, :citation_coverage, :retrieval_success_rate,
                :unsupported_answer_rate, :results_json, :created_at)
            """,
            record,
        )


def list_evaluation_runs(limit: int = 10) -> list[dict[str, Any]]:
    rows = fetch_all("SELECT * FROM evaluation_runs ORDER BY created_at DESC LIMIT ?", (limit,))
    for r in rows:
        r["results"] = json.loads(r.pop("results_json") or "[]")
    return rows


def latest_evaluation_run() -> dict[str, Any] | None:
    rows = list_evaluation_runs(limit=1)
    return rows[0] if rows else None


# ---------------- Metrics / dashboard ----------------

def get_metrics_summary() -> dict[str, Any]:
    docs = fetch_one("SELECT COUNT(*) as c, COALESCE(SUM(chunk_count),0) as chunks FROM documents") or {}
    chats = fetch_one("SELECT COUNT(*) as c FROM conversations WHERE role='user'") or {}
    assistant_msgs = fetch_one("SELECT COUNT(*) as c, AVG(latency_ms) as avg_lat FROM conversations WHERE role='assistant' AND latency_ms IS NOT NULL") or {}
    ocr = fetch_one("SELECT COUNT(*) as c FROM ocr_scans") or {}
    diag = fetch_one("SELECT COUNT(*) as c FROM diagnostics") or {}
    rag_events = fetch_one("SELECT COUNT(*) as c FROM events WHERE event_type='rag_query'") or {}
    rag_success = fetch_one("SELECT COUNT(*) as c FROM events WHERE event_type='rag_query' AND status='success'") or {}
    errors = fetch_one("SELECT COUNT(*) as c FROM events WHERE status='error'") or {}
    recent_chats = fetch_all(
        """SELECT content, created_at, mode FROM conversations WHERE role='user' ORDER BY id DESC LIMIT 5"""
    )
    recent_scans = fetch_all(
        """SELECT normalized_plate, extracted_text, is_valid_plate, created_at FROM ocr_scans ORDER BY created_at DESC LIMIT 5"""
    )
    recent_diag = fetch_one("SELECT * FROM diagnostics ORDER BY created_at DESC LIMIT 1")

    latest_diagnostic: dict[str, Any] | None = None
    if recent_diag:
        try:
            diag_result = json.loads(recent_diag.get("result_json") or "{}")
        except Exception:
            diag_result = {}
        latest_diagnostic = {
            "id": recent_diag.get("id"),
            "overall_status": recent_diag.get("overall_status"),
            "issue_count": recent_diag.get("issue_count"),
            "created_at": recent_diag.get("created_at"),
            "summary": diag_result.get("summary"),
            "checks": diag_result.get("checks", []),
            "readings": diag_result.get("readings", {}),
        }

    recent_latencies = fetch_all(
        """
        SELECT event_type, latency_ms, created_at FROM events
        WHERE latency_ms IS NOT NULL AND event_type IN ('rag_query', 'chat', 'gemini_generate')
        ORDER BY id DESC LIMIT 24
        """
    )

    latest_eval = fetch_one("SELECT * FROM evaluation_runs ORDER BY created_at DESC LIMIT 1")
    if latest_eval:
        latest_eval.pop("results_json", None)

    avg_latency = assistant_msgs.get("avg_lat")
    return {
        "documents_indexed": docs.get("c", 0) or 0,
        "total_chunks": docs.get("chunks", 0) or 0,
        "questions_asked": chats.get("c", 0) or 0,
        "assistant_responses": assistant_msgs.get("c", 0) or 0,
        "average_response_latency_ms": round(avg_latency, 1) if avg_latency else None,
        "ocr_scans": ocr.get("c", 0) or 0,
        "diagnostics_runs": diag.get("c", 0) or 0,
        "rag_queries": rag_events.get("c", 0) or 0,
        "rag_successful_retrievals": rag_success.get("c", 0) or 0,
        "error_events": errors.get("c", 0) or 0,
        "recent_questions": recent_chats,
        "recent_scans": recent_scans,
        "latest_diagnostic": latest_diagnostic,
        "recent_latencies": recent_latencies,
        "latest_evaluation": latest_eval,
    }
