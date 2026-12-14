from __future__ import annotations

import math
from typing import Any

import streamlit as st


# ---------------------------------------------------------------- basics

def load_css() -> None:
    from pathlib import Path

    css_path = Path(__file__).resolve().parents[1] / "styles" / "main.css"
    if css_path.exists():
        st.markdown(f"<style>{css_path.read_text(encoding='utf-8')}</style>", unsafe_allow_html=True)


def card(title: str, value: Any, note: str = "") -> None:
    note_html = f'<div class="dq-card-note">{note}</div>' if note else ""
    st.markdown(
        f"""
        <div class="dq-card">
          <div class="dq-card-title">{title}</div>
          <div class="dq-card-value">{value}</div>
          {note_html}
        </div>
        """,
        unsafe_allow_html=True,
    )


def pill(text: str, kind: str = "info") -> str:
    cls = {
        "ok": "dq-pill-ok",
        "success": "dq-pill-ok",
        "normal": "dq-pill-ok",
        "warn": "dq-pill-warn",
        "warning": "dq-pill-warn",
        "high_risk": "dq-pill-bad",
        "bad": "dq-pill-bad",
        "critical": "dq-pill-bad",
        "error": "dq-pill-bad",
        "info": "dq-pill-info",
    }.get(kind, "dq-pill-info")
    return f'<span class="dq-pill {cls}">{text}</span>'


def banner(message: str, kind: str = "info") -> None:
    cls = {"warn": "dq-banner-warn", "danger": "dq-banner-danger", "info": "dq-banner-info"}.get(kind, "dq-banner-info")
    st.markdown(f'<div class="dq-banner {cls}">{message}</div>', unsafe_allow_html=True)


def page_header(title: str, subtitle: str = "") -> None:
    st.markdown('<div class="dq-kicker">DriveIQ / Workstation</div>', unsafe_allow_html=True)
    st.markdown(f'<div class="dq-page-title">{title}</div>', unsafe_allow_html=True)
    if subtitle:
        st.markdown(f'<p class="dq-page-sub">{subtitle}</p>', unsafe_allow_html=True)


def status_label(status: str) -> str:
    mapping = {
        "ok": "Operational",
        "normal": "Normal",
        "warning": "Warning",
        "high_risk": "High Risk",
        "critical": "Critical",
        "unknown": "No data",
        "low": "Low",
        "high": "High",
    }
    return mapping.get(status, status.replace("_", " ").title())


def fmt_ms(ms: Any) -> str:
    if ms is None:
        return "-"
    try:
        return f"{float(ms):.0f} ms"
    except Exception:
        return str(ms)


def _status_color(status: str) -> str:
    s = (status or "").lower()
    if s in {"critical", "high", "high_risk", "bad", "error"}:
        return "#c14b3f"
    if s in {"warning", "warn", "low"}:
        return "#b7791f"
    if s in {"normal", "ok", "success"}:
        return "#4f7d4a"
    return "#8a8378"


def _fmt_reading(value: Any, unit: str = "") -> str:
    if value is None or value == "":
        return "No data"
    try:
        v = float(value)
    except Exception:
        return f"{value}"
    if abs(v) >= 100 or v.is_integer():
        num = f"{v:.0f}"
    else:
        num = f"{v:.1f}"
    return f"{num} {unit}".strip()


# ---------------------------------------------------------------- brand mark

def brand_mark_svg(size: int = 30) -> str:
    return f"""
<svg width="{size}" height="{size}" viewBox="0 0 64 64" xmlns="http://www.w3.org/2000/svg" aria-hidden="true">
  <rect width="64" height="64" rx="8" fill="#fffdf8" stroke="#c8bda9" stroke-width="2"/>
  <path d="M15 39l4-13c1-4 4-6 8-6h10c4 0 7 2 8 6l4 13v7h-6v-4H21v4h-6v-7z" fill="#d98a16"/>
  <path d="M25 24h14l3 8H22l3-8z" fill="#fffdf8"/>
  <rect x="18" y="36" width="8" height="4" fill="#fffdf8"/>
  <rect x="38" y="36" width="8" height="4" fill="#fffdf8"/>
  <rect x="20" y="43" width="7" height="7" fill="#1c1b17"/>
  <rect x="37" y="43" width="7" height="7" fill="#1c1b17"/>
  <path d="M12 14h8M44 14h8" stroke="#1c1b17" stroke-width="2.5"/>
</svg>
"""

# ---------------------------------------------------------------- gauges

def gauge_svg(
    value: Any,
    max_value: float,
    label: str,
    unit: str,
    color: str = "#d98a16",
    width: int = 180,
    height: int = 120,
) -> str:
    cx, cy, r = width / 2, height - 24, min(width / 2 - 18, height - 46)
    has_value = value is not None
    try:
        v = float(value)
    except Exception:
        v = 0.0
        has_value = False
    frac = max(0.0, min(1.0, v / max_value)) if max_value else 0.0

    theta = math.pi * (1 - frac)
    ex = cx + r * math.cos(theta)
    ey = cy - r * math.sin(theta)

    arc_bg = f"M {cx - r} {cy} A {r} {r} 0 0 1 {cx + r} {cy}"
    if frac <= 0.0001:
        arc_value = ""
    else:
        large = 1 if frac > 0.5 else 0
        arc_value = f'<path d="M {cx - r} {cy} A {r} {r} 0 {large} 1 {ex:.2f} {ey:.2f}" fill="none" stroke="{color}" stroke-width="8" stroke-linecap="square"/>'

    tick_parts = []
    for tick_frac in (0.0, 0.25, 0.5, 0.75, 1.0):
        tick_theta = math.pi * (1 - tick_frac)
        x1 = cx + (r + 8) * math.cos(tick_theta)
        y1 = cy - (r + 8) * math.sin(tick_theta)
        x2 = cx + (r + 13) * math.cos(tick_theta)
        y2 = cy - (r + 13) * math.sin(tick_theta)
        tick_parts.append(
            f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" stroke="#c8bda9" stroke-width="2"/>'
        )
    ticks = "".join(tick_parts)

    display = _fmt_reading(value, "") if has_value else "--"
    return f"""
<svg viewBox="0 0 {width} {height}" width="100%" xmlns="http://www.w3.org/2000/svg" role="img" aria-label="{label} gauge">
  <path d="{arc_bg}" fill="none" stroke="#e8dfcf" stroke-width="8" stroke-linecap="square"/>
  {ticks}
  {arc_value}
  <text x="{cx}" y="{cy - 26}" text-anchor="middle" font-family="Inter, Arial, sans-serif" font-size="30" font-weight="700" fill="#1c1b17">{display}</text>
  <text x="{cx}" y="{cy - 8}" text-anchor="middle" font-family="Inter, Arial, sans-serif" font-size="11" fill="#7c766b">{unit}</text>
  <text x="{cx}" y="{cy + 18}" text-anchor="middle" font-family="Inter, Arial, sans-serif" font-size="11" letter-spacing="1.2" fill="#7c766b">{label.upper()}</text>
</svg>
"""


# ---------------------------------------------------------------- exterior hero

def _callout_svg(x: int, y: int, w: int, h: int, label: str, value: str, sub: str, color: str) -> str:
    return f"""
<g>
  <rect x="{x}" y="{y}" width="{w}" height="{h}" rx="6" fill="#fbf8f1" stroke="#d8d0c2"/>
  <rect x="{x}" y="{y}" width="3" height="{h}" rx="6" fill="{color}"/>
  <text x="{x + 16}" y="{y + 23}" font-family="Inter, Arial, sans-serif" font-size="10" letter-spacing="1.6" fill="#7c766b">{label}</text>
  <text x="{x + 16}" y="{y + 50}" font-family="Inter, Arial, sans-serif" font-size="21" font-weight="700" fill="#1c1b17">{value}</text>
  <circle cx="{x + 20}" cy="{y + 70}" r="4" fill="{color}"/>
  <text x="{x + 32}" y="{y + 74}" font-family="Inter, Arial, sans-serif" font-size="11" fill="#7c766b">{sub}</text>
</g>"""


def _legend_svg(x: int, y: int, w: int) -> str:
    items = [
        ("#5b8a52", "Normal"),
        ("#d98a16", "Warning"),
        ("#c14b3f", "Critical"),
        ("#8a8378", "No data"),
    ]
    rows = []
    for i, (color, label) in enumerate(items):
        yy = y + 34 + i * 20
        rows.append(
            f'<circle cx="{x + 18}" cy="{yy - 4}" r="4.5" fill="{color}"/>'
            f'<text x="{x + 32}" y="{yy}" font-family="Inter, Arial, sans-serif" font-size="11" fill="#4c4841">{label}</text>'
        )
    return f"""
<g>
  <rect x="{x}" y="{y}" width="{w}" height="118" rx="6" fill="#fbf8f1" stroke="#d8d0c2"/>
  <text x="{x + 16}" y="{y + 22}" font-family="Inter, Arial, sans-serif" font-size="10" letter-spacing="1.6" fill="#7c766b">STATUS LEGEND</text>
  {''.join(rows)}
</g>"""


def exterior_hero_svg(checks: list[dict[str, Any]] | None = None, readings: dict[str, Any] | None = None) -> str:
    checks = checks or []
    readings = readings or {}
    by_param = {c.get("parameter"): c for c in checks}

    def status_of(param: str) -> str:
        c = by_param.get(param)
        return (c or {}).get("status", "unknown")

    def value_of(param: str, unit: str) -> str:
        c = by_param.get(param)
        v = (c or {}).get("value")
        if v is None:
            v = readings.get(param)
        return _fmt_reading(v, unit)

    engine_s = status_of("engine_temperature_c")
    battery_s = status_of("battery_voltage_v")
    tires_s = status_of("tire_pressure_psi")
    brakes_s = status_of("brake_warning")
    oil_s = status_of("oil_pressure_status")

    engine_c = _status_color(engine_s)
    battery_c = _status_color(battery_s)
    tires_c = _status_color(tires_s)
    brakes_c = _status_color(brakes_s)
    oil_c = _status_color(oil_s)

    engine_sub = status_label(engine_s)
    battery_sub = status_label(battery_s)
    tires_sub = status_label(tires_s)
    brakes_sub = status_label(brakes_s)

    # zone markers on the car
    zones = f"""
  <rect x="520" y="168" width="52" height="44" rx="6" fill="{engine_c}" fill-opacity="0.16" stroke="{engine_c}" stroke-width="1.6"/>
  <text x="531" y="194" font-family="Inter, Arial, sans-serif" font-size="10" font-weight="700" fill="#1c1b17">ENG</text>
  <rect x="630" y="168" width="52" height="44" rx="6" fill="{battery_c}" fill-opacity="0.16" stroke="{battery_c}" stroke-width="1.6"/>
  <text x="641" y="194" font-family="Inter, Arial, sans-serif" font-size="10" font-weight="700" fill="#1c1b17">BAT</text>
  <circle cx="466" cy="341" r="12" fill="none" stroke="{tires_c}" stroke-width="2.5"/>
  <circle cx="734" cy="341" r="12" fill="none" stroke="{tires_c}" stroke-width="2.5"/>
  <rect x="556" y="362" width="88" height="26" rx="6" fill="{brakes_c}" fill-opacity="0.16" stroke="{brakes_c}" stroke-width="1.6"/>
  <text x="568" y="379" font-family="Inter, Arial, sans-serif" font-size="10" font-weight="700" fill="#1c1b17">BRAKES</text>
"""

    return f"""
<svg viewBox="0 0 1200 480" width="100%" xmlns="http://www.w3.org/2000/svg" role="img" aria-label="Vehicle exterior with diagnostic callouts">
  <defs>
    <linearGradient id="heroBody" x1="0" x2="0" y1="0" y2="1">
      <stop offset="0%" stop-color="#eee8dc"/>
      <stop offset="55%" stop-color="#e9e2d5"/>
      <stop offset="100%" stop-color="#fbf8f1"/>
    </linearGradient>
    <linearGradient id="heroGlass" x1="0" x2="0" y1="0" y2="1">
      <stop offset="0%" stop-color="#cfc6b4" stop-opacity="0.95"/>
      <stop offset="100%" stop-color="#eee8dc" stop-opacity="0.95"/>
    </linearGradient>
    <radialGradient id="heroGlow" cx="50%" cy="50%" r="50%">
      <stop offset="0%" stop-color="#d98a16" stop-opacity="0.16"/>
      <stop offset="100%" stop-color="#d98a16" stop-opacity="0"/>
    </radialGradient>
  </defs>

  <g stroke="#e3ddd0" stroke-width="1">
    <path d="M0 80H1200M0 160H1200M0 240H1200M0 320H1200M0 400H1200"/>
    <path d="M100 0V480M200 0V480M300 0V480M400 0V480M500 0V480M600 0V480M700 0V480M800 0V480M900 0V480M1000 0V480M1100 0V480"/>
  </g>

  <text x="600" y="30" text-anchor="middle" font-family="Inter, Arial, sans-serif" font-size="10" letter-spacing="3" fill="#7c766b">FRONT</text>
  <polygon points="600,40 594,52 606,52" fill="#7c766b" opacity="0.8"/>

  {_callout_svg(30, 78, 270, 92, "ENGINE", value_of("engine_temperature_c", "C"), engine_sub, engine_c)}
  {_callout_svg(30, 330, 270, 92, "BRAKE SYSTEM", "Warning on" if (by_param.get("brake_warning", {}) or {}).get("value") in (True, "ON") else ("No warning" if by_param.get("brake_warning") else "No data"), brakes_sub, brakes_c)}
  {_callout_svg(900, 78, 270, 92, "BATTERY", value_of("battery_voltage_v", "V"), battery_sub, battery_c)}
  {_callout_svg(900, 330, 270, 92, "TIRES", value_of("tire_pressure_psi", "PSI"), tires_sub, tires_c)}
  {_legend_svg(900, 196, 270)}

  <path d="M300 124 H430 L520 190" fill="none" stroke="#c8bda9" stroke-width="1.2"/>
  <circle cx="520" cy="190" r="3.5" fill="{engine_c}"/>
  <path d="M300 376 H430 L556 375" fill="none" stroke="#c8bda9" stroke-width="1.2"/>
  <circle cx="556" cy="375" r="3.5" fill="{brakes_c}"/>
  <path d="M900 124 H780 L682 190" fill="none" stroke="#c8bda9" stroke-width="1.2"/>
  <circle cx="682" cy="190" r="3.5" fill="{battery_c}"/>
  <path d="M900 376 H780 L734 341" fill="none" stroke="#c8bda9" stroke-width="1.2"/>
  <circle cx="734" cy="341" r="3.5" fill="{tires_c}"/>

  <ellipse cx="600" cy="410" rx="170" ry="22" fill="#000" opacity="0.3"/>

  <g fill="#2b2924" stroke="#625c52" stroke-width="2">
    <rect x="462" y="178" width="36" height="66" rx="6"/>
    <rect x="702" y="178" width="36" height="66" rx="6"/>
    <rect x="462" y="300" width="36" height="66" rx="6"/>
    <rect x="702" y="300" width="36" height="66" rx="6"/>
  </g>
  <g fill="#ded6c8" stroke="#9a9285" stroke-width="1.4">
    <rect x="470" y="188" width="22" height="46" rx="6"/>
    <rect x="708" y="188" width="22" height="46" rx="6"/>
    <rect x="470" y="310" width="22" height="46" rx="6"/>
    <rect x="708" y="310" width="22" height="46" rx="6"/>
  </g>

  <path d="M495 170 C510 132, 555 116, 600 114 C645 116, 690 132, 705 170 L718 215 C724 250, 724 290, 718 325 L705 370 C690 408, 645 424, 600 426 C555 424, 510 408, 495 370 L482 325 C476 290, 476 250, 482 215 Z" fill="#d9cdb6" stroke="#625c52" stroke-width="2.6"/>
  <path d="M498 150 C515 124, 558 110, 600 108 C642 110, 685 124, 702 150" fill="none" stroke="#6f6a61" stroke-width="1" opacity="0.55"/>
  <path d="M502 392 C520 414, 560 426, 600 428 C640 426, 680 414, 698 392" fill="none" stroke="#6f6a61" stroke-width="1" opacity="0.4"/>

  <path d="M530 205 C548 182, 572 172, 600 170 C628 172, 652 182, 670 205 L680 245 C682 265, 682 285, 680 305 L670 345 C652 368, 628 378, 600 380 C572 378, 548 368, 530 345 L520 305 C518 285, 518 265, 520 245 Z" fill="#b7c8bf" stroke="#66766e" stroke-width="1.8"/>
  <line x1="600" y1="172" x2="600" y2="378" stroke="#6f6a61" stroke-width="1" opacity="0.45"/>
  <line x1="524" y1="275" x2="676" y2="275" stroke="#6f6a61" stroke-width="1" opacity="0.3"/>
  <path d="M530 205 C548 182, 572 172, 600 170" fill="none" stroke="#1c1b17" stroke-width="1.2" opacity="0.6"/>

  <path d="M520 140 C540 126, 570 120, 600 119 L600 132 C572 133, 546 139, 528 151 Z" fill="#1c1b17" opacity="0.85"/>
  <path d="M680 140 C660 126, 630 120, 600 119 L600 132 C628 133, 654 139, 672 151 Z" fill="#1c1b17" opacity="0.85"/>
  <path d="M528 396 C546 408, 572 414, 600 415 L600 402 C572 401, 546 395, 520 385 Z" fill="#c14b3f" opacity="0.85"/>
  <path d="M672 396 C654 408, 628 414, 600 415 L600 402 C628 401, 654 395, 680 385 Z" fill="#c14b3f" opacity="0.85"/>

  <path d="M478 226 C462 222, 452 230, 450 242 C462 246, 474 244, 482 238 Z" fill="#d9cdb6" stroke="#625c52" stroke-width="1.4"/>
  <path d="M722 226 C738 222, 748 230, 750 242 C738 246, 726 244, 718 238 Z" fill="#d9cdb6" stroke="#625c52" stroke-width="1.4"/>

  {zones}

  <text x="600" y="462" text-anchor="middle" font-family="Inter, Arial, sans-serif" font-size="10" letter-spacing="1.6" fill="#8a8378">TOP VIEW · SIMULATED TELEMETRY</text>
</svg>
"""


# ---------------------------------------------------------------- interior hero

def interior_hero_svg(readings: dict[str, Any] | None = None, checks: list[dict[str, Any]] | None = None) -> str:
    readings = readings or {}
    checks = checks or []
    by_param = {c.get("parameter"): c for c in checks}

    def status_of(param: str) -> str:
        return (by_param.get(param) or {}).get("status", "unknown")

    speed = readings.get("vehicle_speed_kmh")
    rpm = readings.get("engine_rpm")
    temp = readings.get("engine_temperature_c")
    battery = readings.get("battery_voltage_v")

    speed_disp = _fmt_reading(speed, "")
    rpm_disp = _fmt_reading(rpm, "")
    temp_disp = _fmt_reading(temp, "C")
    battery_disp = _fmt_reading(battery, "V")

    indicators = [
        ("ENGINE", _status_color(status_of("engine_temperature_c"))),
        ("OIL", _status_color(status_of("oil_pressure_status"))),
        ("BRAKE", _status_color(status_of("brake_warning"))),
        ("BATTERY", _status_color(status_of("battery_voltage_v"))),
        ("TIRE", _status_color(status_of("tire_pressure_psi"))),
    ]
    ind_x = 500
    ind_parts = []
    for i, (label, color) in enumerate(indicators):
        x = ind_x + i * 92
        ind_parts.append(
            f'<circle cx="{x}" cy="330" r="5" fill="{color}"/>'
            f'<text x="{x + 10}" y="334" font-family="Inter, Arial, sans-serif" font-size="9" fill="#6f6a61">{label}</text>'
        )
    indicators_svg = "".join(ind_parts)

    return f"""
<svg viewBox="0 0 1200 480" width="100%" xmlns="http://www.w3.org/2000/svg" role="img" aria-label="Vehicle interior dashboard">
  <defs>
    <linearGradient id="dashHero" x1="0" x2="0" y1="0" y2="1">
      <stop offset="0%" stop-color="#eee8dc"/>
      <stop offset="100%" stop-color="#fbf8f1"/>
    </linearGradient>
    <linearGradient id="screenHero" x1="0" x2="0" y1="0" y2="1">
      <stop offset="0%" stop-color="#f3ead9"/>
      <stop offset="100%" stop-color="#fffaf0"/>
    </linearGradient>
    <radialGradient id="intGlow" cx="50%" cy="50%" r="50%">
      <stop offset="0%" stop-color="#d98a16" stop-opacity="0.14"/>
      <stop offset="100%" stop-color="#d98a16" stop-opacity="0"/>
    </radialGradient>
  </defs>

  <g stroke="#e3ddd0" stroke-width="1">
    <path d="M0 80H1200M0 160H1200M0 240H1200M0 320H1200M0 400H1200"/>
    <path d="M100 0V480M200 0V480M300 0V480M400 0V480M500 0V480M600 0V480M700 0V480M800 0V480M900 0V480M1000 0V480M1100 0V480"/>
  </g>

  <path d="M180 96 L300 52 H900 L1020 96" fill="none" stroke="#8b857a" stroke-width="3"/>
  <path d="M180 96 H1020" fill="none" stroke="#8b857a" stroke-width="1.5"/>

  <path d="M80 150 C120 120, 220 108, 600 108 C980 108, 1080 120, 1120 150 L1145 330 C1135 380, 1075 410, 980 420 L220 420 C125 410, 65 380, 55 330 Z" fill="#ddd2bf" stroke="#625c52" stroke-width="2.4"/>

  <circle cx="330" cy="330" r="128" fill="none" stroke="#8b857a" stroke-width="14"/>
  <circle cx="330" cy="330" r="34" fill="#eee8dc" stroke="#7c766b" stroke-width="2"/>
  <path d="M202 330 H296 M364 330 H458 M330 296 V210" stroke="#8b857a" stroke-width="11" stroke-linecap="square"/>

  <rect x="236" y="196" width="188" height="112" rx="6" fill="#fbf8f1" stroke="#8b857a" stroke-width="1.5"/>
  <text x="330" y="238" text-anchor="middle" font-family="Inter, Arial, sans-serif" font-size="34" font-weight="700" fill="#1c1b17">{speed_disp}</text>
  <text x="330" y="254" text-anchor="middle" font-family="Inter, Arial, sans-serif" font-size="9" letter-spacing="1.4" fill="#7c766b">KM/H</text>
  <text x="330" y="280" text-anchor="middle" font-family="Inter, Arial, sans-serif" font-size="18" font-weight="600" fill="#6f6a61">{rpm_disp}</text>
  <text x="330" y="294" text-anchor="middle" font-family="Inter, Arial, sans-serif" font-size="9" letter-spacing="1.4" fill="#7c766b">RPM</text>

  <rect x="520" y="170" width="330" height="190" rx="6" fill="#fbf8f1" stroke="#b7791f" stroke-width="1.6"/>
  <rect x="532" y="182" width="306" height="166" rx="6" fill="#f7f3ea"/>
  <text x="685" y="216" text-anchor="middle" font-family="Inter, Arial, sans-serif" font-size="20" font-weight="700" fill="#e9a426">DriveIQ</text>
  <text x="685" y="236" text-anchor="middle" font-family="Inter, Arial, sans-serif" font-size="10" fill="#7c766b">VEHICLE TELEMETRY WORKSPACE</text>
  <line x1="560" y1="252" x2="810" y2="252" stroke="#d8d0c2" stroke-width="1"/>
  <text x="560" y="278" font-family="Inter, Arial, sans-serif" font-size="11" fill="#6f6a61">Engine temperature</text>
  <text x="810" y="278" text-anchor="end" font-family="Inter, Arial, sans-serif" font-size="11" font-weight="600" fill="#1c1b17">{temp_disp}</text>
  <text x="560" y="302" font-family="Inter, Arial, sans-serif" font-size="11" fill="#6f6a61">Battery voltage</text>
  <text x="810" y="302" text-anchor="end" font-family="Inter, Arial, sans-serif" font-size="11" font-weight="600" fill="#1c1b17">{battery_disp}</text>
  <text x="560" y="326" font-family="Inter, Arial, sans-serif" font-size="11" fill="#6f6a61">Safety systems</text>
  <text x="810" y="326" text-anchor="end" font-family="Inter, Arial, sans-serif" font-size="11" font-weight="600" fill="#1c1b17">Rule based</text>

  {indicators_svg}

  <g fill="#f7f3ea" stroke="#8b857a">
    <rect x="560" y="140" width="250" height="18" rx="6"/>
    <rect x="905" y="280" width="150" height="26" rx="6"/>
    <rect x="120" y="280" width="70" height="26" rx="6"/>
  </g>
  <g stroke="#8b857a" stroke-width="1">
    <path d="M572 149H798M917 293H1043M132 293H178"/>
  </g>

  <text x="600" y="462" text-anchor="middle" font-family="Inter, Arial, sans-serif" font-size="10" letter-spacing="1.6" fill="#8a8378">DASHBOARD VIEW · SIMULATED TELEMETRY</text>
</svg>
"""


# ---------------------------------------------------------------- diagnostics diagrams (kept)

def car_exterior_svg(statuses: dict[str, str] | None = None) -> str:
    stt = statuses or {}
    engine = _status_color(stt.get("engine", "unknown"))
    battery = _status_color(stt.get("battery", "unknown"))
    tires = _status_color(stt.get("tires", "unknown"))
    brakes = _status_color(stt.get("brakes", "unknown"))

    return f"""
<svg viewBox="0 0 800 420" width="100%" xmlns="http://www.w3.org/2000/svg" role="img" aria-label="Vehicle exterior diagram">
  <rect x="0" y="0" width="800" height="420" rx="6" fill="#fbf8f1"/>
  <g stroke="#e3ddd0" stroke-width="1">
    <path d="M0 70H800M0 140H800M0 210H800M0 280H800M0 350H800"/>
    <path d="M80 0V420M160 0V420M240 0V420M320 0V420M400 0V420M480 0V420M560 0V420M640 0V420M720 0V420"/>
  </g>
  <text x="28" y="34" font-family="Inter, Arial, sans-serif" font-size="15" font-weight="700" fill="#1c1b17">Exterior view (top)</text>
  <text x="28" y="54" font-family="Inter, Arial, sans-serif" font-size="11" fill="#7c766b">Zone colors reflect the latest diagnostic status</text>
  <ellipse cx="400" cy="340" rx="235" ry="34" fill="#000" opacity="0.28"/>
  <g fill="#2b2924" stroke="#625c52" stroke-width="2">
    <rect x="165" y="92" rx="6" ry="10" width="54" height="86"/>
    <rect x="581" y="92" rx="6" ry="10" width="54" height="86"/>
    <rect x="165" y="252" rx="6" ry="10" width="54" height="86"/>
    <rect x="581" y="252" rx="6" ry="10" width="54" height="86"/>
  </g>
  <path d="M210 110 C230 78, 290 62, 400 60 C510 62, 570 78, 590 110 L605 150 C612 175, 612 245, 605 270 L590 310 C570 342, 510 358, 400 360 C290 358, 230 342, 210 310 L195 270 C188 245, 188 175, 195 150 Z" fill="#d9cdb6" stroke="#625c52" stroke-width="2.6"/>
  <path d="M292 128 C315 105, 350 96, 400 94 C450 96, 485 105, 508 128 L520 165 C524 190, 524 230, 520 255 L508 292 C485 315, 450 324, 400 326 C350 324, 315 315, 292 292 L280 255 C276 230, 276 190, 280 165 Z" fill="#b7c8bf" stroke="#66766e" stroke-width="1.8"/>
  <line x1="400" y1="96" x2="400" y2="324" stroke="#6f6a61" stroke-width="1" opacity="0.5"/>
  <rect x="238" y="165" width="54" height="90" rx="6" fill="{engine}" fill-opacity="0.18" stroke="{engine}" stroke-width="1.8"/>
  <text x="248" y="214" font-family="Inter, Arial, sans-serif" font-size="11" font-weight="600" fill="#4c4841">ENG</text>
  <rect x="525" y="132" width="40" height="34" rx="6" fill="{battery}" fill-opacity="0.18" stroke="{battery}" stroke-width="1.8"/>
  <text x="531" y="154" font-family="Inter, Arial, sans-serif" font-size="11" font-weight="600" fill="#4c4841">BAT</text>
  <rect x="170" y="344" width="44" height="20" rx="6" fill="{brakes}" fill-opacity="0.18" stroke="{brakes}" stroke-width="1.5"/>
  <text x="175" y="358" font-family="Inter, Arial, sans-serif" font-size="11" font-weight="600" fill="#4c4841">BRK</text>
  <rect x="586" y="344" width="44" height="20" rx="6" fill="{brakes}" fill-opacity="0.18" stroke="{brakes}" stroke-width="1.5"/>
  <text x="591" y="358" font-family="Inter, Arial, sans-serif" font-size="11" font-weight="600" fill="#4c4841">BRK</text>
  <circle cx="192" cy="135" r="8" fill="none" stroke="{tires}" stroke-width="2"/>
  <circle cx="608" cy="135" r="8" fill="none" stroke="{tires}" stroke-width="2"/>
  <circle cx="192" cy="295" r="8" fill="none" stroke="{tires}" stroke-width="2"/>
  <circle cx="608" cy="295" r="8" fill="none" stroke="{tires}" stroke-width="2"/>
</svg>
"""


def car_interior_svg(statuses: dict[str, str] | None = None) -> str:
    stt = statuses or {}
    engine = _status_color(stt.get("engine", "unknown"))
    battery = _status_color(stt.get("battery", "unknown"))
    oil = _status_color(stt.get("oil", "unknown"))
    brake = _status_color(stt.get("brakes", "unknown"))
    temp = _status_color(stt.get("temp", "unknown"))

    return f"""
<svg viewBox="0 0 800 420" width="100%" xmlns="http://www.w3.org/2000/svg" role="img" aria-label="Vehicle interior diagram">
  <rect x="0" y="0" width="800" height="420" rx="6" fill="#fbf8f1"/>
  <g stroke="#e3ddd0" stroke-width="1">
    <path d="M0 70H800M0 140H800M0 210H800M0 280H800M0 350H800"/>
    <path d="M100 0V420M200 0V420M300 0V420M400 0V420M500 0V420M600 0V420M700 0V420"/>
  </g>
  <text x="28" y="34" font-family="Inter, Arial, sans-serif" font-size="15" font-weight="700" fill="#1c1b17">Interior view (dashboard)</text>
  <text x="28" y="54" font-family="Inter, Arial, sans-serif" font-size="11" fill="#7c766b">Indicator colors reflect the latest diagnostic status</text>
  <path d="M120 92 L210 58 H590 L680 92" fill="none" stroke="#8b857a" stroke-width="2.5"/>
  <path d="M70 120 C90 105, 150 95, 400 95 C650 95, 710 105, 730 120 L745 280 C740 320, 700 350, 620 360 L180 360 C100 350, 60 320, 55 280 Z" fill="#ddd2bf" stroke="#625c52" stroke-width="2.4"/>
  <rect x="300" y="145" width="200" height="120" rx="6" fill="#f7f1e5" stroke="#9a5b00" stroke-width="1.5"/>
  <rect x="310" y="155" width="180" height="100" rx="6" fill="#fbf8f1"/>
  <text x="400" y="188" text-anchor="middle" font-family="Inter, Arial, sans-serif" font-size="13" font-weight="700" fill="#e9a426">DriveIQ</text>
  <text x="400" y="208" text-anchor="middle" font-family="Inter, Arial, sans-serif" font-size="10" fill="#6f6a61">Vehicle Telemetry Workspace</text>
  <text x="400" y="232" text-anchor="middle" font-family="Inter, Arial, sans-serif" font-size="10" fill="#7c766b">Assistant / RAG / Diagnostics / OCR</text>
  <circle cx="400" cy="248" r="3" fill="#d98a16"/>
  <circle cx="190" cy="210" r="72" fill="#fbf8f1" stroke="#9a9285" stroke-width="2"/>
  <circle cx="190" cy="210" r="58" fill="none" stroke="#d8d0c2" stroke-width="10"/>
  <path d="M140 240 A58 58 0 1 1 240 240" fill="none" stroke="{temp}" stroke-width="6" stroke-linecap="square"/>
  <text x="190" y="206" text-anchor="middle" font-family="Inter, Arial, sans-serif" font-size="11" fill="#6f6a61">ENGINE</text>
  <text x="190" y="226" text-anchor="middle" font-family="Inter, Arial, sans-serif" font-size="16" font-weight="700" fill="#1c1b17">TEMP</text>
  <text x="190" y="246" text-anchor="middle" font-family="Inter, Arial, sans-serif" font-size="10" fill="#6f6a61">status indicator</text>
  <circle cx="610" cy="210" r="72" fill="#fbf8f1" stroke="#9a9285" stroke-width="2"/>
  <circle cx="610" cy="210" r="58" fill="none" stroke="#d8d0c2" stroke-width="10"/>
  <path d="M560 240 A58 58 0 1 1 660 240" fill="none" stroke="{battery}" stroke-width="6" stroke-linecap="square"/>
  <text x="610" y="206" text-anchor="middle" font-family="Inter, Arial, sans-serif" font-size="11" fill="#6f6a61">BATTERY</text>
  <text x="610" y="226" text-anchor="middle" font-family="Inter, Arial, sans-serif" font-size="16" font-weight="700" fill="#1c1b17">VOLT</text>
  <text x="610" y="246" text-anchor="middle" font-family="Inter, Arial, sans-serif" font-size="10" fill="#6f6a61">status indicator</text>
  <g>
    <rect x="250" y="292" width="300" height="44" rx="6" fill="#fbf8f1" stroke="#c8bda9"/>
    <text x="270" y="319" font-family="Inter, Arial, sans-serif" font-size="10" fill="#6f6a61">ENGINE</text>
    <circle cx="318" cy="314" r="7" fill="{engine}"/>
    <text x="350" y="319" font-family="Inter, Arial, sans-serif" font-size="10" fill="#6f6a61">OIL</text>
    <circle cx="378" cy="314" r="7" fill="{oil}"/>
    <text x="410" y="319" font-family="Inter, Arial, sans-serif" font-size="10" fill="#6f6a61">BRAKE</text>
    <circle cx="452" cy="314" r="7" fill="{brake}"/>
    <text x="484" y="319" font-family="Inter, Arial, sans-serif" font-size="10" fill="#6f6a61">TEMP</text>
    <circle cx="524" cy="314" r="7" fill="{temp}"/>
  </g>
  <circle cx="190" cy="392" r="82" fill="none" stroke="#9a9285" stroke-width="10"/>
  <circle cx="190" cy="392" r="22" fill="#ded6c8" stroke="#7c766b" stroke-width="2"/>
  <path d="M112 392 H168 M212 392 H268 M190 370 V340" stroke="#7c766b" stroke-width="8" stroke-linecap="square"/>
</svg>
"""
