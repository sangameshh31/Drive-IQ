from __future__ import annotations

import os
import sys
from pathlib import Path

# Ensure project root is importable when running: streamlit run frontend/app.py
ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import json
from html import escape as html_escape
from pathlib import Path

import pandas as pd
import plotly.express as px
import streamlit as st

from frontend.api_client import APIError, delete, get, post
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
    "System",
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
    "System": "System",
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
    st.markdown(
        f'<div class="dq-side-brand">{brand_mark_svg(42)}'
        '<div><div class="dq-side-brand-name">Drive<span>IQ</span></div>'
        '<div class="dq-side-brand-sub">Vehicle telemetry workspace</div></div></div>',
        unsafe_allow_html=True,
    )
    st.markdown('<div class="dq-side-label">Module index</div>', unsafe_allow_html=True)

    page = st.radio(
        "Navigation",
        NAV_PAGES,
        key="nav_page",
        label_visibility="collapsed",
    )

    try:
        sidebar_health = get("/health", timeout=5)
    except Exception:
        sidebar_health = None

    if sidebar_health and sidebar_health.get("status") == "ok":
        api_value = '<strong class="is-ok">ONLINE</strong>'
        if sidebar_health.get("gemini_configured"):
            gemini_value = '<strong class="is-ok">READY</strong>'
        else:
            gemini_value = '<strong class="is-warn">OFFLINE</strong>'
    elif sidebar_health:
        api_value = '<strong class="is-warn">CHECK</strong>'
        gemini_value = '<strong class="is-warn">UNKNOWN</strong>'
    else:
        api_value = '<strong class="is-bad">OFFLINE</strong>'
        gemini_value = '<strong class="is-warn">UNKNOWN</strong>'

    st.markdown(
        '<div class="dq-side-status">'
        '<div class="dq-side-status-title">Live system readout</div>'
        f'<div class="dq-side-status-row"><span>BACKEND API</span>{api_value}</div>'
        f'<div class="dq-side-status-row"><span>GEMINI</span>{gemini_value}</div>'
        '<div class="dq-side-status-row"><span>VEHICLE LINK</span><strong>SIMULATED</strong></div>'
        '</div>'
        '<div class="dq-side-note">No real car is connected. Diagnostic readings are entered or simulated, and every result should be checked before acting on it.</div>',
        unsafe_allow_html=True,
    )


# ---------------- Top bar ----------------

def _submit_global_search() -> None:
    q = (st.session_state.get("global_search") or "").strip()
    if q:
        st.session_state["pending_question"] = q
        st.session_state["nav_override"] = "Ask the Assistant"


with st.container(key="dq_topbar"):
    tb = st.columns([1.45, 3.05, 1.15, 0.9], vertical_alignment="center")
    with tb[0]:
        st.markdown(
            f'<div class="dq-brand">{brand_mark_svg(38)}'
            '<div><div class="dq-brand-name">Drive<span>IQ</span></div>'
            '<div class="dq-brand-tag">Ask / retrieve / scan / diagnose</div></div></div>',
            unsafe_allow_html=True,
        )
    with tb[1]:
        st.text_input(
            "Search or ask",
            placeholder="Ask about a warning light, manual, plate, or reading",
            label_visibility="collapsed",
            key="global_search",
            on_change=_submit_global_search,
        )
    with tb[2]:
        if st.button("Ask a question", use_container_width=True):
            st.session_state["nav_override"] = "Ask the Assistant"
            st.rerun()
    with tb[3]:
        if st.button("System", use_container_width=True):
            st.session_state["nav_override"] = "System"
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


def _section_head(number: str, title: str, note: str, anchor: str = "") -> None:
    id_attr = f' id="{anchor}"' if anchor else ""
    st.markdown(
        f'<div class="dq-section-head"{id_attr}><div>'
        f'<div class="dq-section-kicker">Module {number}</div>'
        f'<div class="dq-section-title">{title}</div></div>'
        f'<div class="dq-section-note">{note}</div></div>',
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
        return "#c14b3f"
    if s in {"warning", "warn", "low"}:
        return "#b7791f"
    if s in {"normal", "ok", "success"}:
        return "#4f7d4a"
    return "#8a8378"


def _spark_bars(latencies: list[dict]) -> str:
    vals = [row.get("latency_ms") for row in latencies if row.get("latency_ms")]
    if not vals:
        return ""
    peak = max(vals) or 1
    vals = list(reversed(vals))[-16:]
    spans = "".join(f'<span style="height:{max(4, round((v / peak) * 44))}px"></span>' for v in vals)
    return f'<div class="dq-spark">{spans}</div>'


def _progress(label: str, fraction: float | None, text: str = "", color: str = "#d98a16") -> str:
    if fraction is None:
        return _row(label, text or "No data", muted=True)
    pct = max(0.0, min(1.0, float(fraction))) * 100
    shown = text or f"{pct:.0f}%"
    return (
        f'<div class="dq-bar-row"><span class="dq-bar-label">{label}</span>'
        f'<div class="dq-bar-track"><div class="dq-bar-fill" style="width:{pct:.1f}%;background:{color}"></div></div>'
        f'<span class="dq-bar-value">{shown}</span></div>'
    )



def _cap_icon(kind: str) -> str:
    paths = {
        "assistant": '<path d="M4 5h16v11H9l-5 4V5z"/><path d="M8 9h8M8 12h5"/>',
        "manual": '<path d="M5 4h13v16H5z"/><path d="M8 4v16M11 8h4M11 12h4"/>',
        "diagnostics": '<path d="M4 18a8 8 0 1 1 16 0"/><path d="M12 18l4-7"/><circle cx="12" cy="18" r="1.4"/><path d="M4 18h2M18 18h2M12 8v2"/>',
        "plate": '<rect x="3" y="7" width="18" height="10"/><path d="M7 11v2M11 11v2M15 11v2M19 11v2"/>',
        "ocr": '<path d="M5 4h14v16H5z"/><path d="M8 8h8M8 12h8M8 16h5"/>',
    }
    return (
        '<span class="dq-cap-icon" aria-hidden="true">'
        f'<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" '
        f'stroke-linecap="round" stroke-linejoin="round">{paths[kind]}</svg></span>'
    )


def page_overview():
    metrics, err = safe_call(get, "/api/metrics")
    health, health_err = safe_call(get, "/health")
    if err:
        banner(
            "The frontend cannot reach the DriveIQ backend, so live status and activity are unavailable. "
            f"Open System for the current connection state. Details: {err}",
            "danger",
        )
        metrics = {}

    diag = (metrics or {}).get("latest_diagnostic") or {}
    checks = diag.get("checks") or []
    readings = diag.get("readings") or {}
    docs = metrics.get("documents_indexed", 0)
    questions = metrics.get("questions_asked", 0)
    backend_online = bool(health and health.get("status") == "ok")
    gemini_ready = bool(health and health.get("gemini_configured"))
    model_name = html_escape(str((health or {}).get("gemini_model") or "Not reported"))
    service_name = html_escape(str((health or {}).get("service") or "driveiq-api"))
    service_version = html_escape(str((health or {}).get("version") or "Not reported"))
    demo_mode = "Demo data" if (health or {}).get("demo_mode", True) else "Configured data"

    hero_left, hero_right = st.columns([0.96, 1.34], gap="large", vertical_alignment="center")
    with hero_left:
        st.markdown(
            '<div class="dq-hero-copy">'
            '<div class="dq-kicker">DriveIQ / Automotive intelligence</div>'
            '<div class="dq-title">Understand your vehicle. '
            '<span class="dq-title-accent">Before it tells you something is wrong.</span></div>'
            '<p class="dq-subtitle">One intelligent platform for vehicle diagnostics, manual intelligence '
            'and AI-powered automotive insights.</p>'
            '<div class="dq-cta-row">'
            '<a class="dq-cta" href="#driveiq-capabilities">Explore DriveIQ</a>'
            '<a class="dq-cta dq-cta-secondary" href="#driveiq-how">Discover Features</a>'
            '</div>'
            '<div class="dq-hero-meta"><span>Page-cited manuals</span><span>Plate OCR</span>'
            '<span>Transparent diagnostic rules</span></div>'
            '</div>',
            unsafe_allow_html=True,
        )

    with hero_right:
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
        overall = diag.get("overall_status")
        map_state = status_label(overall) if overall else "No diagnostic run yet"
        backend_dot = "is-ok" if backend_online else "is-bad"
        gemini_dot = "is-ok" if gemini_ready else "is-warn"
        manual_dot = "is-ok" if docs else "is-info"
        st.markdown(
            '<div class="dq-vehicle-panel">'
            f'<div class="dq-map-frame-head"><span>Vehicle status map / {view}</span>'
            f'<strong>{html_escape(str(map_state))}</strong></div>'
            f'<div class="dq-canvas">{hero}</div>'
            '<div class="dq-map-frame-foot"><span>Source: latest stored diagnostic</span>'
            '<span>Simulated readings, no OBD link</span></div></div>'
            '<div class="dq-status-grid">'
            f'<div class="dq-status-tile"><div class="dq-status-tile-top"><span>Backend API</span>'
            f'<span class="dq-status-dot {backend_dot}"></span></div>'
            f'<div class="dq-status-value">{"Connected" if backend_online else "Not connected"}</div>'
            f'<div class="dq-status-note">{service_name} / version {service_version}</div></div>'
            f'<div class="dq-status-tile"><div class="dq-status-tile-top"><span>Gemini assistant</span>'
            f'<span class="dq-status-dot {gemini_dot}"></span></div>'
            f'<div class="dq-status-value">{"Ready" if gemini_ready else "Offline"}</div>'
            f'<div class="dq-status-note">{model_name if gemini_ready else "Configured only in the backend"}</div></div>'
            f'<div class="dq-status-tile"><div class="dq-status-tile-top"><span>Manual index</span>'
            f'<span class="dq-status-dot {manual_dot}"></span></div>'
            f'<div class="dq-status-value">{docs} manual(s)</div>'
            f'<div class="dq-status-note">{metrics.get("total_chunks", 0)} indexed chunks for cited answers</div></div>'
            '<div class="dq-status-tile"><div class="dq-status-tile-top"><span>Vehicle connection</span>'
            '<span class="dq-status-dot is-info"></span></div>'
            f'<div class="dq-status-value">{demo_mode}</div>'
            '<div class="dq-status-note">Entered or simulated readings only</div></div>'
            '</div>',
            unsafe_allow_html=True,
        )
        if not diag:
            st.caption("Run a health check to update the vehicle map from a stored diagnostic result.")

    _section_head(
        "01",
        "Capabilities",
        "Five connected tools, presented as one workspace. Every result shows its source, method, or limit instead of asking for blind trust.",
        anchor="driveiq-capabilities",
    )

    capabilities = [
        (
            "assistant",
            "AI Vehicle Assistant",
            "Gemini with manual context",
            "Ask what a warning light means, what to check first, or how a system works. When the manual index contains a relevant passage, the answer shows the document and page it used.",
            "Open assistant",
            "start_chat",
            "Ask the Assistant",
            True,
            [0.55, 0.65, 2.25, 3.1, 1.35],
        ),
        (
            "manual",
            "Intelligent Manual Search",
            "PDF, embeddings, FAISS",
            "Upload a vehicle manual once. DriveIQ extracts page text, builds a searchable vector index, and lets you inspect retrieval before relying on an answer.",
            "Upload a manual",
            "start_doc",
            "Manuals & Documents",
            False,
            [0.55, 0.65, 2.7, 2.65, 1.35],
        ),
        (
            "diagnostics",
            "Vehicle Diagnostics",
            "Transparent rule engine",
            "Enter temperature, voltage, pressure, coolant, oil, and brake-warning states. Clear thresholds turn simulated readings into findings with possible causes and next steps.",
            "Run check",
            "start_diag",
            "Vehicle Health Check",
            False,
            [0.55, 0.65, 2.05, 3.3, 1.35],
        ),
        (
            "plate",
            "License Plate Recognition",
            "Image to plate text",
            "Upload a vehicle photo and extract the registration plate. The result keeps raw text, normalized plate, validation state, and processing detail visible.",
            "Scan plate",
            "start_ocr",
            "Number Plate Scanner",
            False,
            [0.55, 0.65, 2.85, 2.5, 1.35],
        ),
        (
            "ocr",
            "OCR Intelligence",
            "Validation, not guessing",
            "Plate text is checked against the expected format and reported as verified or unverified. DriveIQ does not perform owner lookup and does not hide OCR uncertainty.",
            "Open OCR",
            "start_ocr_detail",
            "Number Plate Scanner",
            False,
            [0.55, 0.65, 2.25, 3.1, 1.35],
        ),
    ]

    for index, (icon, title, meta, copy, button, key, target, primary, widths) in enumerate(capabilities, start=1):
        with st.container(key=f"dq_cap_{index}"):
            cols = st.columns(widths, gap="medium", vertical_alignment="center")
            with cols[0]:
                st.markdown(f'<div class="dq-cap-number">{index:02d}</div>', unsafe_allow_html=True)
            with cols[1]:
                st.markdown(_cap_icon(icon), unsafe_allow_html=True)
            with cols[2]:
                st.markdown(
                    f'<div class="dq-cap-title">{title}</div><div class="dq-cap-meta">{meta}</div>',
                    unsafe_allow_html=True,
                )
            with cols[3]:
                st.markdown(f'<div class="dq-cap-copy">{copy}</div>', unsafe_allow_html=True)
            with cols[4]:
                if st.button(button, key=key, use_container_width=True, type="primary" if primary else "secondary"):
                    st.session_state["nav_override"] = target
                    st.rerun()

    _section_head(
        "02",
        "How it works",
        "A short path from a manual, photo, question, or set of readings to an answer you can inspect.",
        anchor="driveiq-how",
    )
    st.markdown(
        '<div class="dq-how-grid">'
        '<div class="dq-how-step"><div class="dq-how-number">01</div>'
        '<div class="dq-how-title">Add the source</div>'
        '<div class="dq-how-copy">Upload a PDF manual, choose a plate image, ask a question, or enter vehicle readings.</div></div>'
        '<div class="dq-how-step"><div class="dq-how-number">02</div>'
        '<div class="dq-how-title">DriveIQ processes it</div>'
        '<div class="dq-how-copy">The backend extracts and indexes manual pages, reads plate text, or applies diagnostic thresholds.</div></div>'
        '<div class="dq-how-step"><div class="dq-how-number">03</div>'
        '<div class="dq-how-title">Ask or run a check</div>'
        '<div class="dq-how-copy">Use the assistant with retrieved context, test manual search, scan a plate, or analyze entered readings.</div></div>'
        '<div class="dq-how-step"><div class="dq-how-number">04</div>'
        '<div class="dq-how-title">Review the evidence</div>'
        '<div class="dq-how-copy">See page citations, retrieval detail, validation state, findings, and the limits attached to each result.</div></div>'
        '</div>',
        unsafe_allow_html=True,
    )

    _section_head(
        "03",
        "Live workspace",
        "This is the actual deployed product state, not a marketing mockup. Counts and panels below come from backend records.",
    )
    activity_col, note_col = st.columns([1.35, 1], gap="medium")
    with activity_col:
        _panel(
            "Activity ledger",
            f'<div class="dq-row"><span class="dq-row-label">Questions asked</span><span class="dq-row-value">{questions}</span></div>'
            f'<div class="dq-row"><span class="dq-row-label">Manuals indexed</span><span class="dq-row-value">{docs}</span></div>'
            f'<div class="dq-row"><span class="dq-row-label">Diagnostic runs</span><span class="dq-row-value">{metrics.get("diagnostics_runs", 0)}</span></div>'
            f'<div class="dq-row"><span class="dq-row-label">Plate scans</span><span class="dq-row-value">{metrics.get("ocr_scans", 0)}</span></div>',
            "Measured",
        )
    with note_col:
        _panel(
            "Configuration boundary",
            '<div class="dq-small">Gemini is configured only in the Render backend environment. '
            'This frontend never asks for or stores an API key. Open System to inspect the live model and service state.</div>',
            "Read only",
        )

    _section_head(
        "04",
        "Product analytics",
        "Real activity from this DriveIQ backend. Empty panels stay empty until the matching tool has actually run.",
    )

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
        _panel("Assistant activity", body, "04A / Measured")

    with c2:
        speed = readings.get("vehicle_speed_kmh")
        rpm = readings.get("engine_rpm")
        if speed is None and rpm is None:
            body = '<div class="dq-empty">No readings yet. Run a health check to populate the instrument cluster.</div>'
        else:
            body = (
                '<div class="dq-gauge-grid">'
                + gauge_svg(speed, 220, "Speed", "km/h", "#d98a16")
                + gauge_svg(rpm, 8000, "RPM", "rev/min", "#2f7f76")
                + "</div>"
            )
            body += _row("Engine temperature", _fmt_num(readings.get("engine_temperature_c"), "C"))
            body += _row("Battery voltage", _fmt_num(readings.get("battery_voltage_v"), "V"))
            body += _row("Tire pressure", _fmt_num(readings.get("tire_pressure_psi"), "PSI"))
        _panel("Instrument cluster", body, "04B / Latest")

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
            body += '<div class="dq-empty">No diagnostic run yet. Open Vehicle Health Check and analyze entered readings.</div>'
        _panel("System findings", body, f"04C / {status_label(overall) if overall else 'No data'}")

    c4, c5, c6 = st.columns(3, gap="medium")
    with c4:
        eval_run = metrics.get("latest_evaluation") or {}
        body = f'<div class="dq-big">{metrics.get("documents_indexed", 0)}<small>documents indexed</small></div>'
        body += _row("Vector chunks", metrics.get("total_chunks", 0))
        body += _progress("Retrieval success", eval_run.get("retrieval_success_rate"))
        body += _progress("Citation coverage", eval_run.get("citation_coverage"))
        if not eval_run:
            body += '<div class="dq-small">Run the evaluation suite to measure retrieval quality.</div>'
        _panel("Knowledge base", body, "04D / RAG")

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
        _panel("Evaluation", body, "04E / Benchmark")

    with c6:
        scans = metrics.get("recent_scans") or []
        body = f'<div class="dq-big">{metrics.get("ocr_scans", 0)}<small>plate scans</small></div>'
        if scans:
            for s in scans[:4]:
                plate = s.get("normalized_plate") or s.get("extracted_text") or "No text"
                kind = "valid format" if s.get("is_valid_plate") else "unverified"
                body += _row(plate, kind, muted=not s.get("is_valid_plate"))
        else:
            body += '<div class="dq-empty">No scans yet. Upload a vehicle image in Number Plate Scanner.</div>'
        _panel("Plate recognition", body, "04F / OCR")

    st.markdown("")
    st.caption(
        "DriveIQ provides informational assistance only. Diagnostics are rule-based on simulated inputs, "
        "OCR can be wrong, and the assistant is not a certified mechanic."
    )

    st.markdown(
        '<footer class="dq-footer">'
        '<div class="dq-footer-brand">Drive<span>IQ</span></div>'
        '<div class="dq-footer-copy">Vehicle diagnostics, manual intelligence, plate recognition, and AI-powered automotive insights in one inspectable workspace.</div>'
        '</footer>',
        unsafe_allow_html=True,
    )
    footer_cols = st.columns([1, 1, 1, 1, 1.25], gap="small")
    footer_nav = [
        ("Overview", "Overview", "footer_overview"),
        ("Assistant", "Ask the Assistant", "footer_assistant"),
        ("Manuals", "Manuals & Documents", "footer_manuals"),
        ("System", "System", "footer_system"),
    ]
    for col, (label, target, key) in zip(footer_cols, footer_nav):
        with col:
            if st.button(label, key=key, use_container_width=True):
                st.session_state["nav_override"] = target
                st.rerun()
    with footer_cols[4]:
        st.link_button(
            "GitHub project",
            "https://github.com/sangameshh31/Drive-IQ",
            use_container_width=True,
        )
    st.markdown(
        '<div class="dq-footer-meta"><span>© 2026 DriveIQ</span>'
        '<span>Informational demo. No real vehicle connection.</span>'
        '<span>Built with FastAPI, Streamlit, Gemini, FAISS, and OCR.</span></div>',
        unsafe_allow_html=True,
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
        pill("AI assistant ready" if configured else "AI assistant offline", "ok" if configured else "warn")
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
            with st.popover("Conversation controls", use_container_width=True):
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
                '<div class="dq-setup-title">Assistant offline at the backend</div>'
                '<div class="dq-setup-body">DriveIQ does not simulate an AI answer when Gemini is not configured. '
                'Manual indexing, plate OCR, and rule-based diagnostics can still run without it.</div>'
                '<div class="dq-setup-steps">OPERATOR ACTION: SET GEMINI_API_KEY IN THE RENDER BACKEND ENVIRONMENT, '
                'REDEPLOY THE BACKEND, THEN REFRESH THIS PAGE. NEVER ENTER THE KEY IN THIS FRONTEND.</div>'
                '</div>',
                unsafe_allow_html=True,
            )
            if pending:
                st.info(f"Queued question: {pending}")
                st.caption("It will be sent automatically after the backend reports Gemini as configured.")
            cta = st.columns([1.15, 2.6])
            with cta[0]:
                if st.button("Open System", type="primary", use_container_width=True):
                    st.session_state["nav_override"] = "System"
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
            st.chat_input("Assistant unavailable until backend Gemini is configured", disabled=True)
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
            body = '<div class="dq-empty">No evaluation run yet. Measure latency, retrieval success and citation coverage on the Quality & Tests page.</div>'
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
        st.caption("The backend extracts PDF text, chunks it by page, embeds each chunk, and indexes the vectors in FAISS.")
        upload = st.file_uploader("Choose a PDF manual", type=["pdf"], accept_multiple_files=False)
        if upload is not None:
            st.write(f"Selected: **{upload.name}** ({round(upload.size/1024,1)} KB)")
            if st.button("Upload and Index", type="primary"):
                with st.spinner("Extracting, chunking, and embedding the manual..."):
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
4. **Embed** chunks using the backend embedding provider.
5. **Index** vectors in FAISS for similarity search.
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
                with st.spinner("Reading the plate image..."):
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
            engine_temp = st.number_input("Engine temperature (°C)", value=90.0, min_value=0.0, max_value=200.0, step=1.0)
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
            # The vehicle model/status panel renders above the form, so rerun
            # once to refresh it with the result just stored in session state.
            st.rerun()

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
                fig = px.bar(chart_df, x='Parameter', y='Value', title='Entered Numeric Readings (reference only)', color_discrete_sequence=['#d98a16'])
                fig.update_layout(plot_bgcolor='#fffdf8', paper_bgcolor='#fffdf8', font_color='#1c1b17')
                st.plotly_chart(fig, use_container_width=True)

        if analysis.get('ai_explanation'):
            st.markdown("### AI Explanation (Gemini)")
            st.markdown(analysis['ai_explanation'])
            if analysis.get('ai_error'):
                st.caption(f"AI note: {analysis.get('ai_error')}")
        elif include_ai:
            st.info("No AI explanation returned.")


def page_evaluation():
    page_header("Quality & Tests", "Measure retrieval and assistant behavior with a repeatable backend test suite.")

    st.markdown(
        "This dashboard shows **measured** results from the backend evaluation suite. "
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
        card("Gemini", gem, "Configured in the backend environment")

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
                         color_discrete_map={True:'#4f7d4a', False:'#c14b3f'})
            fig.update_layout(plot_bgcolor='#fffdf8', paper_bgcolor='#fffdf8', font_color='#1c1b17')
            st.plotly_chart(fig, use_container_width=True)
        with cB:
            cov = df['Fact coverage'].fillna(0)
            fig2 = px.bar(df, x='Case', y=cov, title='Fact Keyword Coverage by Case (proxy metric)',
                          color_discrete_sequence=['#d98a16'])
            fig2.update_layout(plot_bgcolor='#fffdf8', paper_bgcolor='#fffdf8', font_color='#1c1b17', yaxis_range=[0,1])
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


def page_system():
    page_header(
        "System",
        "Read-only service state for this deployed DriveIQ workspace. Configuration belongs to the backend operator, not this public frontend.",
    )

    health, health_err = safe_call(get, "/health", timeout=8)
    metrics, metrics_err = safe_call(get, "/api/metrics", timeout=8)
    documents, documents_err = safe_call(get, "/api/documents", timeout=8)
    metrics = metrics or {}
    documents = documents or {}

    backend_online = bool(health and health.get("status") == "ok")
    gemini_ready = bool(health and health.get("gemini_configured"))
    model_name = html_escape(str((health or {}).get("gemini_model") or "Not reported"))
    service_name = html_escape(str((health or {}).get("service") or "driveiq-api"))
    service_version = html_escape(str((health or {}).get("version") or "Not reported"))
    demo_mode = "Demo data" if (health or {}).get("demo_mode", True) else "Configured data"

    if health_err:
        banner(f"The backend health check could not be completed. Details: {health_err}", "danger")

    status_cols = st.columns(4, gap="medium")
    with status_cols[0]:
        card("Backend API", "Online" if backend_online else "Offline", service_name)
    with status_cols[1]:
        card("Gemini", "Ready" if gemini_ready else "Offline", model_name)
    with status_cols[2]:
        card("Manual index", documents.get("total", metrics.get("documents_indexed", 0)), f"{documents.get('index_size_chunks', metrics.get('total_chunks', 0))} indexed chunks")
    with status_cols[3]:
        card("Vehicle link", "Simulated", demo_mode)

    _section_head(
        "07",
        "Service readout",
        "These values are reported by the backend health and metrics endpoints at page load.",
    )
    left, right = st.columns(2, gap="medium")
    with left:
        body = _row("Service", service_name)
        body += _row("Version", service_version)
        body += _row("Health status", (health or {}).get("status", "unavailable"))
        body += _row("Gemini configured", "Yes" if gemini_ready else "No")
        body += _row("Gemini model", model_name)
        body += _row("Demo mode", "Yes" if (health or {}).get("demo_mode", True) else "No")
        _panel("Backend", body, "Health endpoint")

    with right:
        body = _row("Questions asked", metrics.get("questions_asked", 0))
        body += _row("Manuals indexed", metrics.get("documents_indexed", 0))
        body += _row("Vector chunks", metrics.get("total_chunks", 0))
        body += _row("Diagnostic runs", metrics.get("diagnostics_runs", 0))
        body += _row("Plate scans", metrics.get("ocr_scans", 0))
        body += _row("Average response", fmt_ms(metrics.get("average_response_latency_ms")))
        _panel("Activity", body, "Metrics endpoint")

    if metrics_err or documents_err:
        details = metrics_err or documents_err
        st.caption(f"Some activity data could not be loaded: {details}")

    _section_head(
        "08",
        "Configuration boundary",
        "The frontend is a client. Secrets, model access, storage, and destructive administration stay outside it.",
    )
    c1, c2, c3 = st.columns(3, gap="medium")
    with c1:
        _panel(
            "Gemini access",
            '<div class="dq-small">The Gemini API key belongs only in the Render backend environment as '
            '<strong>GEMINI_API_KEY</strong>. This page does not accept, display, transmit, or store a key.</div>',
            "Backend only",
        )
    with c2:
        _panel(
            "Stored data",
            '<div class="dq-small">The backend stores chat records, uploaded manual files, the FAISS index, '
            'diagnostic records, and OCR scan metadata needed by the demo. Free-tier storage may be cleared when the service restarts or redeploys.</div>',
            "Ephemeral demo",
        )
    with c3:
        _panel(
            "Data controls",
            '<div class="dq-small">Bulk deletion and configuration changes are operator tasks. They are intentionally '
            'not exposed in this public frontend.</div>',
            "Read only",
        )

    st.markdown("")
    banner(
        "DriveIQ has no real vehicle or OBD connection. Diagnostic results come from entered or simulated readings, "
        "OCR can misread a plate, and assistant answers require human checking for safety-critical decisions.",
        "warn",
    )

def page_privacy_policy():
    page_header("Privacy Policy", "How DriveIQ handles data in this deployed demo.")
    st.markdown("""
### Overview
DriveIQ is a deployed vehicle intelligence demo. This policy explains what data the frontend sends to its backend and which external service may process it.

### Data we process
- **Chat messages**: Messages you enter in the assistant are sent to the DriveIQ backend. If Gemini is configured, prompts and relevant context are sent to the Gemini API to generate a response.
- **Uploaded documents**: PDF manuals you upload are stored by the backend and indexed for retrieval.
- **OCR images**: Images uploaded for plate recognition are sent to the backend for text extraction. Scan metadata may be stored by the backend.
- **Diagnostics inputs**: Values you enter are stored by the backend for history and metrics.

### Data storage
Demo data is stored by the backend service. On free-tier hosting, stored files and indexes may be cleared when the service restarts or redeploys.

### Third-party services
When the backend operator has configured Gemini, assistant prompts and relevant manual context are sent to Google Gemini to generate AI responses. Your use of Gemini is subject to Google terms and privacy policies.

### Data deletion
Bulk deletion is handled by the project operator. Do not upload sensitive personal documents to this public demo.

### Security
- API keys are loaded from environment variables.
- The Gemini key is configured only in the backend environment and is never requested by this frontend.
- This demo does not include production authentication or multi-user access controls.

### Contact
For questions about this demo, contact the project maintainer.
""")


def page_terms():
    page_header("Terms and Conditions", "Terms for using this deployed DriveIQ demo.")
    st.markdown("""
### Acceptance
By using DriveIQ, you agree to these terms.

### Intended use
DriveIQ is provided as a deployed demo and portfolio application for informational and development purposes.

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
- Do not enter API keys or sensitive personal data into this frontend.

### Availability and changes
This is a demo service and may change or lose stored demo data without notice.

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
elif page == "System":
    page_system()
elif page == "Privacy Policy":
    page_privacy_policy()
elif page == "Terms and Conditions":
    page_terms()
else:
    page_overview()



