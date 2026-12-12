from __future__ import annotations

import os
import sys
from pathlib import Path

# Ensure project root is importable when running: streamlit run frontend/app.py
ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import json
from pathlib import Path

import pandas as pd
import plotly.express as px
import streamlit as st

from frontend.api_client import APIError, delete, get, post
from frontend.env_store import mask_key, read_env_value, set_env_value
from frontend.components.ui import (
    banner,
    brand_mark_svg,
    car_exterior_svg,
    car_interior_svg,
    card,
    exterior_hero_svg,
    fmt_ms,
    gauge_svg,
    interior_hero_svg,
    load_css,
    page_header,
    pill,
    status_label,
)

FAVICON = ROOT / "frontend" / "assets" / "favicon.png"
PAGE_ICON = str(FAVICON) if FAVICON.exists() else None

st.set_page_config(
    page_title="DriveIQ",
    page_icon=PAGE_ICON,
    layout="wide",
    initial_sidebar_state="expanded",
)

load_css()


def _init_state():
    st.session_state.setdefault("session_id", "default")
    st.session_state.setdefault("chat_messages", [])
    st.session_state.setdefault("last_rag_sources", [])


_init_state()

NAV_PAGES = [
    "Overview",
    "Ask the Assistant",
    "Manuals & Documents",
    "Number Plate Scanner",
    "Vehicle Health Check",
    "Quality & Tests",
    "Settings",
    "Privacy Policy",
    "Terms and Conditions",
]
NAV_LABELS = {
    "Overview": "Overview",
    "Ask the Assistant": "Ask the Assistant",
    "Manuals & Documents": "Manuals & Documents",
    "Number Plate Scanner": "Number Plate Scanner",
    "Vehicle Health Check": "Vehicle Health Check",
    "Quality & Tests": "Quality & Tests",
    "Settings": "Settings",
    "Privacy Policy": "Privacy Policy",
    "Terms and Conditions": "Terms and Conditions",
}

# A navigation request from a button or the global search is applied before the
# sidebar widget is created, so the sidebar selection stays in sync.
if "nav_override" in st.session_state:
    st.session_state["nav_page"] = st.session_state.pop("nav_override")
st.session_state.setdefault("nav_page", "Overview")

# ---------------- Sidebar ----------------
with st.sidebar:
    st.markdown("## DriveIQ")
    st.markdown(
        '<p class="dq-muted">Simple tools to understand your vehicle.</p>',
        unsafe_allow_html=True,
    )
    st.caption("Pick a tool below. No real car is connected.")
    st.markdown("---")

    page = st.radio(
        "Navigation",
        NAV_PAGES,
        key="nav_page",
        label_visibility="collapsed",
    )

    st.markdown("---")
    # Health indicator
    try:
        health = get("/health", timeout=5)
        if health.get("status") == "ok":
            st.markdown(pill("API: Online", "ok"), unsafe_allow_html=True)
            if health.get("gemini_configured"):
                st.markdown(pill("Gemini: Configured", "ok"), unsafe_allow_html=True)
            else:
                st.markdown(pill("Gemini: Not configured", "warn"), unsafe_allow_html=True)
        else:
            st.markdown(pill("Backend: Problem", "warn"), unsafe_allow_html=True)
    except Exception:
        st.markdown(pill("Backend: Offline", "bad"), unsafe_allow_html=True)
        st.caption("Backend is off. Run it in Terminal 1 (see Overview).")

    st.markdown("---")
    st.caption("Simulated telemetry. No real vehicle connection.")


# ---------------- Top bar ----------------

def _submit_global_search() -> None:
    q = (st.session_state.get("global_search") or "").strip()
    if q:
        st.session_state["pending_question"] = q
        st.session_state["nav_override"] = "Ask the Assistant"


with st.container(key="dq_topbar"):
    tb = st.columns([1.6, 3.2, 1, 1], vertical_alignment="center")
    with tb[0]:
        st.markdown(
            f'<div class="dq-brand">{brand_mark_svg(30)}'
            '<div><div class="dq-brand-name">DriveIQ</div>'
            '<div class="dq-brand-tag">Vehicle intelligence</div></div></div>',
            unsafe_allow_html=True,
        )
    with tb[1]:
        st.text_input(
            "Search or ask",
            placeholder="Type a vehicle question and press Enter",
            label_visibility="collapsed",
            key="global_search",
            on_change=_submit_global_search,
        )
    with tb[2]:
        if st.button("Ask a question", use_container_width=True):
            st.session_state["nav_override"] = "Ask the Assistant"
            st.rerun()
    with tb[3]:
        if st.button("Settings", use_container_width=True):
            st.session_state["nav_override"] = "Settings"
            st.rerun()


# ---------------- Helpers ----------------

def safe_call(fn, *args, **kwargs):
    try:
        return fn(*args, **kwargs), None
    except APIError as e:
        return None, str(e)
    except Exception as e:
        return None, str(e)


def _worst_status(values: list[str]) -> str:
    rank = {"critical": 4, "high": 3, "high_risk": 3, "warning": 2, "low": 2, "normal": 1, "ok": 1, "unknown": 0}
    best = "unknown"
    best_r = -1
    for v in values:
        r = rank.get((v or "unknown").lower(), 0)
        if r > best_r:
            best_r = r
            best = v
    return best


def _status_map_from_diagnostic(diag: dict | None) -> dict[str, str]:
    statuses = {
        "engine": "unknown",
        "battery": "unknown",
        "tires": "unknown",
        "brakes": "unknown",
        "temp": "unknown",
        "oil": "unknown",
    }
    if not diag:
        return statuses
    checks = diag.get("checks", []) or []
    by_param = {c.get("parameter"): c.get("status", "unknown") for c in checks}
    temp_s = by_param.get("engine_temperature_c", "unknown")
    rpm_s = by_param.get("engine_rpm", "unknown")
    statuses["temp"] = temp_s
    statuses["engine"] = _worst_status([temp_s, rpm_s, by_param.get("coolant_level", "unknown")])
    statuses["battery"] = by_param.get("battery_voltage_v", "unknown")
    statuses["tires"] = by_param.get("tire_pressure_psi", "unknown")
    statuses["brakes"] = by_param.get("brake_warning", "unknown")
    statuses["oil"] = by_param.get("oil_pressure_status", "unknown")
    return statuses


# ---------------- Pages ----------------

def _panel(title: str, body: str, tag: str = "") -> None:
    tag_html = f'<span class="dq-panel-tag">{tag}</span>' if tag else ""
    st.markdown(
        f'<div class="dq-panel"><div class="dq-panel-head">'
        f'<span class="dq-panel-title">{title}</span>{tag_html}</div>{body}</div>',
        unsafe_allow_html=True,
    )


def _row(label: str, value: Any, muted: bool = False) -> str:
    cls = " dq-row-muted" if muted else ""
    return f'<div class="dq-row"><span class="dq-row-label">{label}</span><span class="dq-row-value{cls}">{value}</span></div>'


def _fmt_num(value: Any, unit: str = "") -> str:
    if value is None:
        return "No data"
    try:
        v = float(value)
    except Exception:
        return f"{value}"
    num = f"{v:.0f}" if abs(v) >= 100 or v.is_integer() else f"{v:.1f}"
    return f"{num} {unit}".strip()


def _status_color_ui(status: str) -> str:
    s = (status or "").lower()
    if s in {"critical", "high", "high_risk", "bad", "error"}:
        return "#d96a6a"
    if s in {"warning", "warn", "low"}:
        return "#e2b04a"
    if s in {"normal", "ok", "success"}:
        return "#4fa37a"
    return "#6f8296"


def _spark_bars(latencies: list[dict]) -> str:
    vals = [row.get("latency_ms") for row in latencies if row.get("latency_ms")]
    if not vals:
        return ""
    peak = max(vals) or 1
    vals = list(reversed(vals))[-16:]
    spans = "".join(f'<span style="height:{max(4, round((v / peak) * 44))}px"></span>' for v in vals)
    return f'<div class="dq-spark">{spans}</div>'


def _progress(label: str, fraction: float | None, text: str = "", color: str = "#4fa3e0") -> str:
    if fraction is None:
        return _row(label, text or "No data", muted=True)
    pct = max(0.0, min(1.0, float(fraction))) * 100
    shown = text or f"{pct:.0f}%"
    return (
        f'<div class="dq-bar-row"><span class="dq-bar-label">{label}</span>'
        f'<div class="dq-bar-track"><div class="dq-bar-fill" style="width:{pct:.1f}%;background:{color}"></div></div>'
        f'<span class="dq-bar-value">{shown}</span></div>'
    )


def page_overview():
    metrics, err = safe_call(get, "/api/metrics")
    health, health_err = safe_call(get, "/health")
    if err:
        banner(
            "The app cannot reach the DriveIQ backend, so live data is unavailable. "
            "Start the backend in a terminal: python -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000 "
            f"(then refresh this page). Details: {err}",
            "danger",
        )
        metrics = {}

    diag = (metrics or {}).get("latest_diagnostic") or {}
    checks = diag.get("checks") or []
    readings = diag.get("readings") or {}
    docs = metrics.get("documents_indexed", 0)
    questions = metrics.get("questions_asked", 0)

    st.markdown('<div class="dq-kicker">DriveIQ</div>', unsafe_allow_html=True)
    st.markdown('<div class="dq-title">Vehicle help, in plain language.</div>', unsafe_allow_html=True)
    st.markdown(
        '<div class="dq-subtitle">Ask questions about your vehicle, upload a manual for page-cited answers, '
        'scan a number plate from a photo, or run a sample diagnostic check. '
        'This is a local demo: no real car is connected and readings are simulated.</div>',
        unsafe_allow_html=True,
    )

    status_cols = st.columns(4)
    with status_cols[0]:
        st.markdown(pill("Backend connected" if health else "Backend not connected", "ok" if health else "bad"), unsafe_allow_html=True)
        st.caption("The backend powers the features.")
    with status_cols[1]:
        gem = bool(health and health.get("gemini_configured"))
        st.markdown(pill("AI assistant ready" if gem else "AI key needed", "ok" if gem else "warn"), unsafe_allow_html=True)
        st.caption("Needed for chat answers.")
    with status_cols[2]:
        st.markdown(pill(f"{docs} manual(s) indexed", "ok" if docs else "info"), unsafe_allow_html=True)
        st.caption("Upload a PDF for cited answers.")
    with status_cols[3]:
        st.markdown(pill("Demo data only", "info"), unsafe_allow_html=True)
        st.caption("No real vehicle connection.")

    st.markdown("")
    st.markdown("### Start here")
    s1, s2, s3 = st.columns(3, gap="medium")
    with s1:
        _panel(
            "1. Ask a question",
            '<div class="dq-small" style="margin-bottom:10px;">Type a vehicle question like “What does the ABS light mean?” '
            'The assistant answers using your manuals when available.</div>',
            "assistant",
        )
        if st.button("Open assistant", key="start_chat", use_container_width=True, type="primary"):
            st.session_state["nav_override"] = "Ask the Assistant"
            st.rerun()
    with s2:
        _panel(
            "2. Add a manual (optional)",
            '<div class="dq-small" style="margin-bottom:10px;">Upload a PDF vehicle manual. DriveIQ will search it and show the page it used.</div>',
            "knowledge",
        )
        if st.button("Upload a manual", key="start_doc", use_container_width=True):
            st.session_state["nav_override"] = "Manuals & Documents"
            st.rerun()
    with s3:
        _panel(
            "3. Try a tool",
            '<div class="dq-small" style="margin-bottom:10px;">Scan a number plate from an image, or run a sample vehicle health check with simulated readings.</div>',
            "tools",
        )
        b1, b2 = st.columns(2)
        with b1:
            if st.button("Scan plate", key="start_ocr", use_container_width=True):
                st.session_state["nav_override"] = "Number Plate Scanner"
                st.rerun()
        with b2:
            if st.button("Run check", key="start_diag", use_container_width=True):
                st.session_state["nav_override"] = "Vehicle Health Check"
                st.rerun()

    st.markdown("")
    hero_col, rail = st.columns([6.4, 1.15], gap="large")
    with hero_col:
        st.markdown("### Vehicle status view")
        st.caption("This diagram shows where a sample diagnostic found issues. Colors come from the latest diagnostic run (simulated).")
        view = st.radio(
            "Vehicle view",
            ["Exterior", "Interior"],
            horizontal=True,
            label_visibility="collapsed",
            key="overview_view",
        )
        hero = (
            interior_hero_svg(readings=readings, checks=checks)
            if view == "Interior"
            else exterior_hero_svg(checks=checks, readings=readings)
        )
        st.markdown(f'<div class="dq-canvas">{hero}</div>', unsafe_allow_html=True)
        if not diag:
            st.info("No diagnostic run yet. Click “Run check” above to see the diagram update with sample results.")

    with rail:
        st.markdown("##### At a glance")
        st.markdown(
            f'<div class="dq-panel"><div class="dq-row"><span class="dq-row-label">Questions asked</span><span class="dq-row-value">{questions}</span></div>'
            f'<div class="dq-row"><span class="dq-row-label">Manuals indexed</span><span class="dq-row-value">{docs}</span></div>'
            f'<div class="dq-row"><span class="dq-row-label">Diagnostic runs</span><span class="dq-row-value">{metrics.get("diagnostics_runs", 0)}</span></div>'
            f'<div class="dq-row"><span class="dq-row-label">Plate scans</span><span class="dq-row-value">{metrics.get("ocr_scans", 0)}</span></div></div>',
            unsafe_allow_html=True,
        )
        st.markdown("")
        st.markdown("##### Need help?")
        st.caption("If you see “Backend not connected”, start Terminal 1 (backend). If chat says “AI key needed”, open Settings and save your Gemini key.")

    st.markdown("")

    c1, c2, c3 = st.columns(3, gap="medium")
    with c1:
        latencies = metrics.get("recent_latencies") or []
        body = f'<div class="dq-big">{metrics.get("questions_asked", 0)}<small>questions asked</small></div>'
        body += _row("Successful retrievals", metrics.get("rag_successful_retrievals", 0))
        body += _row("Average response", fmt_ms(metrics.get("average_response_latency_ms")))
        body += _spark_bars(latencies)
        body += (
            '<div class="dq-small">Recent response latencies</div>'
            if latencies
            else '<div class="dq-small">No latency samples yet.</div>'
        )
        _panel("Assistant activity", body, "measured")

    with c2:
        speed = readings.get("vehicle_speed_kmh")
        rpm = readings.get("engine_rpm")
        if speed is None and rpm is None:
            body = '<div class="dq-empty">No readings yet. Run Vehicle Diagnostics to populate the cockpit.</div>'
        else:
            body = (
                '<div class="dq-gauge-grid">'
                + gauge_svg(speed, 220, "Speed", "km/h", "#4fa3e0")
                + gauge_svg(rpm, 8000, "RPM", "rev/min", "#7cc7ff")
                + "</div>"
            )
            body += _row("Engine temperature", _fmt_num(readings.get("engine_temperature_c"), "C"))
            body += _row("Battery voltage", _fmt_num(readings.get("battery_voltage_v"), "V"))
            body += _row("Tire pressure", _fmt_num(readings.get("tire_pressure_psi"), "PSI"))
        _panel("Cockpit", body, "latest readings")

    with c3:
        overall = diag.get("overall_status")
        issues = diag.get("issue_count")
        body = f'<div class="dq-big">{issues if issues is not None else "-"}<small>findings</small></div>'
        if checks:
            for c in checks[:6]:
                color = _status_color_ui(c.get("status", "unknown"))
                unit = c.get("unit") or ""
                val = c.get("value")
                shown = f"{val} {unit}".strip() if val is not None else status_label(c.get("status", "unknown"))
                body += (
                    f'<div class="dq-row"><span class="dq-row-label">'
                    f'<i style="display:inline-block;width:7px;height:7px;border-radius:2px;'
                    f'background:{color};margin-right:7px"></i>{c.get("label") or c.get("parameter")}</span>'
                    f'<span class="dq-row-value">{shown}</span></div>'
                )
        else:
            body += '<div class="dq-empty">No diagnostic run yet. Open Vehicle Diagnostics and analyze readings.</div>'
        _panel("System findings", body, status_label(overall) if overall else "no data")

    c4, c5, c6 = st.columns(3, gap="medium")
    with c4:
        eval_run = metrics.get("latest_evaluation") or {}
        body = f'<div class="dq-big">{metrics.get("documents_indexed", 0)}<small>documents indexed</small></div>'
        body += _row("Vector chunks", metrics.get("total_chunks", 0))
        body += _progress("Retrieval success", eval_run.get("retrieval_success_rate"))
        body += _progress("Citation coverage", eval_run.get("citation_coverage"))
        if not eval_run:
            body += '<div class="dq-small">Run the evaluation suite to measure retrieval quality.</div>'
        _panel("Knowledge base", body, "RAG")

    with c5:
        eval_run = metrics.get("latest_evaluation") or {}
        if eval_run:
            total = eval_run.get("total_cases") or 0
            passed = eval_run.get("passed_cases") or 0
            frac = (passed / total) if total else None
            body = f'<div class="dq-big">{passed}<small>of {total} cases passed</small></div>'
            body += _progress("Cases passed", frac, f"{passed}/{total}")
            body += _progress("Retrieval success", eval_run.get("retrieval_success_rate"))
            body += _row("Average latency", fmt_ms(eval_run.get("avg_latency_ms")))
            body += _row("Median latency", fmt_ms(eval_run.get("median_latency_ms")))
        else:
            body = (
                '<div class="dq-empty">No evaluation run yet. The suite measures latency, '
                'retrieval success and citation coverage.</div>'
            )
        _panel("Evaluation", body, "benchmark")

    with c6:
        scans = metrics.get("recent_scans") or []
        body = f'<div class="dq-big">{metrics.get("ocr_scans", 0)}<small>plate scans</small></div>'
        if scans:
            for s in scans[:4]:
                plate = s.get("normalized_plate") or s.get("extracted_text") or "No text"
                kind = "valid format" if s.get("is_valid_plate") else "unverified"
                body += _row(plate, kind, muted=not s.get("is_valid_plate"))
        else:
            body += '<div class="dq-empty">No scans yet. Upload a vehicle image in Plate Recognition.</div>'
        _panel("Plate recognition", body, "OCR")

    st.markdown("")
    st.caption(
        "DriveIQ provides informational assistance only. Diagnostics are rule-based on simulated inputs, "
        "OCR can be wrong, and the assistant is not a certified mechanic."
    )


def _mode_label(mode: str) -> str:
    return {
        "rag": "Grounded in manuals",
        "general": "General knowledge",
        "general_no_context": "No manual match",
        "error": "Error",
    }.get((mode or "").lower(), mode or "Unknown")


def _msg_meta_html(msg: dict) -> str:
    parts = []
    if msg.get("mode"):
        parts.append(f"<span>Mode: {_mode_label(msg['mode'])}</span>")
    if msg.get("retrieval_ms") is not None:
        parts.append(f"<span>Retrieval {fmt_ms(msg.get('retrieval_ms'))}</span>")
    if msg.get("generation_ms") is not None:
        parts.append(f"<span>Generation {fmt_ms(msg.get('generation_ms'))}</span>")
    if msg.get("latency_ms"):
        parts.append(f"<span>Total {fmt_ms(msg.get('latency_ms'))}</span>")
    if not parts:
        return ""
    return '<div class="dq-msg-meta">' + "".join(parts) + "</div>"


def _render_sources(sources: list[dict], expanded: bool = False) -> None:
    if not sources:
        return
    with st.expander(f"Sources used ({len(sources)})", expanded=expanded):
        for s in sources:
            name = s.get("document_name") or "Document"
            page = s.get("page_number", "?")
            score = s.get("score")
            score_txt = f"{float(score):.3f}" if isinstance(score, (int, float)) else "n/a"
            st.markdown(
                f'<div class="dq-source">'
                f'<div class="dq-source-head"><strong>{name}</strong><span>page {page}</span></div>'
                f'<div class="dq-source-meta">Similarity {score_txt}. Semantic closeness, not factual certainty.</div>'
                f'<div class="dq-source-body">{(s.get("excerpt") or "").strip()}</div>'
                f'</div>',
                unsafe_allow_html=True,
            )


def page_chat():
    st.session_state.setdefault("chat_session_id", st.session_state.get("session_id", "default"))
    st.session_state.setdefault("chat_use_rag", True)
    st.session_state.setdefault("chat_top_k", 4)

    health, _ = safe_call(get, "/health", timeout=5)
    configured = bool(health and health.get("gemini_configured"))
    docs_resp, _ = safe_call(get, "/api/documents", timeout=8)
    metrics, _ = safe_call(get, "/api/metrics", timeout=8)
    doc_total = int(docs_resp.get("total", 0)) if docs_resp else 0
    chunk_total = int(docs_resp.get("index_size_chunks", 0)) if docs_resp else 0

    st.markdown('<div class="dq-kicker">Ask the assistant</div>', unsafe_allow_html=True)
    st.markdown('<div class="dq-page-title">What do you want to know?</div>', unsafe_allow_html=True)
    st.markdown(
        '<p class="dq-page-sub">Ask a question in plain words, for example “What does the oil light mean?” '
        'If you uploaded a manual, the answer will show the page it came from.</p>',
        unsafe_allow_html=True,
    )
    chips = (
        pill("AI assistant ready" if configured else "AI key needed (open Settings)", "ok" if configured else "warn")
        + pill(f"{doc_total} manual(s) available" if doc_total else "No manuals uploaded yet", "ok" if doc_total else "info")
    )
    st.markdown(f'<div class="dq-chip-row">{chips}</div>', unsafe_allow_html=True)

    session_id = (st.session_state.get("chat_session_id") or "default").strip() or "default"
    st.session_state["session_id"] = session_id
    use_rag = bool(st.session_state.get("chat_use_rag", True))
    top_k = int(st.session_state.get("chat_top_k", 4))

    main_col, rail = st.columns([3.35, 1.15], gap="large")

    with main_col:
        bar = st.columns([3.2, 1.05], vertical_alignment="center")
        with bar[0]:
            scope = "manuals and general knowledge" if use_rag else "general knowledge only"
            st.markdown(
                f'<div class="dq-inline-note">Session <strong>{session_id}</strong>'
                f'<span>Retrieval: {scope}</span></div>',
                unsafe_allow_html=True,
            )
        with bar[1]:
            with st.popover("Chat settings", use_container_width=True):
                st.text_input("Session ID", key="chat_session_id", help="Conversation history is stored per session.")
                st.toggle("Use knowledge base (RAG)", key="chat_use_rag")
                st.number_input("Top-K sources", min_value=1, max_value=10, key="chat_top_k")
                st.caption("Higher Top-K sends more manual passages to the model.")
                if st.button("Clear this conversation", use_container_width=True):
                    _, err = safe_call(delete, f"/api/chat/history?session_id={session_id}")
                    st.session_state["chat_messages"] = []
                    st.session_state["last_rag_sources"] = []
                    st.session_state["chat_loaded_session"] = session_id
                    if err:
                        st.error(err)
                    else:
                        st.rerun()

        # Reload history when the session changes.
        if st.session_state.get("chat_loaded_session") != session_id:
            st.session_state["chat_messages"] = []
            hist, _ = safe_call(get, f"/api/chat/history?session_id={session_id}&limit=50")
            if hist and hist.get("messages"):
                st.session_state["chat_messages"] = hist["messages"]
            st.session_state["chat_loaded_session"] = session_id

        messages = st.session_state["chat_messages"]
        pending = st.session_state.get("pending_question")
        suggestion = None

        if not configured:
            st.markdown(
                '<div class="dq-setup">'
                '<div class="dq-setup-title">Connect Gemini to enable answers</div>'
                '<div class="dq-setup-body">DriveIQ does not simulate an AI answer when a key is missing. '
                'Manuals, plate OCR and rule-based diagnostics already work without a key.</div>'
                '<div class="dq-setup-steps">1. Create a key at aistudio.google.com/apikey &nbsp; '
                '2. Open Settings &amp; Data Controls &nbsp; 3. Paste the key, save, and return here</div>'
                '</div>',
                unsafe_allow_html=True,
            )
            if pending:
                st.info(f"Queued question: {pending}")
                st.caption("It will be sent automatically after a Gemini key is saved.")
            cta = st.columns([1.15, 2.6])
            with cta[0]:
                if st.button("Open Settings", type="primary", use_container_width=True):
                    st.session_state["nav_override"] = "Settings"
                    st.rerun()

        for msg in messages:
            role = "user" if msg.get("role") == "user" else "assistant"
            avatar = str(FAVICON) if role == "assistant" and FAVICON.exists() else None
            with st.chat_message(role, avatar=avatar):
                st.markdown(msg.get("content", ""))
                if role == "assistant":
                    meta = _msg_meta_html(msg)
                    if meta:
                        st.markdown(meta, unsafe_allow_html=True)
                    _render_sources(msg.get("sources") or [])

        if not messages and configured:
            st.markdown(
                '<div class="dq-chat-empty">'
                '<div class="dq-chat-empty-title">Start with a question</div>'
                '<div class="dq-chat-empty-body">Answers cite the pages they use when retrieval finds a '
                'relevant passage. If it does not, DriveIQ says so instead of inventing a source.</div>'
                '</div>',
                unsafe_allow_html=True,
            )
            suggestions = [
                "What does the ABS warning light mean?",
                "How often should engine oil be changed?",
                "Why is my battery warning light on?",
                "How do I read the numbers on a tire sidewall?",
            ]
            s1, s2 = st.columns(2)
            with s1:
                if st.button(suggestions[0], use_container_width=True):
                    suggestion = suggestions[0]
                if st.button(suggestions[2], use_container_width=True):
                    suggestion = suggestions[2]
            with s2:
                if st.button(suggestions[1], use_container_width=True):
                    suggestion = suggestions[1]
                if st.button(suggestions[3], use_container_width=True):
                    suggestion = suggestions[3]

        if configured:
            prompt = st.chat_input("Ask about a warning light, maintenance, or a vehicle issue...") or suggestion
            if not prompt and pending:
                prompt = pending
                st.session_state.pop("pending_question", None)
        else:
            st.chat_input("Add a Gemini API key in Settings to ask questions", disabled=True)
            prompt = None

        if prompt:
            st.session_state["chat_messages"].append({"role": "user", "content": prompt})
            with st.chat_message("user"):
                st.markdown(prompt)

            avatar = str(FAVICON) if FAVICON.exists() else None
            with st.chat_message("assistant", avatar=avatar):
                with st.spinner("Generating response..."):
                    resp, err = safe_call(post, "/api/chat", json={
                        "message": prompt,
                        "session_id": st.session_state["session_id"],
                        "use_rag": use_rag,
                        "top_k": int(top_k),
                    })
                if err:
                    st.error(err)
                    st.session_state["chat_messages"].append({
                        "role": "assistant",
                        "content": f"Error: {err}",
                        "mode": "error",
                    })
                else:
                    answer = resp.get("answer", "")
                    mode = resp.get("mode", "general")
                    st.markdown(answer)
                    meta = _msg_meta_html({
                        "mode": mode,
                        "retrieval_ms": resp.get("retrieval_ms"),
                        "generation_ms": resp.get("generation_ms"),
                        "latency_ms": resp.get("total_ms"),
                    })
                    if meta:
                        st.markdown(meta, unsafe_allow_html=True)
                    sources = resp.get("sources", [])
                    _render_sources(sources, expanded=True)
                    if not sources and use_rag:
                        st.info("No relevant manual passages were retrieved above the similarity threshold for this question.")

                    st.session_state["chat_messages"].append({
                        "role": "assistant",
                        "content": answer,
                        "mode": mode,
                        "sources": sources,
                        "latency_ms": resp.get("total_ms"),
                        "retrieval_ms": resp.get("retrieval_ms"),
                        "generation_ms": resp.get("generation_ms"),
                    })

    with rail:
        body = f'<div class="dq-big">{doc_total}<small>manuals</small></div>'
        body += _row("Pages indexed", chunk_total)
        body += _row("Sources shown per answer", top_k)
        body += _row("Shows page numbers", "Yes" if doc_total else "Upload a manual first")
        body += (
            '<div class="dq-small">Tip: upload your vehicle manual in “Manuals & Documents” so answers can quote the right page.</div>'
            if not doc_total
            else '<div class="dq-small">When the answer uses your manual, you will see the source page below the reply.</div>'
        )
        _panel("Your manuals", body, "sources")

        eval_run = (metrics or {}).get("latest_evaluation") or {}
        if eval_run:
            total_cases = eval_run.get("total_cases") or 0
            passed = eval_run.get("passed_cases") or 0
            body = f'<div class="dq-big">{passed}<small>of {total_cases} cases</small></div>'
            body += _progress("Cases passed", (passed / total_cases) if total_cases else None, f"{passed}/{total_cases}")
            body += _progress("Retrieval success", eval_run.get("retrieval_success_rate"))
            body += _row("Average latency", fmt_ms(eval_run.get("avg_latency_ms")))
        else:
            body = '<div class="dq-empty">No evaluation run yet. Measure latency, retrieval success and citation coverage on the AI Evaluation page.</div>'
        _panel("Latest evaluation", body, "measured")

        body = (
            '<div class="dq-small">This is a demo assistant, not a mechanic. '
            'It can make mistakes. For anything safety-related (brakes, airbags, fuel leaks), '
            'check with a qualified professional.</div>'
        )
        _panel("Important", body, "safety")

    st.markdown("---")
    st.caption("DriveIQ provides informational assistance only. It is not a certified mechanic and may be wrong. For safety-critical issues, consult a qualified professional.")


def page_knowledge():
    page_header("Manuals & Documents", "Upload vehicle manuals (PDF), index them, and inspect the RAG knowledge base.")

    left, right = st.columns([1.2, 1])
    with left:
        st.markdown("### Upload Vehicle Manual (PDF)")
        st.caption("PDFs are parsed locally, chunked, embedded with Sentence Transformers, and indexed in FAISS.")
        upload = st.file_uploader("Choose a PDF manual", type=["pdf"], accept_multiple_files=False)
        if upload is not None:
            st.write(f"Selected: **{upload.name}** ({round(upload.size/1024,1)} KB)")
            if st.button("Upload and Index", type="primary"):
                with st.spinner("Extracting, chunking, and embedding document... (first run may download the embedding model)"):
                    try:
                        files = {"file": (upload.name, upload.getvalue(), "application/pdf")}
                        resp = post("/api/documents/upload", files=files, timeout=300)
                        st.success(f"Indexed '{upload.name}' ({resp['document']['chunk_count']} chunks, {resp['document']['page_count']} pages).")
                        st.json(resp.get("ingestion", {}))
                    except APIError as e:
                        st.error(str(e))

        st.markdown("### Index Status")
        docs_resp, err = safe_call(get, "/api/documents")
        if err:
            st.error(err)
        else:
            docs = docs_resp.get("documents", [])
            st.write(f"**Indexed documents:** {docs_resp.get('total', 0)}  |  **Index chunks:** {docs_resp.get('index_size_chunks', 0)}")
            if docs:
                df = pd.DataFrame([{
                    "ID": d["id"],
                    "Document": d["original_name"],
                    "Pages": d.get("page_count"),
                    "Chunks": d.get("chunk_count"),
                    "Size (KB)": d.get("size_kb"),
                    "Status": d.get("status"),
                    "Indexed at": d.get("created_at"),
                } for d in docs])
                st.dataframe(df, use_container_width=True, hide_index=True)

                del_id = st.selectbox("Select document to delete", options=[d["id"] for d in docs], format_func=lambda x: next((d["original_name"] for d in docs if d["id"] == x), x))
                if st.button("Delete selected document", type="secondary"):
                    _, derr = safe_call(delete, f"/api/documents/{del_id}")
                    if derr:
                        st.error(derr)
                    else:
                        st.success("Document deleted and index updated.")
                        st.rerun()
            else:
                st.info("No documents indexed yet. Upload a vehicle manual PDF to enable grounded RAG answers.")

    with right:
        st.markdown("### Retrieval Test")
        st.caption("Test semantic retrieval against the current index. This shows what the RAG system would retrieve.")
        q = st.text_area("Test question", placeholder="e.g. What should I do if the engine overheats?")
        top_k = st.slider("Top K", 1, 10, 4)
        if st.button("Run Retrieval Test"):
            if not q.strip():
                st.warning("Enter a question.")
            else:
                with st.spinner("Retrieving relevant chunks..."):
                    resp, err = safe_call(post, "/api/rag/query", json={"question": q.strip(), "top_k": top_k, "session_id": "retrieval_test"})
                if err:
                    st.error(err)
                else:
                    dbg = resp.get("retrieval_debug", {})
                    st.write(f"Index chunks: {dbg.get('index_size', 0)} | Threshold: {dbg.get('min_score')}")
                    all_results = dbg.get("all_results", [])
                    if not all_results:
                        st.warning("No chunks retrieved. Index may be empty.")
                    else:
                        for r in all_results:
                            badge = "meets threshold" if r.get("meets_threshold") else "below threshold"
                            st.markdown(
                                f"""<div class="dq-source">
                                <strong>{r['document_name']}</strong> | page {r['page_number']}
                                <div class="meta">Similarity: {r['score']} ({badge}) | chunk: {r['chunk_id']}</div>
                                </div>""",
                                unsafe_allow_html=True,
                            )
                    st.markdown("**Generated answer (uses RAG pipeline):**")
                    st.markdown(resp.get("answer", ""))
                    st.caption(f"Retrieval: {fmt_ms(resp.get('retrieval_ms'))} | Generation: {fmt_ms(resp.get('generation_ms'))} | Total: {fmt_ms(resp.get('total_ms'))}")

        st.markdown("---")
        st.markdown("### How RAG works here")
        st.markdown(
            """
1. **Upload** a PDF manual.
2. **Extract** text per page with PyPDF.
3. **Chunk** text with overlap (configurable).
4. **Embed** chunks using a Sentence Transformer model.
5. **Index** vectors in FAISS (cosine similarity via normalized inner product).
6. **Retrieve** top-k chunks for a question.
7. **Generate** an answer with Gemini using retrieved context.
8. **Cite** document name and page.
            """
        )

def page_ocr():
    page_header("Number Plate Scanner", "Upload a vehicle image to detect and read a number plate (OCR).")

    banner(
        "Privacy note: images are processed for OCR and not stored permanently by default. "
        "No government/owner database lookup is performed. OCR can be inaccurate - verify results manually.",
        "info",
    )

    col1, col2 = st.columns([1, 1])
    with col1:
        uploaded = st.file_uploader("Upload vehicle image (JPG/PNG)", type=["jpg","jpeg","png","bmp","webp"])
        use_manual_crop = st.checkbox("Use manual crop (fallback if auto-detection misses the plate)", value=False)
        if uploaded:
            st.image(uploaded.getvalue(), caption="Uploaded image", use_container_width=True)
            if use_manual_crop:
                st.caption("Manual crop: adjust coordinates (pixels) then scan. This uses the full image by default.")
                # We'll send crop coords as query params isn't supported; instead do client-side crop
                from PIL import Image
                import io
                img = Image.open(io.BytesIO(uploaded.getvalue()))
                w,h = img.size
                x1 = st.number_input("Crop X1", 0, w, 0)
                y1 = st.number_input("Crop Y1", 0, h, 0)
                x2 = st.number_input("Crop X2", 0, w, w)
                y2 = st.number_input("Crop Y2", 0, h, h)
                if st.button("Apply crop preview"):
                    crop = img.crop((int(x1),int(y1),int(x2),int(y2)))
                    buf = io.BytesIO(); crop.save(buf, format="PNG")
                    st.session_state['ocr_crop_bytes'] = buf.getvalue()
                    st.image(buf.getvalue(), caption="Cropped preview", use_container_width=True)

            if st.button("Run Plate OCR", type="primary"):
                with st.spinner("Running preprocessing and OCR... (first run may download OCR models)"):
                    try:
                        data = st.session_state.pop('ocr_crop_bytes', None) if use_manual_crop and 'ocr_crop_bytes' in st.session_state else uploaded.getvalue()
                        name = uploaded.name
                        files = {"file": (name, data, uploaded.type or "image/jpeg")}
                        resp = post("/api/ocr/scan", files=files, timeout=300)
                        st.session_state['last_ocr'] = resp
                    except APIError as e:
                        st.error(str(e))

    with col2:
        st.markdown("### OCR Result")
        resp = st.session_state.get('last_ocr')
        if not resp:
            st.info("No scan yet. Upload an image and run OCR.")
        else:
            valid = resp.get("is_valid_plate")
            st.markdown(f"**Detected plate:** {resp.get('normalized_plate') or '(none)'}")
            st.markdown(f"**Validation:** {pill('Valid format' if valid else 'Unverified/invalid format', 'ok' if valid else 'warn')}", unsafe_allow_html=True)
            st.write(f"**Raw OCR text:** {resp.get('extracted_text') or '(none)'}")
            st.write(f"**Confidence:** {resp.get('confidence')}")
            st.write(f"**Detection method:** {resp.get('detection_method')}")
            st.write(f"**Processing time:** {fmt_ms(resp.get('processing_ms'))}")
            v = resp.get('validation') or {}
            if v.get('reason'):
                st.caption(f"Validation note: {v.get('reason')}")

            previews = resp.get('previews') or {}
            if previews.get('plate_crop'):
                st.markdown("**Detected plate region**")
                st.image(previews['plate_crop'], use_container_width=True)
            if previews.get('processed'):
                st.markdown("**Processed image (OCR input)**")
                st.image(previews['processed'], use_container_width=True)

            cands = resp.get('candidates') or []
            if cands:
                with st.expander("OCR candidates"):
                    st.dataframe(pd.DataFrame(cands), use_container_width=True, hide_index=True)
            errs = resp.get('errors') or []
            if errs:
                with st.expander("Processing notes/errors"):
                    for e in errs: st.write(f"- {e}")
            st.caption(resp.get("notes",""))

    st.markdown("---")
    st.markdown("### Recent Scans (this session/backend record)")
    scans, err = safe_call(get, "/api/ocr/scans?limit=10")
    if err:
        st.error(err)
    elif scans and scans.get('scans'):
        df = pd.DataFrame(scans['scans'])
        st.dataframe(df, use_container_width=True, hide_index=True)
        if st.button("Clear OCR scan history"):
            _, e = safe_call(post, "/api/ocr/clear")
            if e: st.error(e)
            else:
                st.session_state.pop('last_ocr', None)
                st.success("OCR scan history cleared.")
                st.rerun()
    else:
        st.info("No scan records yet.")


def page_diagnostics():
    page_header("Vehicle Health Check", "Enter sample vehicle readings to see what might need attention. This uses simple rules on demo readings - not a real car connection and not a mechanic.")
    banner(
        "This module analyzes user-entered or simulated readings using configurable rule-based thresholds. "
        "It is not a live OBD connection and not a certified diagnostic tool. "
        "For safety-critical warnings (brakes, overheating, oil pressure, fuel smell), seek professional help.",
        "warn",
    )

    # Car model visualization
    mleft, mright = st.columns([1.2, 1])
    with mleft:
        st.markdown("#### Vehicle model")
        view = st.radio("Model view", ["Exterior", "Interior"], horizontal=True, key="diag_view")
        analysis_for_map = st.session_state.get('last_diag')
        status_map = _status_map_from_diagnostic(analysis_for_map)
        svg = car_exterior_svg(status_map) if view == "Exterior" else car_interior_svg(status_map)
        st.markdown(f'<div class="dq-car-wrap">{svg}<div class="dq-car-caption">{view} diagram. Zone colors update from the latest analysis result.</div></div>', unsafe_allow_html=True)
    with mright:
        st.markdown("#### Current status")
        analysis_for_map = st.session_state.get('last_diag')
        if analysis_for_map:
            overall = analysis_for_map.get('overall_status', 'unknown')
            st.markdown(f"Overall: {pill(status_label(overall), overall)}", unsafe_allow_html=True)
            st.write(f"Issues detected: **{analysis_for_map.get('issue_count', 0)}**")
            st.caption(analysis_for_map.get('summary',''))
        else:
            st.info("Run an analysis to see status mapped onto the vehicle model.")

    with st.form("diag_form"):
        c1, c2, c3, c4 = st.columns(4)
        with c1:
            engine_temp = st.number_input("Engine temperature (Ã‚Â°C)", value=90.0, min_value=0.0, max_value=200.0, step=1.0)
            tire_pressure = st.number_input("Tire pressure (PSI)", value=32.0, min_value=0.0, max_value=80.0, step=0.5)
        with c2:
            battery = st.number_input("Battery voltage (V)", value=12.6, min_value=0.0, max_value=20.0, step=0.1)
            coolant = st.selectbox("Coolant level", ["normal", "low", "very low"])
        with c3:
            speed = st.number_input("Vehicle speed (km/h)", value=0.0, min_value=0.0, max_value=400.0, step=1.0)
            oil = st.selectbox("Oil pressure status", ["normal", "low", "warning"])
        with c4:
            rpm = st.number_input("Engine RPM", value=800.0, min_value=0.0, max_value=10000.0, step=50.0)
            brake = st.selectbox("Brake warning", ["off", "on"])

        include_ai = st.checkbox("Include AI explanation (uses Gemini if configured)", value=True)
        submitted = st.form_submit_button("Analyze Vehicle Health", type="primary")

    if submitted:
        payload = {
            "engine_temperature_c": engine_temp,
            "battery_voltage_v": battery,
            "vehicle_speed_kmh": speed,
            "engine_rpm": rpm,
            "coolant_level": coolant,
            "oil_pressure_status": oil,
            "tire_pressure_psi": tire_pressure,
            "brake_warning": brake == "on",
            "include_ai_explanation": include_ai,
        }
        with st.spinner("Analyzing readings..."):
            resp, err = safe_call(post, "/api/diagnostics/analyze", json=payload, timeout=120)
        if err:
            st.error(err)
        else:
            st.session_state['last_diag'] = resp.get('analysis')

    analysis = st.session_state.get('last_diag')
    if analysis:
        st.markdown("### Results")
        overall = analysis.get('overall_status', 'unknown')
        c1, c2, c3 = st.columns(3)
        with c1:
            card("Overall Status", status_label(overall), "Rule-based summary")
        with c2:
            card("Issues Detected", analysis.get('issue_count', 0), "Parameters outside configured normal range")
        with c3:
            st.markdown("**Status**")
            st.markdown(pill(status_label(overall), overall), unsafe_allow_html=True)

        st.markdown(f"**Summary:** {analysis.get('summary','')}")
        st.caption(analysis.get('disclaimer',''))

        checks = analysis.get('checks', [])
        if checks:
            df = pd.DataFrame([{
                "Parameter": c.get('label') or c.get('parameter'),
                "Value": f"{c.get('value')}{(' ' + c.get('unit')) if c.get('unit') else ''}",
                "Configured threshold": c.get('threshold'),
                "Status": c.get('status'),
                "Possible cause": c.get('possible_cause'),
                "Recommended next step": c.get('recommendation'),
            } for c in checks])
            st.dataframe(df, use_container_width=True, hide_index=True)

            # Chart
            # numeric checks only
            numeric = [c for c in checks if isinstance(c.get('value'), (int,float)) and c.get('parameter') in ['engine_temperature_c','battery_voltage_v','engine_rpm','vehicle_speed_kmh','tire_pressure_psi']]
            if numeric:
                chart_df = pd.DataFrame({"Parameter":[c['label'] for c in numeric], "Value":[c['value'] for c in numeric]})
                fig = px.bar(chart_df, x='Parameter', y='Value', title='Entered Numeric Readings (reference only)', color_discrete_sequence=['#3b82c4'])
                fig.update_layout(plot_bgcolor='#171d25', paper_bgcolor='#171d25', font_color='#eef2f6')
                st.plotly_chart(fig, use_container_width=True)

        if analysis.get('ai_explanation'):
            st.markdown("### AI Explanation (Gemini)")
            st.markdown(analysis['ai_explanation'])
            if analysis.get('ai_error'):
                st.caption(f"AI note: {analysis.get('ai_error')}")
        elif include_ai:
            st.info("No AI explanation returned.")


def page_evaluation():
    page_header("Quality & Tests", "Measure RAG/assistant behavior with a repeatable local test suite.")

    st.markdown(
        "This dashboard shows **measured** results from the local evaluation suite. "
        "Fact-coverage checks use keyword matching as a transparent proxy, not proof of factual correctness."
    )

    summary, err = safe_call(get, "/api/evaluation/summary")
    if err:
        st.error(err)
        summary = {}

    c1, c2, c3 = st.columns(3)
    with c1:
        has = summary.get('has_run')
        card("Last Run", "Available" if has else "None", "Run the suite to generate metrics")
    with c2:
        card("Index Chunks", summary.get('index_size_chunks', 0), "Current RAG index size")
    with c3:
        gem = "Configured" if summary.get('gemini_configured') else "Not configured"
        card("Gemini", gem, "Live generation requires API key")

    if st.button("Run Evaluation Suite", type="primary"):
        with st.spinner("Running evaluation cases... this calls retrieval and (if configured) Gemini for each case."):
            resp, err = safe_call(post, "/api/evaluation/run", timeout=600)
        if err:
            st.error(err)
        else:
            st.success("Evaluation completed.")
            st.session_state['last_eval'] = resp.get('run')
            summary = resp.get('run', summary)

    run = st.session_state.get('last_eval') or (summary if summary.get('has_run') else None)
    if not run:
        st.info("No evaluation run yet. Upload manuals (optional) and click 'Run Evaluation Suite'.")
        st.markdown("#### Test dataset")
        st.caption("The suite uses a fixed set of 20 vehicle-manual-style questions defined in code (app/evaluation/test_dataset.py).")
        return

    # Metrics
    m1, m2, m3, m4 = st.columns(4)
    with m1: card("Cases Passed", f"{run.get('passed_cases',0)}/{run.get('total_cases',0)}", "Based on transparent pass criteria")
    with m2: card("Avg Latency", fmt_ms(run.get('avg_latency_ms')), "End-to-end per case")
    with m3: card("Retrieval Success", f"{(run.get('retrieval_success_rate') or 0)*100:.0f}%" if run.get('retrieval_success_rate') is not None else "-", ">=1 chunk above threshold")
    with m4: card("Citation Coverage", f"{(run.get('citation_coverage') or 0)*100:.0f}%" if run.get('citation_coverage') is not None else "-", "Answers that referenced sources")

    m5, m6, m7, m8 = st.columns(4)
    with m5: card("Avg Retrieval", fmt_ms(run.get('avg_retrieval_ms')), "Vector search time")
    with m6: card("Avg Generation", fmt_ms(run.get('avg_generation_ms')), "Gemini call time")
    with m7: card("Unsupported Ans. Rate", f"{(run.get('unsupported_answer_rate') or 0)*100:.0f}%" if run.get('unsupported_answer_rate') is not None else "-", "Answered 'not enough info' when no sources")
    with m8: card("Median Latency", fmt_ms(run.get('median_latency_ms')), "End-to-end")

    results = run.get('results', [])
    if results:
        st.markdown("### Case Results")
        df = pd.DataFrame([{
            "Case": r.get('case_id'),
            "Question": r.get('question'),
            "Passed": r.get('passed'),
            "Retrieval OK": r.get('retrieval_success'),
            "Citation": r.get('citation_present'),
            "Unsupported": r.get('unsupported_answer'),
            "Fact coverage": r.get('fact_coverage',{}).get('coverage'),
            "Retrieval ms": r.get('retrieval_ms'),
            "Generation ms": r.get('generation_ms'),
            "Total ms": r.get('total_ms'),
            "Mode": r.get('mode'),
            "Error": r.get('error'),
        } for r in results])
        st.dataframe(df, use_container_width=True, hide_index=True)

        # charts
        cA, cB = st.columns(2)
        with cA:
            fig = px.bar(df, x='Case', y='Total ms', color='Passed', title='Latency by Case (ms)',
                         color_discrete_map={True:'#3a9d6b', False:'#d45a5a'})
            fig.update_layout(plot_bgcolor='#171d25', paper_bgcolor='#171d25', font_color='#eef2f6')
            st.plotly_chart(fig, use_container_width=True)
        with cB:
            cov = df['Fact coverage'].fillna(0)
            fig2 = px.bar(df, x='Case', y=cov, title='Fact Keyword Coverage by Case (proxy metric)',
                          color_discrete_sequence=['#3b82c4'])
            fig2.update_layout(plot_bgcolor='#171d25', paper_bgcolor='#171d25', font_color='#eef2f6', yaxis_range=[0,1])
            st.plotly_chart(fig2, use_container_width=True)

        with st.expander("View raw case details"):
            for r in results:
                st.markdown(f"**{r.get('case_id')}**: {r.get('question')}")
                st.write({"passed": r.get('passed'), "mode": r.get('mode'), "error": r.get('error'), "fact_coverage": r.get('fact_coverage')})
                st.markdown("Answer:")
                st.markdown(r.get('actual_answer') or "")
                st.markdown("---")

    notes = run.get('notes') or []
    if notes:
        st.markdown("### Notes / Limitations")
        for n in notes:
            st.write(f"- {n}")


def page_settings():
    page_header("Settings", "Connect your AI key and manage local data stored by this app.")

    flash = st.session_state.pop("settings_flash", None)
    if flash:
        st.success(flash)

    st.markdown("### Gemini connection")
    health, _ = safe_call(get, "/health", timeout=5)
    configured = bool(health and health.get("gemini_configured"))
    model_name = (health or {}).get("gemini_model") or read_env_value("GEMINI_MODEL") or "gemini-2.0-flash"
    st.markdown(
        pill("Connected" if configured else "Key required", "ok" if configured else "warn"),
        unsafe_allow_html=True,
    )
    st.caption(f"Model: {model_name}")

    if configured:
        st.markdown(
            "The assistant uses this key for live responses. The key is stored only in the local "
            "`.env` file and is never displayed in full."
        )
    else:
        st.markdown(
            "DriveIQ does not fabricate AI answers. Paste a Gemini API key to enable the assistant. "
            "Get one from [Google AI Studio](https://aistudio.google.com/apikey)."
        )

    stored_key = read_env_value("GEMINI_API_KEY")
    key_input = st.text_input(
        "Gemini API key",
        type="password",
        placeholder="Paste a key from Google AI Studio",
        help="Saved to the local .env file. Never committed; .env is gitignored.",
        key="settings_gemini_key",
    )
    model_input = st.text_input("Model", value=model_name, key="settings_gemini_model")

    save_col, remove_col, note_col = st.columns([1.1, 1.1, 3])
    with save_col:
        save_key = st.button("Save and reconnect", type="primary", use_container_width=True)
    with remove_col:
        remove_key = st.button("Remove stored key", use_container_width=True)
    with note_col:
        if stored_key:
            st.caption(f"Stored key: {mask_key(stored_key)}")
        else:
            st.caption("No key stored in .env.")

    if save_key:
        key = (key_input or "").strip()
        model = (model_input or "").strip() or "gemini-2.0-flash"
        if len(key) < 20 or any(ch.isspace() for ch in key):
            st.error("That does not look like a complete API key. Paste the full key and try again.")
        else:
            set_env_value("GEMINI_API_KEY", key)
            set_env_value("GEMINI_MODEL", model)
            _, err = safe_call(post, "/api/config/reload", timeout=15)
            if err:
                st.warning(
                    "The key was saved to .env, but the backend did not confirm the reload. "
                    "Restart the backend to apply it."
                )
            else:
                st.session_state["settings_flash"] = (
                    "Gemini key saved and the backend reloaded. Send a test question in AI Vehicle Assistant."
                )
                st.rerun()

    if remove_key:
        set_env_value("GEMINI_API_KEY", "")
        _, err = safe_call(post, "/api/config/reload", timeout=15)
        if err:
            st.warning("The key was removed from .env, but the backend did not confirm the reload. Restart the backend.")
        else:
            st.session_state["settings_flash"] = "Gemini key removed. The assistant will explain that it is not configured."
            st.rerun()

    st.markdown("### Data handling")
    st.markdown(
        """
- **Chat history** is stored locally in a SQLite database (data/driveiq.db).
- **Uploaded manuals** are stored locally in data/manuals/ so they can be managed and re-indexed.
- **Vector index** is stored locally in vector_store/ (FAISS index + metadata).
- **OCR images** are processed in memory for OCR and are not saved permanently by default. Scan metadata (extracted text/confidence) may be stored locally unless cleared.
- **Diagnostics inputs/results** are stored locally for history and metrics.
- No real vehicle connection is made. No government or owner database lookup is performed.
        """
    )

    st.markdown("### Environment configuration")
    st.markdown(
        "The form above writes the key to the local `.env` file and asks the backend to reload it. "
        "You can also edit the file directly and restart the backend:"
    )
    st.code("""# .env (create from .env.example)
GEMINI_API_KEY=your_key_here
GEMINI_MODEL=gemini-2.0-flash
DRIVEIQ_DEMO_MODE=true
""", language="bash")
    st.caption("Never commit your .env file. The API key is used only by the backend.")

    st.markdown("### Data controls")
    c1, c2, c3 = st.columns(3)
    with c1:
        st.markdown("**Chat history**")
        session = st.text_input("Session ID to clear (blank = all)", value=st.session_state.get('session_id','default'), key="clear_chat_session")
        if st.button("Clear chat history"):
            sid = session.strip() or None
            _, err = safe_call(delete, f"/api/chat/history" + (f"?session_id={sid}" if sid else ""))
            if err: st.error(err)
            else:
                st.session_state['chat_messages'] = []
                st.success("Chat history cleared.")
    with c2:
        st.markdown("**Documents and index**")
        if st.button("Delete all documents + clear index"):
            resp, err = safe_call(post, "/api/documents/clear")
            if err: st.error(err)
            else: st.success(f"Cleared. Deleted documents: {resp.get('deleted_documents',0)}")
    with c3:
        st.markdown("**OCR scan data**")
        if st.button("Clear OCR scan history"):
            resp, err = safe_call(post, "/api/ocr/clear")
            if err: st.error(err)
            else: st.success(f"Cleared OCR scans: {resp.get('deleted',0)}")

    st.markdown("### Launch checklist")
    st.markdown(
        """
- [ ] Connect a custom domain
- [x] Add a favicon
- [x] Remove the Made with AI tag
- [x] Add a privacy policy page
- [x] Add a terms and conditions page
        """
    )
    st.caption("This local build is for development/demo use. Complete the checklist before any public launch.")


def page_privacy_policy():
    page_header("Privacy Policy", "How DriveIQ handles data in this local application.")
    st.markdown("""
### Overview
DriveIQ is a local vehicle intelligence demo application. This policy explains what data is handled when you run the application on your machine.

### Data we process
- **Chat messages**: Messages you enter in the assistant are sent to the local backend. If Gemini is configured, prompts and relevant context are sent to the Gemini API to generate a response.
- **Uploaded documents**: PDF manuals you upload are stored locally in data/manuals/ and indexed locally in vector_store/.
- **OCR images**: Images uploaded for plate recognition are processed to extract text. Images are not saved permanently by default; scan metadata may be stored locally.
- **Diagnostics inputs**: Sensor values you enter are stored locally for history and metrics.

### Data storage
Data is stored locally on your machine (SQLite database and local files). DriveIQ does not include a remote application database.

### Third-party services
If you configure GEMINI_API_KEY, requests are sent to Google Gemini to generate AI responses. Your use of Gemini is subject to Google terms and privacy policies.

### Data deletion
You can delete chat history, uploaded documents, vector index data, and OCR scan history from the Settings & Data Controls page.

### Security
- API keys are loaded from environment variables.
- The Settings page can save a key to the local .env file. The key is never displayed in full.
- Do not commit .env files.
- This local demo does not include production authentication or multi-user access controls.

### Contact
For questions about this demo, contact the project maintainer.
""")


def page_terms():
    page_header("Terms and Conditions", "Terms for using this local DriveIQ demo application.")
    st.markdown("""
### Acceptance
By using DriveIQ, you agree to these terms.

### Intended use
DriveIQ is provided as a local demo/portfolio application for informational and development purposes.

### Not professional advice
- DriveIQ is **not** a certified mechanic, diagnostic service, or safety authority.
- Diagnostic outputs are based on user-entered or simulated values and rule-based checks.
- Always consult a qualified professional for vehicle safety, repair, or compliance decisions.

### No real vehicle connection
DriveIQ does not connect to real vehicles, OBD systems, or government vehicle databases.

### AI and OCR limitations
- AI responses may be incorrect or incomplete.
- OCR results may be inaccurate depending on image quality.
- Retrieval similarity scores indicate semantic closeness, not factual certainty.

### User responsibilities
- Do not upload sensitive personal data you do not have the right to process.
- Verify important outputs before acting on them.
- Keep your API keys and local environment secure.

### Availability and changes
This is a local demo and may change without notice.

### Liability
To the maximum extent permitted by applicable law, the project maintainer is not liable for damages arising from use of this demo.
""")


# ---------------- Router ----------------
# nav_override was already applied to the sidebar selection before it rendered.
page = st.session_state.get("nav_page", "Overview")

if page == "Overview":
    page_overview()
elif page == "Ask the Assistant":
    page_chat()
elif page == "Manuals & Documents":
    page_knowledge()
elif page == "Number Plate Scanner":
    page_ocr()
elif page == "Vehicle Health Check":
    page_diagnostics()
elif page == "Quality & Tests":
    page_evaluation()
elif page == "Settings":
    page_settings()
elif page == "Privacy Policy":
    page_privacy_policy()
elif page == "Terms and Conditions":
    page_terms()
else:
    page_overview()



