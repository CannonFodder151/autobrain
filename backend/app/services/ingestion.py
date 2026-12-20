"""Unified ingestion helpers: duplicate hints + CSV validation/parsing."""

import csv
import io
from datetime import date, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.fuel import FuelLog
from app.models.service import ServiceRecord

DUPLICATE_DAY_WINDOW = 2
DUPLICATE_ODO_WINDOW_KM = 50
DUPLICATE_COST_REL = 0.05
DUPLICATE_COST_ABS = 1.0

MAX_CSV_BYTES = 1_000_000
MAX_CSV_ROWS = 1000

SERVICE_COLUMNS = [
    "service_date", "odometer_km", "service_type", "description",
    "workshop", "cost", "currency", "notes",
]
SERVICE_REQUIRED = {"service_date", "odometer_km"}
FUEL_COLUMNS = [
    "fill_date", "odometer_km", "litres", "price_per_litre",
    "total_cost", "is_full_tank", "notes",
]
FUEL_REQUIRED = {"fill_date", "odometer_km", "litres", "price_per_litre"}

KINDS = ("service", "fuel")

TEMPLATES = {
    "service": {
        "columns": SERVICE_COLUMNS,
        "required_columns": sorted(SERVICE_REQUIRED),
        "example_rows": [
            {
                "service_date": "2026-01-15",
                "odometer_km": "12000",
                "service_type": "scheduled",
                "description": "Oil and filter change",
                "workshop": "Auto Shop",
                "cost": "180.00",
                "currency": "AUD",
                "notes": "",
            }
        ],
    },
    "fuel": {
        "columns": FUEL_COLUMNS,
        "required_columns": sorted(FUEL_REQUIRED),
        "example_rows": [
            {
                "fill_date": "2026-01-15",
                "odometer_km": "12000",
                "litres": "45.0",
                "price_per_litre": "2.10",
                "total_cost": "94.50",
                "is_full_tank": "true",
                "notes": "",
            }
        ],
    },
}

_LEGACY_OIL_TYPES = frozenset({"oil", "oil_change"})

def _parse_date(value: str | None, field: str, errors: list[str]) -> date | None:
    if value is None or str(value).strip() == "":
        errors.append(f"{field} is required")
        return None
    try:
        return date.fromisoformat(str(value).strip())
    except ValueError:
        errors.append(f"{field} must be an ISO date (YYYY-MM-DD)")
        return None

def _parse_float(
    value: str | None, field: str, errors: list[str], *, default=None, gt: float | None = None, ge: float | None = None
) -> float | None:
    if value is None or str(value).strip() == "":
        if default is not None:
            return default
        errors.append(f"{field} is required")
        return None
    try:
        num = float(str(value).strip())
    except ValueError:
        errors.append(f"{field} must be a number")
        return None
    if num != num or num in (float("inf"), float("-inf")):
        errors.append(f"{field} must be a finite number")
        return None
    if gt is not None and num <= gt:
        errors.append(f"{field} must be greater than {gt}")
        return None
    if ge is not None and num < ge:
        errors.append(f"{field} must be at least {ge}")
        return None
    return num

def _parse_int(value: str | None, field: str, errors: list[str], *, ge: int | None = None) -> int | None:
    if value is None or str(value).strip() == "":
        errors.append(f"{field} is required")
        return None
    try:
        num = int(float(str(value).strip())) if "." in str(value) else int(str(value).strip())
        if float(str(value).strip()) != num:
            errors.append(f"{field} must be an integer")
            return None
    except ValueError:
        errors.append(f"{field} must be an integer")
        return None
    if ge is not None and num < ge:
        errors.append(f"{field} must be at least {ge}")
        return None
    return num

def _parse_bool(value: str | None, default: bool = True) -> bool:
    if value is None or str(value).strip() == "":
        return default
    return str(value).strip().lower() in ("1", "true", "yes", "y", "t")

def validate_row(kind: str, raw: dict) -> tuple[dict, list[str]]:
    """Validate/normalise one raw CSV/JSON row. Returns (data, errors)."""
    errors: list[str] = []

    def s(key: str, max_len: int | None = None) -> str | None:
        val = raw.get(key)
        if val is None:
            return None
        val = str(val).strip()
        if val == "":
            return None
        if max_len and len(val) > max_len:
            errors.append(f"{key} must be at most {max_len} characters")
            return None
        return val

    if kind == "service":
        d = _parse_date(raw.get("service_date"), "service_date", errors)
        odo = _parse_int(raw.get("odometer_km"), "odometer_km", errors, ge=0)
        stype = s("service_type", 60) or "scheduled"
        if stype in _LEGACY_OIL_TYPES:
            stype = "scheduled"
        cost = _parse_float(raw.get("cost"), "cost", errors, default=0.0, ge=0)
        data = {
            "service_date": d.isoformat() if d else None,
            "odometer_km": odo,
            "service_type": stype,
            "description": s("description"),
            "workshop": s("workshop", 255),
            "cost": cost,
            "currency": s("currency", 8) or "AUD",
            "notes": s("notes"),
        }
        return data, errors

    if kind == "fuel":
        d = _parse_date(raw.get("fill_date"), "fill_date", errors)
        odo = _parse_int(raw.get("odometer_km"), "odometer_km", errors, ge=0)
        litres = _parse_float(raw.get("litres"), "litres", errors, gt=0)
        ppl = _parse_float(raw.get("price_per_litre"), "price_per_litre", errors, gt=0)
        raw_total = raw.get("total_cost")
        total = None
        if raw_total is not None and str(raw_total).strip() != "":
            total = _parse_float(raw_total, "total_cost", errors, gt=0)
        if total is None and litres is not None and ppl is not None and not any(
            "total_cost" in e for e in errors
        ):
            total = round(litres * ppl, 2)
        data = {
            "fill_date": d.isoformat() if d else None,
            "odometer_km": odo,
            "litres": litres,
            "price_per_litre": ppl,
            "total_cost": total,
            "is_full_tank": _parse_bool(raw.get("is_full_tank"), True),
            "notes": s("notes", 500),
        }
        return data, errors

    raise ValueError(f"unsupported kind: {kind}")

def parse_csv(kind: str, data: bytes) -> tuple[list[str], list[tuple[int, dict, list[str]]]]:
    """Parse CSV bytes into validated rows: [(row_number, data, errors)].

    Raises ValueError for structural problems (decode, missing headers, size/row caps).
    """
    if len(data) > MAX_CSV_BYTES:
        raise ValueError(f"CSV too large (max {MAX_CSV_BYTES // 1024} KB)")
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise ValueError("CSV must be UTF-8 encoded") from exc

    reader = csv.DictReader(io.StringIO(text))
    headers = [h.strip() for h in (reader.fieldnames or []) if h]
    required = SERVICE_REQUIRED if kind == "service" else FUEL_REQUIRED
    missing = sorted(required - set(headers))
    if missing:
        raise ValueError(f"Missing required column(s): {', '.join(missing)}")

    out: list[tuple[int, dict, list[str]]] = []
    raw_count = 0
    for idx, row in enumerate(reader, start=2):
        if all((v is None or str(v).strip() == "") for v in row.values()):
            continue
        raw_count += 1
        if raw_count > MAX_CSV_ROWS:
            raise ValueError(f"CSV too many rows (max {MAX_CSV_ROWS})")
        cleaned = {(k or "").strip(): v for k, v in row.items() if k is not None}
        parsed, errors = validate_row(kind, cleaned)
        out.append((idx, parsed, errors))
    return headers, out

def _similar(cost_a: float | None, cost_b: float | None, odo_a: int | None, odo_b: int | None) -> bool:
    cost_close = False
    if cost_a is not None and cost_b is not None:
        tol = max(DUPLICATE_COST_ABS, DUPLICATE_COST_REL * max(abs(cost_a), abs(cost_b)))
        cost_close = abs(cost_a - cost_b) <= tol
    odo_close = False
    if odo_a is not None and odo_b is not None:
        odo_close = abs(int(odo_a) - int(odo_b)) <= DUPLICATE_ODO_WINDOW_KM
    return cost_close or odo_close

async def duplicate_hints(
    db: AsyncSession,
    vehicle_id: str,
    kind: str,
    *,
    when: date,
    total: float | None = None,
    odometer_km: int | None = None,
) -> list[dict]:
    """Lightweight non-blocking duplicate candidate lookup."""
    lo = when - timedelta(days=DUPLICATE_DAY_WINDOW)
    hi = when + timedelta(days=DUPLICATE_DAY_WINDOW)
    out: list[dict] = []
    if kind == "service":
        rows = list((await db.scalars(
            select(ServiceRecord).where(
                ServiceRecord.vehicle_id == vehicle_id,
                ServiceRecord.service_date >= lo,
                ServiceRecord.service_date <= hi,
            ).order_by(ServiceRecord.service_date.desc())
        )).all())
        for r in rows:
            if not _similar(total, r.cost, odometer_km, r.odometer_km):
                continue
            summary = r.service_type
            if r.description:
                summary = f"{summary}: {r.description}"
            out.append({
                "id": r.id,
                "date": r.service_date.isoformat(),
                "summary": summary[:200],
                "cost": r.cost,
                "odometer_km": r.odometer_km,
            })
    elif kind == "fuel":
        rows = list((await db.scalars(
            select(FuelLog).where(
                FuelLog.vehicle_id == vehicle_id,
                FuelLog.fill_date >= lo,
                FuelLog.fill_date <= hi,
            ).order_by(FuelLog.fill_date.desc())
        )).all())
        for r in rows:
            if not _similar(total, r.total_cost, odometer_km, r.odometer_km):
                continue
            summary = f"Fuel {r.litres:.1f}L"
            if r.notes:
                summary = f"{summary} — {r.notes}"
            out.append({
                "id": r.id,
                "date": r.fill_date.isoformat(),
                "summary": summary[:200],
                "cost": r.total_cost,
                "odometer_km": r.odometer_km,
            })
    else:
        raise ValueError(f"unsupported kind: {kind}")
    return out

def ref_dt(d: date) -> datetime:
    return datetime.combine(d, datetime.min.time())
