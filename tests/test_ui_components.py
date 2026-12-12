from frontend.components.ui import (
    car_exterior_svg,
    car_interior_svg,
    exterior_hero_svg,
    gauge_svg,
    interior_hero_svg,
)


def test_gauge_svg_handles_values_and_missing():
    s = gauge_svg(72, 220, "Speed", "km/h")
    assert "<svg" in s and "72" in s
    empty = gauge_svg(None, 220, "Speed", "km/h")
    assert "--" in empty


def test_exterior_hero_with_diagnostic_data():
    checks = [
        {"parameter": "engine_temperature_c", "status": "high", "value": 110, "unit": "°C"},
        {"parameter": "battery_voltage_v", "status": "normal", "value": 12.6, "unit": "V"},
        {"parameter": "tire_pressure_psi", "status": "low", "value": 28, "unit": "PSI"},
        {"parameter": "brake_warning", "status": "normal", "value": "OFF", "unit": ""},
    ]
    svg = exterior_hero_svg(checks=checks, readings={"vehicle_speed_kmh": 50})
    assert svg.count("<svg") == 1
    assert "110" in svg
    assert "12.6" in svg


def test_interior_hero_without_data():
    svg = interior_hero_svg(readings={}, checks=[])
    assert "<svg" in svg
    assert "No data" in svg


def test_diagnostic_diagrams():
    assert "<svg" in car_exterior_svg({"engine": "critical"})
    assert "<svg" in car_interior_svg({"battery": "warning"})
