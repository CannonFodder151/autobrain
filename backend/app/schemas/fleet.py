from datetime import datetime

from pydantic import BaseModel, Field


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


class FleetAlertOut(BaseModel):
    id: str
    vehicle_id: str
    type: str
    severity: str
    ts: datetime
    acked_at: datetime | None = None
    acked_by: str | None = None


class FleetTelemetryAck(BaseModel):
    ok: bool = True

class FleetVehiclesPage(BaseModel):
    items: list[FleetVehicleOut]
    limit: int
    offset: int
    total: int
    has_more: bool

class FleetAlertsPage(BaseModel):
    items: list[FleetAlertOut]
    limit: int
    offset: int
    total: int
    has_more: bool
