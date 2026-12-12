from __future__ import annotations

import io
import os
import sys
from pathlib import Path

# configure env before importing app
ROOT = Path(__file__).resolve().parents[1]
TMP = ROOT / "data" / "test_runtime"
TMP.mkdir(parents=True, exist_ok=True)
os.environ["DRIVEIQ_DATA_DIR"] = str(TMP)
os.environ["DRIVEIQ_VECTOR_DIR"] = str(ROOT / "data" / "test_vector")
os.environ["GEMINI_API_KEY"] = ""  # no live calls

from fastapi.testclient import TestClient

from app.main import app


client = TestClient(app)


def test_health():
    r = client.get("/health")
    assert r.status_code == 200
    data = r.json()
    assert data["status"] == "ok"
    assert data["service"] == "driveiq-api"
    assert data["gemini_configured"] is False


def test_chat_missing_message():
    r = client.post("/api/chat", json={"message": "   ", "session_id": "t1"})
    assert r.status_code == 400


def test_chat_no_api_key_returns_config_message():
    r = client.post("/api/chat", json={"message": "Why is my engine overheating?", "session_id": "t1", "use_rag": False})
    assert r.status_code == 200
    data = r.json()
    assert "GEMINI_API_KEY" in data["answer"] or "not configured" in data["answer"].lower()
    assert data["used_demo"] is False


def test_documents_list_empty_or_ok():
    r = client.get("/api/documents")
    assert r.status_code == 200
    data = r.json()
    assert "documents" in data
    assert "total" in data


def test_diagnostics_analyze():
    r = client.post("/api/diagnostics/analyze", json={
        "engine_temperature_c": 110,
        "battery_voltage_v": 12.5,
        "vehicle_speed_kmh": 40,
        "engine_rpm": 2200,
        "coolant_level": "low",
        "oil_pressure_status": "normal",
        "tire_pressure_psi": 31,
        "brake_warning": False,
        "include_ai_explanation": False,
    })
    assert r.status_code == 200
    data = r.json()
    assert data["ok"] is True
    analysis = data["analysis"]
    assert analysis["overall_status"] in {"warning", "high_risk", "critical"}
    assert analysis["issue_count"] >= 1
    assert any(c["parameter"] == "engine_temperature_c" for c in analysis["checks"])


def test_diagnostics_reject_empty():
    r = client.post("/api/diagnostics/analyze", json={"include_ai_explanation": False})
    assert r.status_code == 400


def test_ocr_reject_bad_file_type():
    files = {"file": ("notes.txt", b"hello", "text/plain")}
    r = client.post("/api/ocr/scan", files=files)
    assert r.status_code == 400


def test_metrics_endpoint():
    r = client.get("/api/metrics")
    assert r.status_code == 200
    data = r.json()
    for key in [
        "documents_indexed",
        "questions_asked",
        "latest_diagnostic",
        "recent_latencies",
        "latest_evaluation",
    ]:
        assert key in data


def test_config_reload_from_local_client():
    r = client.post("/api/config/reload")
    assert r.status_code == 200
    data = r.json()
    assert data["reloaded"] is True
    assert data["gemini_configured"] is False
    assert data["gemini_model"]
