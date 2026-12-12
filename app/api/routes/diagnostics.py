from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.ai.gemini import GeminiClient
from app.ai.prompts import DIAGNOSTIC_PROMPT_TEMPLATE, SYSTEM_PROMPT
from app.database.db import log_event
from app.diagnostics.vehicle_health import analyze_vehicle_health
from app.services.store import add_diagnostic, list_diagnostics
from app.utils.files import new_id

router = APIRouter(prefix="/api/diagnostics", tags=["diagnostics"])


class DiagnosticRequest(BaseModel):
    engine_temperature_c: float | None = Field(default=None, description="Engine temperature in Celsius")
    battery_voltage_v: float | None = Field(default=None, description="Battery voltage")
    vehicle_speed_kmh: float | None = Field(default=None, description="Vehicle speed in km/h")
    engine_rpm: float | None = Field(default=None, description="Engine RPM")
    coolant_level: str | None = Field(default=None, description="normal/low/very low")
    oil_pressure_status: str | None = Field(default=None, description="normal/low/warning")
    tire_pressure_psi: float | None = Field(default=None, description="Tire pressure in PSI")
    brake_warning: bool | None = Field(default=None, description="Brake warning light status")
    include_ai_explanation: bool = True


@router.post("/analyze")
def analyze(req: DiagnosticRequest) -> dict[str, Any]:
    payload = req.model_dump()
    include_ai = payload.pop("include_ai_explanation", True)

    # basic validation: at least one field provided
    if all(v is None or v == "" for v in payload.values()):
        raise HTTPException(status_code=400, detail="Provide at least one vehicle reading to analyze.")

    result = analyze_vehicle_health(payload)

    ai_explanation = None
    ai_error = None
    ai_latency_ms = None
    if include_ai:
        gemini = GeminiClient()
        prompt = DIAGNOSTIC_PROMPT_TEMPLATE.format(
            readings=payload,
            findings=[{k: c[k] for k in ("parameter", "label", "value", "unit", "threshold", "status", "possible_cause", "recommendation")} for c in result["checks"]],
        )
        resp = gemini.generate(prompt=prompt, system=SYSTEM_PROMPT)
        ai_explanation = resp.text
        ai_error = resp.error
        ai_latency_ms = resp.latency_ms
        result["ai_explanation"] = ai_explanation
        result["ai_error"] = ai_error
        result["ai_latency_ms"] = ai_latency_ms
        result["ai_model"] = resp.model
    else:
        result["ai_explanation"] = None

    record = {
        "id": new_id("diag"),
        "input_json": __import__("json").dumps(payload),
        "result_json": __import__("json").dumps(result),
        "overall_status": result["overall_status"],
        "issue_count": result["issue_count"],
        "created_at": __import__("datetime").datetime.now(__import__("datetime").timezone.utc).isoformat(),
    }
    add_diagnostic(record)
    log_event("diagnostic_analysis", "success", f"Diagnostics {result['overall_status']}", meta={"issues": result["issue_count"]})

    return {"ok": True, "analysis": result}


@router.get("/history")
def history(limit: int = 20):
    return {"items": list_diagnostics(limit=limit)}
