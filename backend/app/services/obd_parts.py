"""OBD-II fault code -> recommended replacement parts mapping (AUT-2051).

Deterministic rule-based mapping with fitment confidence derived from vehicle
identity (VIN/YMM/engine). Each recommendation carries a deep-link URL to the
shopping cart (Supercheap Auto spare-parts category) so the diagnostics screen
can one-tap add-to-cart.
"""

from __future__ import annotations

# DTC code (or prefix) -> list of recommended parts.
# Each entry: (part_name, part_category, confidence_base, reason)
_DTC_PARTS: dict[str, list[tuple[str, str, float, str]]] = {
    "P0100": [("Mass Air Flow Sensor", "engine", 0.9, "MAF circuit malfunction")],
    "P0101": [("Mass Air Flow Sensor", "engine", 0.85, "MAF range/performance")],
    "P0102": [("Mass Air Flow Sensor", "engine", 0.9, "MAF low input")],
    "P0103": [("Mass Air Flow Sensor", "engine", 0.9, "MAF high input")],
    "P0110": [("Intake Air Temperature Sensor", "engine", 0.9, "IAT circuit malfunction")],
    "P0115": [("Engine Coolant Temperature Sensor", "cooling", 0.9, "ECT circuit malfunction")],
    "P0120": [("Throttle Position Sensor", "engine", 0.9, "TPS circuit malfunction")],
    "P0128": [("Thermostat", "cooling", 0.9, "Coolant below regulating temp")],
    "P0130": [("Oxygen Sensor (Bank1 S1)", "exhaust", 0.9, "O2 sensor circuit malfunction")],
    "P0131": [("Oxygen Sensor (Bank1 S1)", "exhaust", 0.9, "O2 sensor low voltage")],
    "P0132": [("Oxygen Sensor (Bank1 S1)", "exhaust", 0.9, "O2 sensor high voltage")],
    "P0133": [("Oxygen Sensor (Bank1 S1)", "exhaust", 0.85, "O2 sensor slow response")],
    "P0135": [("Oxygen Sensor Heater (Bank1 S1)", "exhaust", 0.9, "O2 heater circuit malfunction")],
    "P0141": [("Oxygen Sensor Heater (Bank1 S2)", "exhaust", 0.9, "O2 heater circuit malfunction")],
    "P0171": [("Air Filter", "engine", 0.7, "System too lean"), ("Fuel Injector", "fuel", 0.6, "Lean condition")],
    "P0172": [("Fuel Injector", "fuel", 0.7, "System too rich")],
    "P0174": [("Air Filter", "engine", 0.7, "System too lean bank 2")],
    "P0175": [("Fuel Injector", "fuel", 0.7, "System too rich bank 2")],
    "P0200": [("Fuel Injector", "fuel", 0.9, "Injector circuit malfunction")],
    "P0300": [("Spark Plug", "ignition", 0.8, "Random misfire"), ("Ignition Coil", "ignition", 0.75, "Random misfire")],
    "P0325": [("Knock Sensor", "engine", 0.9, "Knock sensor circuit malfunction")],
    "P0335": [("Crankshaft Position Sensor", "engine", 0.9, "CKP circuit malfunction")],
    "P0340": [("Camshaft Position Sensor", "engine", 0.9, "CMP circuit malfunction")],
    "P0400": [("EGR Valve", "exhaust", 0.9, "EGR flow malfunction")],
    "P0401": [("EGR Valve", "exhaust", 0.9, "EGR insufficient flow")],
    "P0402": [("EGR Valve", "exhaust", 0.9, "EGR excessive flow")],
    "P0420": [("Catalytic Converter", "exhaust", 0.85, "Catalyst efficiency below threshold")],
    "P0430": [("Catalytic Converter", "exhaust", 0.85, "Catalyst efficiency below threshold bank 2")],
    "P0440": [("EVAP Purge Valve", "fuel", 0.85, "EVAP system malfunction")],
    "P0442": [("EVAP Purge Valve", "fuel", 0.8, "EVAP small leak")],
    "P0455": [("EVAP Purge Valve", "fuel", 0.8, "EVAP large leak")],
    "P0500": [("Vehicle Speed Sensor", "electrical", 0.9, "VSS circuit malfunction")],
    "P0505": [("Idle Air Control Valve", "engine", 0.9, "Idle control malfunction")],
    "P0562": [("Alternator", "electrical", 0.8, "System voltage low")],
    "P0563": [("Voltage Regulator", "electrical", 0.8, "System voltage high")],
    "P0700": [("Transmission Control Module", "transmission", 0.7, "Transmission control malfunction")],
    "P0715": [("Input Speed Sensor", "transmission", 0.9, "Turbine speed sensor malfunction")],
    "P0720": [("Output Speed Sensor", "transmission", 0.9, "Output speed sensor malfunction")],
    "P0730": [("Transmission Fluid", "transmission", 0.7, "Incorrect gear ratio")],
    "P0740": [("Torque Converter", "transmission", 0.8, "TCC circuit malfunction")],
}

# Prefix fallbacks for misfire codes P0301..P0308
for _cyl in range(1, 9):
    _DTC_PARTS[f"P030{_cyl}"] = [("Spark Plug", "ignition", 0.85, f"Cylinder {_cyl} misfire"), ("Ignition Coil", "ignition", 0.8, f"Cylinder {_cyl} misfire")]


def _fitment_confidence(base: float, vehicle) -> float:
    """Adjust confidence based on vehicle identity completeness."""
    score = base
    if getattr(vehicle, "make", None) and getattr(vehicle, "model", None):
        score = min(1.0, score + 0.05)
    if getattr(vehicle, "year", None):
        score = min(1.0, score + 0.05)
    if getattr(vehicle, "engine", None):
        score = min(1.0, score + 0.05)
    if getattr(vehicle, "vin", None):
        score = min(1.0, score + 0.1)
    return round(score, 2)


def recommend_parts_for_codes(codes: list[str], vehicle) -> list[dict]:
    """Return recommended parts for the given fault codes with fitment confidence."""
    out: list[dict] = []
    seen: set[tuple[str, str]] = set()
    for raw in codes:
        code = (raw or "").strip().upper()
        entries = _DTC_PARTS.get(code)
        if not entries:
            # prefix-based fallback for generic codes
            if code.startswith("P03"):
                entries = [("Spark Plug", "ignition", 0.7, "Misfire/ignition fault"), ("Ignition Coil", "ignition", 0.65, "Misfire/ignition fault")]
            elif code.startswith("P01"):
                entries = [("Air Filter", "engine", 0.6, "Fuel/air metering fault"), ("MAF Sensor", "engine", 0.6, "Fuel/air metering fault")]
            elif code.startswith("P04"):
                entries = [("Catalytic Converter", "exhaust", 0.6, "Emission control fault")]
            else:
                entries = []
        for name, category, base, reason in entries:
            key = (code, name)
            if key in seen:
                continue
            seen.add(key)
            make = getattr(vehicle, "make", None) or ""
            model = getattr(vehicle, "model", None) or ""
            year = getattr(vehicle, "year", None)
            slug = category
            url = f"https://www.supercheapauto.com.au/spare-parts/{slug}"
            out.append({
                "code": code,
                "part_name": name,
                "part_category": category,
                "fitment_confidence": _fitment_confidence(base, vehicle),
                "reason": reason,
                "vehicle": {"make": make, "model": model, "year": year, "engine": getattr(vehicle, "engine", None), "vin": getattr(vehicle, "vin", None)},
                "cart_deep_link": url,
            })
    return out
