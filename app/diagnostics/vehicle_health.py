from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass
class Threshold:
    min_value: float | None = None
    max_value: float | None = None
    unit: str = ""
    label: str = ""


# Configurable thresholds (documented defaults; not manufacturer-specific)
DEFAULT_THRESHOLDS: dict[str, Threshold] = {
    "engine_temperature_c": Threshold(min_value=75, max_value=105, unit="°C", label="Engine Temperature"),
    "battery_voltage_v": Threshold(min_value=12.2, max_value=14.8, unit="V", label="Battery Voltage"),
    "engine_rpm": Threshold(min_value=600, max_value=6000, unit="RPM", label="Engine RPM"),
    "vehicle_speed_kmh": Threshold(min_value=0, max_value=220, unit="km/h", label="Vehicle Speed"),
    "tire_pressure_psi": Threshold(min_value=30, max_value=36, unit="PSI", label="Tire Pressure"),
}


def _status_for_range(name: str, value: float | None, t: Threshold) -> dict[str, Any]:
    if value is None:
        return {
            "parameter": name,
            "label": t.label,
            "value": None,
            "unit": t.unit,
            "threshold": _threshold_text(t),
            "status": "unknown",
            "possible_cause": "No value provided.",
            "recommendation": "Provide a value to evaluate this parameter.",
        }

    status = "normal"
    cause = "Within configured range."
    rec = "No action indicated based on this parameter alone."

    if t.min_value is not None and value < t.min_value:
        status = "low"
        cause = _low_cause(name)
        rec = _low_rec(name)
    if t.max_value is not None and value > t.max_value:
        status = "high"
        cause = _high_cause(name)
        rec = _high_rec(name)

    # edge warning band (near limits) for some parameters
    if status == "normal" and t.max_value is not None and t.min_value is not None:
        span = t.max_value - t.min_value
        if span > 0:
            if value > t.max_value - span * 0.1:
                status = "warning"
                cause = "Near upper configured limit."
                rec = "Monitor closely and inspect if it continues rising."
            elif value < t.min_value + span * 0.1:
                # only warn for some params
                if name in {"battery_voltage_v", "tire_pressure_psi"}:
                    status = "warning"
                    cause = "Near lower configured limit."
                    rec = "Monitor and verify with a proper gauge/tester."

    return {
        "parameter": name,
        "label": t.label,
        "value": value,
        "unit": t.unit,
        "threshold": _threshold_text(t),
        "status": status,
        "possible_cause": cause,
        "recommendation": rec,
    }


def _threshold_text(t: Threshold) -> str:
    if t.min_value is not None and t.max_value is not None:
        return f"{t.min_value}–{t.max_value} {t.unit}".strip()
    if t.min_value is not None:
        return f">= {t.min_value} {t.unit}".strip()
    if t.max_value is not None:
        return f"<= {t.max_value} {t.unit}".strip()
    return "N/A"


def _low_cause(name: str) -> str:
    return {
        "engine_temperature_c": "Engine may be below normal operating temperature (short trip, faulty thermostat, or sensor issue).",
        "battery_voltage_v": "Battery may be weak, undercharged, or there may be a charging/alternator issue.",
        "engine_rpm": "Idle may be too low; possible air/fuel/sensor issue if engine is unstable.",
        "vehicle_speed_kmh": "No low-speed fault; value is below minimum expected range.",
        "tire_pressure_psi": "Tire may be underinflated, leaking, or affected by temperature.",
    }.get(name, "Value is below configured range.")


def _low_rec(name: str) -> str:
    return {
        "engine_temperature_c": "Allow engine to warm up. If it stays low, have thermostat/sensor checked.",
        "battery_voltage_v": "Check battery health and charging system. Avoid repeated short trips; seek service if persistent.",
        "engine_rpm": "If stalling/rough idle occurs, have the vehicle inspected by a professional.",
        "vehicle_speed_kmh": "Verify sensor/input value.",
        "tire_pressure_psi": "Inflate to manufacturer-recommended pressure and inspect for punctures. Do not drive far on severely underinflated tires.",
    }.get(name, "Inspect and verify with a qualified technician.")


def _high_cause(name: str) -> str:
    return {
        "engine_temperature_c": "Engine may be overheating due to low coolant, cooling fan/radiator issue, water pump failure, or heavy load.",
        "battery_voltage_v": "Charging voltage may be too high (possible voltage regulator/alternator issue).",
        "engine_rpm": "Engine RPM is unusually high; may indicate over-revving, incorrect gear, or transmission issue.",
        "vehicle_speed_kmh": "Speed value is above configured maximum; could be unsafe or a sensor/input error.",
        "tire_pressure_psi": "Tire may be overinflated, which can reduce grip and cause uneven wear.",
    }.get(name, "Value is above configured range.")


def _high_rec(name: str) -> str:
    return {
        "engine_temperature_c": "Safely pull over, let engine cool, and check coolant level when safe. Do not open a hot radiator cap. Seek professional inspection.",
        "battery_voltage_v": "Have the charging system tested to avoid battery damage.",
        "engine_rpm": "Reduce RPM and avoid aggressive driving. If abnormal in normal driving, have it inspected.",
        "vehicle_speed_kmh": "Slow down to a safe speed and verify reading accuracy.",
        "tire_pressure_psi": "Adjust tire pressure to manufacturer recommendation when tires are cold.",
    }.get(name, "Reduce risk and consult a qualified technician.")


def analyze_vehicle_health(data: dict[str, Any]) -> dict[str, Any]:
    """
    Analyze simulated vehicle readings against configurable rule-based thresholds.
    This is NOT a certified diagnostic.
    """
    readings = {
        "engine_temperature_c": _to_float(data.get("engine_temperature_c")),
        "battery_voltage_v": _to_float(data.get("battery_voltage_v")),
        "engine_rpm": _to_float(data.get("engine_rpm")),
        "vehicle_speed_kmh": _to_float(data.get("vehicle_speed_kmh")),
        "tire_pressure_psi": _to_float(data.get("tire_pressure_psi")),
        "coolant_level": (data.get("coolant_level") or "").strip().lower() or None,
        "oil_pressure_status": (data.get("oil_pressure_status") or "").strip().lower() or None,
        "brake_warning": _to_bool(data.get("brake_warning")),
    }

    checks: list[dict[str, Any]] = []
    for key in ["engine_temperature_c", "battery_voltage_v", "engine_rpm", "vehicle_speed_kmh", "tire_pressure_psi"]:
        checks.append(_status_for_range(key, readings[key], DEFAULT_THRESHOLDS[key]))

    # Coolant level
    coolant = readings["coolant_level"]
    if coolant:
        if coolant in {"low", "very low"}:
            checks.append({
                "parameter": "coolant_level",
                "label": "Coolant Level",
                "value": coolant,
                "unit": "",
                "threshold": "Normal (not low)",
                "status": "critical" if coolant == "very low" else "high",
                "possible_cause": "Coolant may be low due to leak, evaporation, or maintenance issue.",
                "recommendation": "Check coolant level when engine is cool. Top up with correct coolant only if safe; inspect for leaks.",
            })
        elif coolant in {"normal", "ok", "full"}:
            checks.append({
                "parameter": "coolant_level",
                "label": "Coolant Level",
                "value": coolant,
                "unit": "",
                "threshold": "Normal (not low)",
                "status": "normal",
                "possible_cause": "Coolant level reported as normal.",
                "recommendation": "No action indicated.",
            })
        else:
            checks.append({
                "parameter": "coolant_level",
                "label": "Coolant Level",
                "value": coolant,
                "unit": "",
                "threshold": "Normal/Low/Very Low",
                "status": "unknown",
                "possible_cause": "Unrecognized coolant status.",
                "recommendation": "Use one of: normal, low, very low.",
            })

    # Oil pressure
    oil = readings["oil_pressure_status"]
    if oil:
        if oil in {"low", "warning", "critical"}:
            checks.append({
                "parameter": "oil_pressure_status",
                "label": "Oil Pressure",
                "value": oil,
                "unit": "",
                "threshold": "Normal",
                "status": "critical" if oil in {"low", "critical"} else "warning",
                "possible_cause": "Low oil pressure can be caused by low oil level, oil leak, pump issue, or sensor fault.",
                "recommendation": "Stop driving when safe and check oil level. Do not continue driving with low oil pressure warning; seek professional service.",
            })
        elif oil in {"normal", "ok"}:
            checks.append({
                "parameter": "oil_pressure_status",
                "label": "Oil Pressure",
                "value": oil,
                "unit": "",
                "threshold": "Normal",
                "status": "normal",
                "possible_cause": "Oil pressure reported as normal.",
                "recommendation": "No action indicated.",
            })
        else:
            checks.append({
                "parameter": "oil_pressure_status",
                "label": "Oil Pressure",
                "value": oil,
                "unit": "",
                "threshold": "Normal/Low/Warning",
                "status": "unknown",
                "possible_cause": "Unrecognized oil pressure status.",
                "recommendation": "Use one of: normal, low, warning.",
            })

    # Brake warning
    brake = readings["brake_warning"]
    if brake is not None:
        if brake is True:
            checks.append({
                "parameter": "brake_warning",
                "label": "Brake System Warning",
                "value": "ON",
                "unit": "",
                "threshold": "OFF",
                "status": "critical",
                "possible_cause": "Brake warning may indicate low brake fluid, worn pads, ABS/brake system fault, or parking brake engaged.",
                "recommendation": "Check parking brake first. If warning remains, avoid driving and have brakes inspected immediately by a professional.",
            })
        else:
            checks.append({
                "parameter": "brake_warning",
                "label": "Brake System Warning",
                "value": "OFF",
                "unit": "",
                "threshold": "OFF",
                "status": "normal",
                "possible_cause": "No brake warning reported.",
                "recommendation": "No action indicated.",
            })

    # Overall status
    severity_rank = {"normal": 0, "unknown": 0, "warning": 1, "low": 1, "high": 2, "critical": 3}
    worst = max((severity_rank.get(c["status"], 0) for c in checks), default=0)
    overall = {0: "normal", 1: "warning", 2: "high_risk", 3: "critical"}[worst]
    issue_count = sum(1 for c in checks if c["status"] not in {"normal", "unknown"})

    summary = _summary_text(overall, issue_count)
    return {
        "overall_status": overall,
        "issue_count": issue_count,
        "summary": summary,
        "checks": checks,
        "readings": readings,
        "disclaimer": "Simulated data analysis for informational purposes only. This is not a certified vehicle diagnostic. For safety-critical issues, consult a qualified mechanic.",
    }


def _summary_text(overall: str, issue_count: int) -> str:
    if overall == "normal":
        return "No rule-based issues detected in the provided readings."
    if overall == "warning":
        return f"{issue_count} potential issue(s) detected. Monitor the vehicle and verify readings."
    if overall == "high_risk":
        return f"{issue_count} issue(s) detected that may need attention soon. Avoid heavy use and inspect."
    return f"{issue_count} critical issue(s) detected. Prioritize safety and seek professional inspection."


def _to_float(v: Any) -> float | None:
    if v is None or v == "":
        return None
    try:
        return float(v)
    except Exception:
        return None


def _to_bool(v: Any) -> bool | None:
    if v is None or v == "":
        return None
    if isinstance(v, bool):
        return v
    if isinstance(v, (int, float)):
        return bool(v)
    s = str(v).strip().lower()
    if s in {"true", "1", "yes", "on"}:
        return True
    if s in {"false", "0", "no", "off"}:
        return False
    return None
