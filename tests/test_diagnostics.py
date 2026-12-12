from app.diagnostics.vehicle_health import analyze_vehicle_health


def test_normal_readings():
    result = analyze_vehicle_health({
        "engine_temperature_c": 90,
        "battery_voltage_v": 12.6,
        "vehicle_speed_kmh": 50,
        "engine_rpm": 2000,
        "coolant_level": "normal",
        "oil_pressure_status": "normal",
        "tire_pressure_psi": 32,
        "brake_warning": False,
    })
    assert result["overall_status"] == "normal"
    assert result["issue_count"] == 0
    assert len(result["checks"]) >= 5


def test_critical_conditions():
    result = analyze_vehicle_health({
        "engine_temperature_c": 120,  # high
        "battery_voltage_v": 11.2,    # low
        "vehicle_speed_kmh": 30,
        "engine_rpm": 2500,
        "coolant_level": "very low",
        "oil_pressure_status": "low",
        "tire_pressure_psi": 22,
        "brake_warning": True,
    })
    assert result["overall_status"] == "critical"
    assert result["issue_count"] >= 4
    statuses = {c["parameter"]: c["status"] for c in result["checks"]}
    assert statuses["engine_temperature_c"] == "high"
    assert statuses["battery_voltage_v"] == "low"
    assert statuses["brake_warning"] == "critical"
    assert statuses["oil_pressure_status"] == "critical"


def test_unknown_values_handled():
    result = analyze_vehicle_health({"engine_temperature_c": 90})
    # should not crash and should include provided param
    assert "overall_status" in result
    assert any(c["parameter"] == "engine_temperature_c" for c in result["checks"])
