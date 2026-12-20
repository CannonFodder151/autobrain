"""AUT-459: PHEV dual-source backend tests (DB-free).

Covers combined metrics, unified timeline merge, dual-source CSV export,
deterministic-first recommendations with AI fallback, electricity efficiency
chaining, schemas, and route registration.
"""

import asyncio
import csv
import io
from datetime import date, datetime, timezone
from types import SimpleNamespace

import pytest

from app.models.vehicle import PowertrainType
from app.schemas.electricity import ChargeSessionCreate, ChargeSessionOut
from app.schemas.vehicle import VehicleCreate
from app.services import electricity as elec_svc
from app.services import phev as svc


def _fuel(**kw):
    base = dict(
        id="f1",
        fill_date=date(2026, 1, 1),
        odometer_km=1000,
        litres=40.0,
        price_per_litre=1.8,
        total_cost=72.0,
        is_full_tank=True,
        distance_km=500.0,
        l_per_100km=8.0,
        cost_per_km=0.144,
        notes=None,
    )
    base.update(kw)
    return SimpleNamespace(**base)


def _charge(**kw):
    base = dict(
        id="c1",
        charge_date=date(2026, 1, 2),
        odometer_km=1200,
        kwh=40.0,
        price_per_kwh=0.3,
        total_cost=12.0,
        is_full_charge=True,
        distance_km=400.0,
        km_per_kwh=10.0,
        cost_per_km=0.03,
        notes=None,
    )
    base.update(kw)
    return SimpleNamespace(**base)


def test_metrics_combines_both_sources():
    m = svc.compute_metrics("v1", "PHEV", [_fuel()], [_charge()])
    assert m.ice_km == 500.0
    assert m.ev_km == 400.0
    assert m.total_km == 900.0
    assert m.ev_ratio == 0.444
    assert m.fuel_litres == 40.0
    assert m.charge_kwh == 40.0
    assert m.fuel_cost == 72.0
    assert m.electricity_cost == 12.0
    assert m.total_cost == 84.0
    assert m.l_per_100km == 8.0
    assert m.kwh_per_100km == 10.0
    assert m.cost_per_km == 0.0933
    assert m.cost_per_100km == 9.33
    assert m.ev_cost_per_km == 0.03
    assert m.fuel_cost_per_km == 0.144
    assert m.fuel_events == 1
    assert m.charge_events == 1
    assert m.powertrain == "PHEV"


def test_metrics_pricing_overrides_and_defaults():
    m = svc.compute_metrics(
        "v1",
        "PHEV",
        [_fuel()],
        [_charge()],
        electricity_price_per_kwh=0.5,
        fuel_price_per_litre=2.0,
    )
    assert m.electricity_price_per_kwh == 0.5
    assert m.fuel_price_per_litre == 2.0
    assert m.electricity_cost == 20.0  # 40 kWh * 0.50
    assert m.fuel_cost == 80.0  # 40 L * 2.00
    assert m.total_cost == 100.0
    assert m.cost_per_100km == round(100 / 900 * 100, 2)

    # Sensible defaults when no logs exist.
    empty = svc.compute_metrics("v1", "PHEV", [], [])
    assert empty.total_km == 0.0
    assert empty.kwh_per_100km is None
    assert empty.l_per_100km is None
    assert empty.cost_per_100km is None
    assert empty.electricity_price_per_kwh == svc.DEFAULT_ELECTRICITY_PRICE_PER_KWH
    assert empty.fuel_price_per_litre == svc.DEFAULT_FUEL_PRICE_PER_LITRE


def test_timeline_merges_sources_and_trips_newest_first():
    f = _fuel(fill_date=date(2026, 1, 1))
    c = _charge(charge_date=date(2026, 1, 3))
    trip = SimpleNamespace(
        id="t1",
        started_at=datetime(2026, 1, 2, 9, 0, tzinfo=timezone.utc),
        distance_km=25.0,
        end_odometer_km=1050,
        ev_distance_km=15.0,
        ice_distance_km=10.0,
        charge_added_kwh=3.5,
        reason="commute",
    )
    tl = svc.build_timeline("v1", [f], [c], [trip])
    assert [e.event_type for e in tl.events] == ["charge", "trip", "fuel"]
    assert tl.events[0].kwh == 40.0
    assert tl.events[1].ev_distance_km == 15.0
    assert tl.events[1].ice_distance_km == 10.0
    assert tl.events[2].litres == 40.0


def test_timeline_empty():
    tl = svc.build_timeline("v1", [], [])
    assert tl.events == []


def test_csv_export_dual_source_events_and_summary():
    f = _fuel()
    c = _charge()
    m = svc.compute_metrics("v1", "PHEV", [f], [c])
    raw = svc.build_csv([f], [c], m)
    assert raw.startswith(b"\xef\xbb\xbf")
    rows = list(csv.reader(io.StringIO(raw.decode("utf-8-sig"))))
    header, body = rows[0], rows[1:]
    assert header == svc.CSV_HEADER

    events = [r for r in body if r[0] == "event"]
    summaries = [r for r in body if r[0] == "summary"]
    assert [r[1] for r in events] == ["fuel", "charge"]
    assert [r[1] for r in summaries] == ["fuel", "charge", "combined"]

    idx = {name: i for i, name in enumerate(header)}
    fuel_summary = summaries[0]
    charge_summary = summaries[1]
    combined = summaries[2]
    assert float(fuel_summary[idx["litres"]]) == 40.0
    assert float(fuel_summary[idx["l_per_100km"]]) == 8.0
    assert float(fuel_summary[idx["cost_per_100km"]]) == 14.4
    assert float(charge_summary[idx["kwh"]]) == 40.0
    assert float(charge_summary[idx["kwh_per_100km"]]) == 10.0
    assert float(charge_summary[idx["cost_per_100km"]]) == 3.0
    assert float(combined[idx["total_cost"]]) == 84.0
    assert float(combined[idx["distance_km"]]) == 900.0
    assert float(combined[idx["cost_per_100km"]]) == 9.33


def test_recommendations_prefer_cheaper_mode():
    ev_cheaper = svc.compute_metrics("v1", "PHEV", [_fuel()], [_charge()])
    recs = svc.deterministic_recommendations(ev_cheaper.model_dump())
    assert recs[0]["recommended_mode"] == "EV"
    assert recs[0]["estimated_savings_per_100km"] == pytest.approx(11.4)

    cheap_fuel = svc.compute_metrics(
        "v1", "PHEV", [_fuel()], [_charge()], electricity_price_per_kwh=2.0
    )
    recs_fuel = svc.deterministic_recommendations(cheap_fuel.model_dump())
    assert recs_fuel[0]["recommended_mode"] == "ICE"

    no_data = svc.compute_metrics("v1", "PHEV", [], [])
    recs_empty = svc.deterministic_recommendations(no_data.model_dump())
    assert recs_empty[0]["type"] == "info"


def test_recommendations_ai_enhancement_and_graceful_fallback(monkeypatch):
    metrics = svc.compute_metrics("v1", "PHEV", [_fuel()], [_charge()])
    base = svc.deterministic_recommendations(metrics.model_dump())

    async def _none(_vid, _modules):
        return None

    monkeypatch.setattr(svc, "run_advisor_ai", _none)
    source, recs = asyncio.run(svc.ai_recommendations("v1", metrics, base))
    assert source == "deterministic"
    assert recs == base

    async def _boom(_vid, _modules):
        raise RuntimeError("gateway down")

    monkeypatch.setattr(svc, "run_advisor_ai", _boom)
    source, recs = asyncio.run(svc.ai_recommendations("v1", metrics, base))
    assert source == "deterministic"
    assert recs == base

    async def _ai(_vid, _modules):
        return {
            "recommendations": [
                {
                    "title": "AI: charge off-peak",
                    "detail": "Shift charging to overnight tariffs.",
                    "priority": "high",
                    "recommended_mode": "EV",
                    "estimated_savings_per_100km": 4.5,
                }
            ]
        }

    monkeypatch.setattr(svc, "run_advisor_ai", _ai)
    source, recs = asyncio.run(svc.ai_recommendations("v1", metrics, base))
    assert source == "ai"
    assert recs[0]["title"] == "AI: charge off-peak"
    # deterministic recommendation is still preserved
    assert any(r["title"] == "Use EV mode where possible" for r in recs)


def test_electricity_efficiency_chain():
    rows = [
        _charge(id="a", charge_date=date(2026, 1, 1), odometer_km=1000, kwh=40, total_cost=12),
        _charge(id="b", charge_date=date(2026, 1, 5), odometer_km=1500, kwh=45, total_cost=13.5),
        _charge(
            id="c",
            charge_date=date(2026, 1, 6),
            odometer_km=1600,
            kwh=10,
            total_cost=3,
            is_full_charge=False,
        ),
    ]
    elec_svc.apply_efficiency_chain(rows)
    by_id = {r.id: r for r in rows}
    assert by_id["a"].distance_km is None
    assert by_id["b"].distance_km == 500.0
    assert by_id["b"].km_per_kwh == round(500 / 45, 2)
    assert by_id["b"].cost_per_km == round(13.5 / 500, 4)
    assert by_id["c"].distance_km is None
    assert by_id["c"].km_per_kwh is None


def test_charge_schema_crud_fields_and_validation():
    payload = ChargeSessionCreate(
        charge_date=date(2026, 1, 2),
        odometer_km=1200,
        kwh=40,
        price_per_kwh=0.3,
    )
    assert payload.is_full_charge is True
    assert payload.total_cost is None
    with pytest.raises(Exception):
        ChargeSessionCreate(
            charge_date=date(2026, 1, 2), odometer_km=1200, kwh=0, price_per_kwh=0.3
        )
    fields = set(ChargeSessionOut.model_fields)
    for key in (
        "charge_date",
        "odometer_km",
        "kwh",
        "price_per_kwh",
        "total_cost",
        "is_full_charge",
        "km_per_kwh",
        "cost_per_km",
        "notes",
        "receipt_id",
    ):
        assert key in fields


def test_vehicle_profile_accepts_phev_powertrain():
    v = VehicleCreate(nickname="Outlander", powertrain="PHEV")
    assert v.powertrain is PowertrainType.PHEV
    assert v.model_dump()["powertrain"] == "PHEV"


def test_routes_registered():
    from app.api.v1 import api_router

    paths = {getattr(r, "path", "") for r in api_router.routes}
    expected = {
        "/vehicles/{vehicle_id}/electricity",
        "/vehicles/{vehicle_id}/electricity/{session_id}",
        "/vehicles/{vehicle_id}/electricity/stats",
        "/vehicles/{vehicle_id}/phev/metrics",
        "/vehicles/{vehicle_id}/phev/timeline",
        "/vehicles/{vehicle_id}/phev/recommendations",
        "/vehicles/{vehicle_id}/phev/export.csv",
    }
    assert expected <= paths
