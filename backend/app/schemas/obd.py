"""OBD-II code, live session and snapshot schemas."""

import math
import re
from datetime import datetime, timedelta, timezone
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.services.obd_dtc import normalize_dtc

_DTC_RE = re.compile(r"^[PCBU][0-9A-F]{4}$")
_MIN_CAPTURED_AT = datetime(2000, 1, 1, tzinfo=timezone.utc)
_MAX_CAPTURED_SKEW = timedelta(days=1)
_MONITORS_MAX_KEYS = 32
_MONITOR_KEY_MAX_LEN = 64
_MONITOR_STR_MAX_LEN = 128
_MONITOR_SEQ_MAX_LEN = 32
_MONITOR_MAX_DEPTH = 3
_MONITOR_MAX_NODES = 256


def _bound_captured_at(value: datetime | None) -> datetime | None:
    if value is None:
        return value
    aware = value if value.tzinfo else value.replace(tzinfo=timezone.utc)
    now = datetime.now(timezone.utc)
    if aware < _MIN_CAPTURED_AT or aware > now + _MAX_CAPTURED_SKEW:
        raise ValueError("captured_at out of allowed range")
    return value


def _validate_monitors(monitors: dict[str, Any]) -> dict[str, Any]:
    if len(monitors) > _MONITORS_MAX_KEYS:
        raise ValueError("too many readiness monitors")
    nodes = 0

    def walk(value: Any, depth: int) -> None:
        nonlocal nodes
        nodes += 1
        if nodes > _MONITOR_MAX_NODES:
            raise ValueError("readiness monitors payload too large")
        if depth > _MONITOR_MAX_DEPTH:
            raise ValueError("readiness monitors nested too deeply")
        if value is None or isinstance(value, bool):
            return
        if isinstance(value, int):
            return
        if isinstance(value, float):
            if not math.isfinite(value):
                raise ValueError("non-finite monitor value")
            return
        if isinstance(value, str):
            if len(value) > _MONITOR_STR_MAX_LEN:
                raise ValueError("monitor value too long")
            return
        if isinstance(value, list):
            if len(value) > _MONITOR_SEQ_MAX_LEN:
                raise ValueError("monitor list too long")
            for item in value:
                walk(item, depth + 1)
            return
        if isinstance(value, dict):
            if len(value) > _MONITOR_SEQ_MAX_LEN:
                raise ValueError("monitor mapping too large")
            for key, item in value.items():
                if not isinstance(key, str) or not key or len(key) > _MONITOR_KEY_MAX_LEN:
                    raise ValueError("invalid monitor key")
                walk(item, depth + 1)
            return
        raise ValueError("unsupported monitor value")

    for key, value in monitors.items():
        if not isinstance(key, str) or not key or len(key) > _MONITOR_KEY_MAX_LEN:
            raise ValueError("invalid monitor key")
        walk(value, 1)
    return monitors


class ObdCodeCreate(BaseModel):
    code: str = Field(min_length=1, max_length=16)
    description: str | None = None
    source: str = Field(default="obd", pattern="^(obd|manual)$")


class ObdCodeUpdate(BaseModel):
    description: str | None = None
    is_resolved: bool | None = None


class ObdCodeOut(BaseModel):
    id: str
    vehicle_id: str
    code: str
    description: str | None
    source: str
    is_resolved: bool
    created_at: datetime

    model_config = {"from_attributes": True}


class ObdVinRequest(BaseModel):
    vin: str = Field(min_length=5, max_length=17)


class ObdSettingsOut(BaseModel):
    enabled: bool
    auto_connect: bool


class ObdCodesReadRequest(BaseModel):
    codes: list[str] = Field(min_length=1, max_length=100)


class ObdClearedCode(BaseModel):
    code: str
    description: str


class ObdClearOut(BaseModel):
    cleared: int
    codes: list[ObdClearedCode]


class LiveSampleIn(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    captured_at: datetime | None = None
    rpm: float | None = None
    speed: float | None = None
    coolant: float | None = None
    load: float | None = None
    maf: float | None = None
    throttle: float | None = None
    iat: float | None = None
    lat: float | None = Field(default=None, ge=-90, le=90)
    lng: float | None = Field(default=None, ge=-180, le=180)

    @field_validator("captured_at")
    @classmethod
    def _check_captured_at(cls, value: datetime | None) -> datetime | None:
        return _bound_captured_at(value)

    @model_validator(mode="after")
    def _require_data(self) -> "LiveSampleIn":
        if not any(value is not None for value in self.model_dump().values()):
            raise ValueError("sample must contain at least one field")
        return self


class LiveSamplesIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    samples: list[LiveSampleIn] = Field(min_length=1, max_length=1000)


class LiveSampleOut(BaseModel):
    id: str
    session_id: str
    captured_at: datetime
    rpm: float | None
    speed: float | None
    coolant: float | None
    load: float | None
    maf: float | None
    throttle: float | None
    iat: float | None
    lat: float | None
    lng: float | None

    model_config = {"from_attributes": True}


class ObdSessionOut(BaseModel):
    id: str
    vehicle_id: str
    status: str
    started_at: datetime
    ended_at: datetime | None

    model_config = {"from_attributes": True}


class FreezeFrameIn(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    dtc: str = Field(min_length=1, max_length=16)
    captured_at: datetime | None = None
    rpm: float | None = None
    speed: float | None = None
    coolant: float | None = None
    load: float | None = None
    maf: float | None = None
    throttle: float | None = None
    iat: float | None = None

    @field_validator("dtc")
    @classmethod
    def _check_dtc(cls, value: str) -> str:
        code = normalize_dtc(value)
        if not _DTC_RE.match(code):
            raise ValueError("invalid DTC code")
        return code

    @field_validator("captured_at")
    @classmethod
    def _check_captured_at(cls, value: datetime | None) -> datetime | None:
        return _bound_captured_at(value)


class FreezeFrameOut(BaseModel):
    id: str
    vehicle_id: str
    dtc: str
    captured_at: datetime
    rpm: float | None
    speed: float | None
    coolant: float | None
    load: float | None
    maf: float | None
    throttle: float | None
    iat: float | None


class ReadinessIn(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    mil: bool
    dtc_count: int = Field(ge=0, le=1000)
    ready: bool
    monitors: dict[str, Any] = Field(default_factory=dict)
    captured_at: datetime | None = None

    @field_validator("monitors")
    @classmethod
    def _check_monitors(cls, value: dict[str, Any]) -> dict[str, Any]:
        return _validate_monitors(value)

    @field_validator("captured_at")
    @classmethod
    def _check_captured_at(cls, value: datetime | None) -> datetime | None:
        return _bound_captured_at(value)


class ReadinessOut(BaseModel):
    id: str
    vehicle_id: str
    mil: bool
    dtc_count: int
    ready: bool
    monitors: dict[str, Any]
    captured_at: datetime


class Mode6ItemIn(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)

    mid: str | int
    tid: str | int
    value: float | None = None
    raw: str | int | float | None = None


class Mode6Out(BaseModel):
    id: str
    vehicle_id: str
    mid: str
    tid: str
    value: float | None
    raw: str | None
    captured_at: datetime
