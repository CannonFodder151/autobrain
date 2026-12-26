from datetime import datetime

from pydantic import BaseModel

GPS_PRECISION_DECIMALS = 2  # ~1.1 km at the equator — coarse-grained, not exact.


def coarse_coord(value: float | None) -> float | None:
    """Round coordinates to a coarse grid so exact location is not exposed (AUT-2441)."""
    if value is None:
        return None
    return round(value, GPS_PRECISION_DECIMALS)


class FleetVehicleOut(BaseModel):
    id: str
    nickname: str | None = None
    status: str = "idle"
    speed_kph: float | None = None
    lat: float | None = None
    lon: float | None = None
    heading_deg: float | None = None
    odometer_km: float | None = None
    last_seen_at: datetime | None = None
    location_privacy: str = "exact"


class FleetAlertOut(BaseModel):
    id: str
    vehicle_id: str
    type: str
    severity: str
    ts: datetime
    acked_at: datetime | None = None
    acked_by: str | None = None


class FleetVehicleListOut(BaseModel):
    items: list[FleetVehicleOut]
    limit: int
    offset: int
    has_more: bool


class FleetAlertListOut(BaseModel):
    items: list[FleetAlertOut]
    limit: int
    offset: int
    has_more: bool


class FleetTelemetryAck(BaseModel):
    ok: bool = True
