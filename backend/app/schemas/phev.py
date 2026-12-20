"""PHEV dual-source tracking schemas (AUT-459)."""

from datetime import date

from pydantic import BaseModel


class PhevMetricsOut(BaseModel):
    vehicle_id: str
    powertrain: str
    period_days: int | None = None
    kwh_per_100km: float | None = None
    l_per_100km: float | None = None
    cost_per_100km: float | None = None
    cost_per_km: float | None = None
    ev_cost_per_km: float | None = None
    fuel_cost_per_km: float | None = None
    ev_cost_per_100km: float | None = None
    fuel_cost_per_100km: float | None = None
    total_km: float = 0.0
    ev_km: float = 0.0
    ice_km: float = 0.0
    ev_ratio: float = 0.0
    fuel_litres: float = 0.0
    charge_kwh: float = 0.0
    fuel_cost: float = 0.0
    electricity_cost: float = 0.0
    total_cost: float = 0.0
    electricity_price_per_kwh: float
    fuel_price_per_litre: float
    fuel_events: int = 0
    charge_events: int = 0


class PhevTimelineEventOut(BaseModel):
    id: str
    event_type: str  # fuel | charge | trip
    title: str
    occurred_on: date | None = None
    odometer_km: int | None = None
    amount: float | None = None
    source_id: str | None = None
    litres: float | None = None
    kwh: float | None = None
    distance_km: float | None = None
    l_per_100km: float | None = None
    km_per_kwh: float | None = None
    cost_per_km: float | None = None
    ev_distance_km: float | None = None
    ice_distance_km: float | None = None
    charge_added_kwh: float | None = None
    notes: str | None = None


class PhevTimelineOut(BaseModel):
    vehicle_id: str
    events: list[PhevTimelineEventOut]


class PhevRecommendation(BaseModel):
    type: str = "mode_switch"
    title: str
    detail: str
    priority: str = "medium"
    recommended_mode: str | None = None
    estimated_savings_per_100km: float | None = None


class PhevRecommendationsOut(BaseModel):
    vehicle_id: str
    source: str = "deterministic"  # deterministic | ai
    recommendations: list[PhevRecommendation]
    metrics: PhevMetricsOut
