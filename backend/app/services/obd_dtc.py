"""Generic OBD-II DTC description enrichment.

Covers the common generic powertrain/chassis/body/network codes and falls back
to deterministic system/cylinder descriptions so every stored code carries a
human-readable description.
"""

import re

_DTC_RE = re.compile(r"^[PCBU][0-9A-F]{4}$")

GENERIC_DTC_DESCRIPTIONS: dict[str, str] = {
    "P0100": "Mass or volume air flow circuit malfunction",
    "P0101": "Mass or volume air flow circuit range/performance",
    "P0102": "Mass or volume air flow circuit low input",
    "P0103": "Mass or volume air flow circuit high input",
    "P0110": "Intake air temperature sensor circuit malfunction",
    "P0113": "Intake air temperature sensor circuit high input",
    "P0115": "Engine coolant temperature sensor circuit malfunction",
    "P0117": "Engine coolant temperature sensor circuit low input",
    "P0118": "Engine coolant temperature sensor circuit high input",
    "P0120": "Throttle position sensor circuit malfunction",
    "P0121": "Throttle position sensor range/performance",
    "P0125": "Insufficient coolant temperature for closed loop fuel control",
    "P0128": "Coolant thermostat temperature below regulating temperature",
    "P0130": "Oxygen sensor circuit malfunction (bank 1 sensor 1)",
    "P0131": "Oxygen sensor circuit low voltage (bank 1 sensor 1)",
    "P0132": "Oxygen sensor circuit high voltage (bank 1 sensor 1)",
    "P0133": "Oxygen sensor circuit slow response (bank 1 sensor 1)",
    "P0134": "Oxygen sensor circuit no activity detected (bank 1 sensor 1)",
    "P0135": "Oxygen sensor heater circuit malfunction (bank 1 sensor 1)",
    "P0141": "Oxygen sensor heater circuit malfunction (bank 1 sensor 2)",
    "P0171": "System too lean (bank 1)",
    "P0172": "System too rich (bank 1)",
    "P0174": "System too lean (bank 2)",
    "P0175": "System too rich (bank 2)",
    "P0200": "Injector circuit malfunction",
    "P0300": "Random or multiple cylinder misfire detected",
    "P0301": "Cylinder 1 misfire detected",
    "P0302": "Cylinder 2 misfire detected",
    "P0303": "Cylinder 3 misfire detected",
    "P0304": "Cylinder 4 misfire detected",
    "P0305": "Cylinder 5 misfire detected",
    "P0306": "Cylinder 6 misfire detected",
    "P0307": "Cylinder 7 misfire detected",
    "P0308": "Cylinder 8 misfire detected",
    "P0325": "Knock sensor circuit malfunction (bank 1)",
    "P0335": "Crankshaft position sensor circuit malfunction",
    "P0340": "Camshaft position sensor circuit malfunction",
    "P0400": "Exhaust gas recirculation flow malfunction",
    "P0401": "Exhaust gas recirculation flow insufficient",
    "P0402": "Exhaust gas recirculation flow excessive",
    "P0420": "Catalyst system efficiency below threshold (bank 1)",
    "P0430": "Catalyst system efficiency below threshold (bank 2)",
    "P0440": "Evaporative emission system malfunction",
    "P0441": "Evaporative emission system incorrect purge flow",
    "P0442": "Evaporative emission system small leak detected",
    "P0446": "Evaporative emission system vent control circuit malfunction",
    "P0455": "Evaporative emission system large leak detected",
    "P0456": "Evaporative emission system very small leak detected",
    "P0500": "Vehicle speed sensor malfunction",
    "P0505": "Idle control system malfunction",
    "P0506": "Idle control system RPM lower than expected",
    "P0507": "Idle control system RPM higher than expected",
    "P0562": "System voltage low",
    "P0563": "System voltage high",
    "P0600": "Serial communication link malfunction",
    "P0601": "Internal control module memory check sum error",
    "P0606": "Control module processor fault",
    "P0700": "Transmission control system malfunction",
    "P0715": "Input/turbine speed sensor circuit malfunction",
    "P0720": "Output speed sensor circuit malfunction",
    "P0730": "Incorrect gear ratio",
    "P0740": "Torque converter clutch circuit malfunction",
    "C0035": "Left front wheel speed sensor circuit malfunction",
    "C0040": "Right front wheel speed sensor circuit malfunction",
    "B0001": "Driver frontal stage 1 deployment control",
    "U0100": "Lost communication with engine control module",
    "U0101": "Lost communication with transmission control module",
    "U0121": "Lost communication with ABS control module",
}


# Phase 0: no licensed manufacturer-specific definitions are ingested.
MANUFACTURER_DTC_DESCRIPTIONS: dict[str, str] = {}


def normalize_dtc(code: str) -> str:
    return (code or "").strip().upper()


def _describe_fallback(code: str) -> str:
    if not _DTC_RE.match(code):
        return f"Unrecognized diagnostic trouble code {code}"

    prefix, digits = code[0], code[1:]
    if prefix == "P":
        if digits.startswith("03"):
            cyl = int(digits[2:4]) if digits[2:4].isdigit() else 0
            if cyl:
                return f"Cylinder {cyl} misfire or ignition system fault"
            return "Ignition system or misfire fault"
        if digits.startswith("02"):
            return "Fuel injector circuit fault"
        if digits.startswith("04"):
            return "Emission control system fault"
        if digits.startswith("05"):
            return "Vehicle speed, idle control or auxiliary input fault"
        if digits.startswith("06"):
            return "Control module output circuit fault"
        if digits.startswith("07"):
            return "Transmission control system fault"
        if digits.startswith("0A") or digits.startswith("0B"):
            return "Hybrid propulsion system fault"
        if digits.startswith("00") or digits.startswith("01"):
            return "Fuel and air metering fault"
        return f"Generic powertrain diagnostic trouble code {code}"
    if prefix == "C":
        return "Chassis or ABS system fault"
    if prefix == "B":
        return "Body control system fault"
    return "Network communication fault"


def describe_dtc_with_source(code: str) -> tuple[str, str]:
    """Return (description, provenance) for a DTC code.

    Provenance is one of ``manufacturer``, ``generic_dictionary`` or
    ``generic_pattern_fallback``.
    """
    code = normalize_dtc(code)
    if code in MANUFACTURER_DTC_DESCRIPTIONS:
        return MANUFACTURER_DTC_DESCRIPTIONS[code], "manufacturer"
    if code in GENERIC_DTC_DESCRIPTIONS:
        return GENERIC_DTC_DESCRIPTIONS[code], "generic_dictionary"
    return _describe_fallback(code), "generic_pattern_fallback"


def description_source_for(code: str) -> str:
    return describe_dtc_with_source(code)[1]


def describe_dtc(code: str) -> str:
    """Return a readable description for a generic DTC code."""
    return describe_dtc_with_source(code)[0]


def enrich_codes(codes: list[str]) -> list[dict[str, str]]:
    """Return unique normalized codes with descriptions, preserving order."""
    seen: set[str] = set()
    out: list[dict[str, str]] = []
    for raw in codes:
        code = normalize_dtc(raw)
        if not code or code in seen:
            continue
        seen.add(code)
        out.append({"code": code, "description": describe_dtc(code)})
    return out


def enrich_codes_with_provenance(codes: list[str]) -> list[dict[str, str]]:
    """Like ``enrich_codes`` but includes ``descriptionSource`` provenance."""
    seen: set[str] = set()
    out: list[dict[str, str]] = []
    for raw in codes:
        code = normalize_dtc(raw)
        if not code or code in seen:
            continue
        seen.add(code)
        description, source = describe_dtc_with_source(code)
        out.append({
            "code": code,
            "description": description,
            "descriptionSource": source,
        })
    return out
