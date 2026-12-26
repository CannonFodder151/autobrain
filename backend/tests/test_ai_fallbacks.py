"""AUT-3813: unit tests for backend AI fallbacks (no DB, no gateway)."""
import os
os.environ.setdefault("DATABASE_URL", "sqlite+aiosqlite://")
os.environ.setdefault("SECRET_KEY", "test-secret")

from app.services.ai_fallbacks import (
    diagnose_fallback, predict_service_fallback, estimate_value_breakdown,
    estimate_value_fallback, mod_impact_fallback, odometer_fallback,
    fuel_receipt_fallback, receipt_fallback, parts_guide_fallback,
    condition_fallback,
)


def test_diagnose_symptom_high_severity():
    r = diagnose_fallback("check engine misfire and smoke")
    assert r["severity"] == "high"
    assert r["model"] == "rule-based-fallback"
    assert r["confidence"] >= 0.75


def test_diagnose_obd_code():
    r = diagnose_fallback("", obd_codes=["P0300"])
    assert r["items"][0]["cause"] == "Misfire detected"
    assert r["severity"] == "high"


def test_diagnose_no_match():
    r = diagnose_fallback("something unrelated xyz")
    assert r["summary"] == "General condition check"
    assert r["severity"] == "low"


def test_diagnose_cost_range():
    r = diagnose_fallback("brake squeal grind")
    assert r["estimated_cost"] is not None
    assert r["cost_range"][0] <= r["cost_range"][1]


def test_predict_service_calendar_based():
    r = predict_service_fallback({"service_type": "scheduled", "odometer_km": 30000, "make": "toyota"})
    assert r["next_due_km"] > 30000
    assert r["model"] == "rule-based-fallback"
    assert "calendar-based" in r["reason"]


def test_predict_service_history_based():
    r = predict_service_fallback({
        "service_type": "scheduled", "odometer_km": 30000, "make": "ford",
        "service_history": [{"service_date": "2025-01-01", "odometer_km": 10000, "service_type": "scheduled"}],
    })
    assert r["next_due_km"] > 10000
    assert "history-based" in r["reason"]


def test_predict_service_unknown_type_defaults():
    r = predict_service_fallback({"service_type": "unknown_xyz", "odometer_km": 1000})
    assert r["service_type"] == "unknown_xyz"
    assert r["interval_km"] == 20000  # default scheduled interval


def test_estimate_value_fallback_structure():
    r = estimate_value_fallback({"make": "toyota", "model": "corolla", "year": 2020, "odometer_km": 50000, "condition": "good"})
    assert r["estimated_value"] > 0
    assert r["low"] < r["estimated_value"] < r["high"]
    assert r["currency"] == "AUD"


def test_estimate_value_breakdown_structure():
    b = estimate_value_breakdown({"make": "toyota", "model": "corolla", "year": 2020, "odometer_km": 50000, "condition": "good"})
    assert b["base_value"] == 25000
    assert b["low"] < b["estimated_value"] < b["high"]
    assert b["condition_adjustment"] == 1.0


def test_estimate_value_fallback_rounded():
    r = estimate_value_fallback({"make": "bmw", "year": 2024, "odometer_km": 10000, "condition": "excellent"})
    assert isinstance(r["estimated_value"], int)
    assert r["currency"] == "AUD"
    assert r["confidence"] == 0.65


def test_mod_impact_known_category():
    r = mod_impact_fallback({"category": "turbo", "name": "turbo kit"})
    assert r["performance_score"] == 9
    assert r["reliability_impact"] == "High"


def test_mod_impact_unknown_fallback():
    r = mod_impact_fallback({"category": "unknown", "name": "gadget"})
    assert r["performance_score"] == 5
    assert r["value_impact"] == 0


def test_mod_impact_name_lookup():
    r = mod_impact_fallback({"category": "", "name": "exhaust"})
    assert r["performance_score"] == 7


def test_odometer_fallback():
    r = odometer_fallback({"image": "x"})
    assert r["odometer_km"] is None
    assert r["confidence"] == 0.0


def test_fuel_receipt_fallback():
    r = fuel_receipt_fallback({})
    assert r["litres"] is None
    assert r["currency"] == "AUD"


def test_receipt_fallback():
    r = receipt_fallback({})
    assert r["items"] == []
    assert r["total"] is None


def test_parts_guide_fallback():
    r = parts_guide_fallback({"vehicle": {"make": "ford"}})
    assert r["parts"] == []
    assert r["vehicle"] == {"make": "ford"}


def test_condition_fallback_poor():
    r = condition_fallback({"diagnostics": [{"status": "open"}] * 4, "service_history": [], "odometer_km": 210000})
    assert r["condition"] == "poor"


def test_condition_fallback_excellent():
    r = condition_fallback({"diagnostics": [], "service_history": [1, 2, 3], "odometer_km": 40000})
    assert r["condition"] == "excellent"


def test_condition_fallback_good():
    r = condition_fallback({"diagnostics": [], "service_history": [], "odometer_km": 100000})
    assert r["condition"] == "good"


def test_condition_fallback_fair():
    r = condition_fallback({"diagnostics": [{"status": "open"}], "service_history": [], "odometer_km": 160000})
    assert r["condition"] == "fair"