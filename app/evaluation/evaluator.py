from __future__ import annotations

import json
import time
from typing import Any

from app.ai.rag import answer_question, get_index, retrieve
from app.config import get_settings
from app.database.db import log_event
from app.evaluation.metrics import mean, median, rate
from app.evaluation.test_dataset import EVALUATION_CASES
from app.services.store import latest_evaluation_run, save_evaluation_run
from app.utils.files import new_id


def _fact_coverage(answer: str, expected_facts: list[str]) -> dict[str, Any]:
    answer_l = (answer or "").lower()
    matched = [f for f in expected_facts if f.lower() in answer_l]
    missing = [f for f in expected_facts if f.lower() not in answer_l]
    cov = (len(matched) / len(expected_facts)) if expected_facts else None
    return {
        "expected_count": len(expected_facts),
        "matched_count": len(matched),
        "matched": matched,
        "missing": missing,
        "coverage": cov,
    }


def _has_citation(answer: str, sources: list[dict[str, Any]]) -> bool:
    # citation if sources were returned and answer contains a Sources section or mentions a source name
    if sources:
        a = (answer or "").lower()
        if "source" in a:
            return True
        # also accept if it lists doc name
        for s in sources:
            name = (s.get("document_name") or "").lower()
            if name and name in a:
                return True
    # no sources - citation not applicable in the same way
    return False


def _is_unsupported_answer(answer: str, sources: list[dict[str, Any]]) -> bool:
    """Heuristic: answer admits lack of info / no relevant context."""
    a = (answer or "").lower()
    phrases = [
        "does not contain enough information",
        "not contain enough information",
        "no relevant passages",
        "no relevant manual passages",
        "couldn't find relevant",
        "cannot find relevant",
    ]
    return any(p in a for p in phrases) and len(sources) == 0


def run_evaluation(limit: int | None = None) -> dict[str, Any]:
    """
    Run the evaluation suite against the current RAG index and Gemini configuration.

    Notes:
    - Retrieval metrics are always real (based on current index).
    - Generation/answer metrics depend on Gemini availability.
    - Fact coverage uses keyword matching as a transparent proxy, NOT proof of factual correctness.
    """
    settings = get_settings()
    cases = EVALUATION_CASES[:limit] if limit else list(EVALUATION_CASES)
    index = get_index()

    results: list[dict[str, Any]] = []
    total_latencies: list[int] = []
    retrieval_latencies: list[int] = []
    generation_latencies: list[int] = []

    retrieval_successes = 0
    citation_hits = 0
    unsupported_count = 0
    fact_coverages: list[float] = []
    passed = 0

    for case in cases:
        t0 = time.perf_counter()
        # Use retrieve() directly for retrieval metrics (independent of generation)
        ret = retrieve(case["question"], top_k=settings.rag_top_k)
        retrieval_ms = int(ret.get("retrieval_ms", 0))
        retrieved_sources = ret.get("results", [])

        # For full answer, call answer_question which also logs/stores chat.
        # But evaluation should not pollute normal chat history; we use a dedicated session.
        ans = answer_question(case["question"], session_id="__evaluation__", use_rag=True, top_k=settings.rag_top_k)

        total_ms = int((time.perf_counter() - t0) * 1000)
        answer_text = ans.get("answer", "")
        sources = ans.get("sources", [])
        generation_ms = int(ans.get("generation_ms") or 0)

        retrieval_success = len(retrieved_sources) > 0
        if retrieval_success:
            retrieval_successes += 1

        citation = _has_citation(answer_text, sources)
        if citation:
            citation_hits += 1

        unsupported = _is_unsupported_answer(answer_text, sources)
        if unsupported:
            unsupported_count += 1

        fact = _fact_coverage(answer_text, case.get("expected_facts", []))
        if fact["coverage"] is not None:
            fact_coverages.append(fact["coverage"])

        # Pass criteria (transparent): retrieval returned >=1 source AND at least half expected facts mentioned
        # OR the system honestly reported insufficient info when no sources were retrieved.
        case_pass = False
        if retrieval_success and (fact["coverage"] or 0) >= 0.5:
            case_pass = True
        if (not retrieval_success) and unsupported:
            case_pass = True

        if case_pass:
            passed += 1

        total_latencies.append(total_ms)
        retrieval_latencies.append(retrieval_ms)
        generation_latencies.append(generation_ms)

        results.append(
            {
                "case_id": case["id"],
                "question": case["question"],
                "expected_source_hint": case.get("expected_source_hint"),
                "expected_facts": case.get("expected_facts", []),
                "actual_answer": answer_text,
                "retrieved_sources": sources,
                "retrieval_success": retrieval_success,
                "citation_present": citation,
                "unsupported_answer": unsupported,
                "fact_coverage": fact,
                "total_ms": total_ms,
                "retrieval_ms": retrieval_ms,
                "generation_ms": generation_ms,
                "mode": ans.get("mode"),
                "model": ans.get("model"),
                "error": ans.get("error"),
                "passed": case_pass,
            }
        )

    total_cases = len(cases)
    summary = {
        "id": new_id("eval"),
        "total_cases": total_cases,
        "passed_cases": passed,
        "avg_latency_ms": round(mean(total_latencies), 2) if total_latencies else None,
        "median_latency_ms": round(median(total_latencies), 2) if total_latencies else None,
        "avg_retrieval_ms": round(mean(retrieval_latencies), 2) if retrieval_latencies else None,
        "avg_generation_ms": round(mean(generation_latencies), 2) if generation_latencies else None,
        "citation_coverage": round(rate(citation_hits, total_cases), 4) if total_cases else None,
        "retrieval_success_rate": round(rate(retrieval_successes, total_cases), 4) if total_cases else None,
        "unsupported_answer_rate": round(rate(unsupported_count, total_cases), 4) if total_cases else None,
        "avg_fact_coverage": round(mean(fact_coverages), 4) if fact_coverages else None,
        "index_size_chunks": index.size,
        "gemini_configured": settings.gemini_configured,
        "notes": [
            "Fact coverage is keyword-based and is a transparent proxy, not proof of factual correctness.",
            "Retrieval success means at least one chunk met the similarity threshold.",
            "Citation coverage means the answer referenced sources when sources were retrieved.",
            "If no documents are indexed or Gemini is not configured, results will reflect that.",
        ],
        "results": results,
    }

    save_evaluation_run(
        {
            "id": summary["id"],
            "total_cases": summary["total_cases"],
            "passed_cases": summary["passed_cases"],
            "avg_latency_ms": summary["avg_latency_ms"],
            "median_latency_ms": summary["median_latency_ms"],
            "avg_retrieval_ms": summary["avg_retrieval_ms"],
            "avg_generation_ms": summary["avg_generation_ms"],
            "citation_coverage": summary["citation_coverage"],
            "retrieval_success_rate": summary["retrieval_success_rate"],
            "unsupported_answer_rate": summary["unsupported_answer_rate"],
            "results_json": json.dumps(results),
            "created_at": __import__("datetime").datetime.now(__import__("datetime").timezone.utc).isoformat(),
        }
    )
    log_event("evaluation_run", "success", f"Evaluation {passed}/{total_cases} passed", meta={"run_id": summary["id"]})
    return summary


def get_summary() -> dict[str, Any]:
    run = latest_evaluation_run()
    index = get_index()
    if not run:
        return {
            "has_run": False,
            "index_size_chunks": index.size,
            "message": "No evaluation run yet. Upload manuals (optional) and run the evaluation suite.",
        }
    run["has_run"] = True
    run["index_size_chunks"] = index.size
    return run
