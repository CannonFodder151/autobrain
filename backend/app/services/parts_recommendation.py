"""OBD2 fault-code -> parts recommendation engine (AUT-2045).

Maps saved OBD-II fault codes to recommended replacement parts, each with a
fitment confidence score derived from the vehicle's VIN / YMM / engine.

Fitment confidence is deterministic and degrades gracefully as less vehicle
identity is available:

  * VIN present            -> 0.95 (VIN-verified fitment)
  * YMM + engine present   -> 0.85
  * YMM present            -> 0.70
  * YMM partial (make+model)-> 0.50
  * nothing                -> 0.30

Reuses the existing OBD_RULES / PART_NUMBERS / PART_COSTS tables from
``app.services.ai_fallbacks`` so fault-code -> parts mapping stays in one
place.
"""

from app.services.ai_fallbacks import OBD_RULES, PART_COSTS, PART_NUMBERS


def _fitment_confidence(vehicle: dict | None) -> tuple[float, str, str]:
    """Return (confidence, basis, reason) for fitting parts to ``vehicle``."""
    vehicle = vehicle or {}
    vin = vehicle.get("vin")
    make = vehicle.get("make")
    model = vehicle.get("model")
    year = vehicle.get("year")
    engine = vehicle.get("engine")

    if vin:
        return 0.95, "vin", f"VIN-verified fitment ({vin})"
    if make and model and year and engine:
        return 0.85, "ymm+engine", f"{year} {make} {model} ({engine}) fitment"
    if make and model and year:
        return 0.70, "ymm", f"{year} {make} {model} fitment"
    if make and model:
        return 0.50, "ymm-partial", f"{make} {model} fitment (year unknown)"
    return 0.30, "none", "No vehicle identity recorded; fitment unverified"


def recommend_parts_for_codes(
    obd_codes: list[str], vehicle: dict | None
) -> list[dict]:
    """Map OBD fault codes to recommended replacement parts with fitment."""
    obd_codes = [str(c).upper() for c in obd_codes if c]
    confidence, basis, reason = _fitment_confidence(vehicle)

    seen: dict[str, dict] = {}
    for code_prefix, _label, _cause, parts, _cost in OBD_RULES:
        matched = any(
            str(c).startswith(code_prefix) for c in obd_codes
        ) or any(code_prefix in str(c) for c in obd_codes)
        if not matched:
            continue
        for part_name in parts:
            key = part_name.lower().strip()
            if key in seen:
                continue
            seen[key] = {
                "code": code_prefix,
                "name": part_name,
                "part_number": PART_NUMBERS.get(key),
                "sku": PART_NUMBERS.get(key),
                "category": "replacement",
                "estimated_cost": PART_COSTS.get(key),
                "fitment_confidence": confidence,
                "fitment_basis": basis,
                "fitment_reason": reason,
            }

    return list(seen.values())
