"""Service checklist templates (AUT-400 Phase 2).

Short, ordered, generic inspection/replacement steps keyed by service type.
All checks are sourced-safe: no invented torque/spec values, no repair-delay
or overclaim wording. Intervals come from the existing schedule map
(service_plan.PLAN_SERVICE_TYPES / odometer._VALID_SERVICE_TYPES).
"""

from __future__ import annotations

SCHEDULE_TYPES = (
    "scheduled",
    "tyre_rotation",
    "air_filter",
    "brake_fluid",
    "coolant",
    "transmission",
    "spark_plugs",
    "timing_belt",
    "brake_pads",
    "battery",
)

# Generic inspection/replacement steps per service type, ordered top-to-bottom
# so a technician can work through the list. No invented torque, spec, or
# delay data; wording describes checks only.
TEMPLATES: dict[str, list[str]] = {
    "scheduled": [
        "Confirm service interval and next due odometer reading",
        "Inspect engine oil level and condition",
        "Inspect brakes, tyres, lights, and wipers",
        "Check fluid levels and top up as needed",
        "Record odometer reading and update next due date",
    ],
    "tyre_rotation": [
        "Inspect tyre tread depth and wear pattern",
        "Check and adjust tyre pressures",
        "Rotate tyres to the vehicle rotation pattern",
        "Re-secure wheel nuts",
        "Record tyre condition and pressures",
    ],
    "air_filter": [
        "Inspect engine air filter condition",
        "Replace air filter if dirty or blocked",
        "Check air intake hose and connections",
        "Record filter condition at service",
    ],
    "brake_fluid": [
        "Inspect brake fluid level and condition",
        "Check for leaks at lines and connections",
        "Top up or replace brake fluid as needed",
        "Record brake fluid condition at service",
    ],
    "coolant": [
        "Inspect coolant level and condition",
        "Check radiator, hoses, and connections for leaks",
        "Top up or replace coolant as needed",
        "Record coolant condition at service",
    ],
    "transmission": [
        "Inspect transmission fluid level and condition",
        "Check for leaks at seals and connections",
        "Top up or replace transmission fluid as needed",
        "Record transmission condition at service",
    ],
    "spark_plugs": [
        "Inspect spark plug condition and wear",
        "Replace spark plugs due for service",
        "Check ignition leads and connections",
        "Record plug condition at service",
    ],
    "timing_belt": [
        "Inspect timing belt or chain condition",
        "Check tensioner and idler pulleys",
        "Replace timing belt due for service",
        "Record belt or chain condition at service",
    ],
    "brake_pads": [
        "Inspect brake pad thickness and wear",
        "Inspect brake discs and callipers",
        "Replace brake pads due for service",
        "Record pad and disc condition at service",
    ],
    "battery": [
        "Inspect battery terminals and connections",
        "Check battery charge and condition",
        "Clean terminals and secure hold-down",
        "Record battery condition at service",
    ],
}

DEFAULT_TEMPLATE = list(TEMPLATES["scheduled"])


def template_steps(service_type: str) -> list[str]:
    """Ordered checklist steps for a service type.

    Falls back to the generic scheduled checklist for unknown types so callers
    never receive None.
    """
    return list(TEMPLATES.get(service_type, DEFAULT_TEMPLATE))


def all_template_steps() -> dict[str, list[str]]:
    """Return a copy of every template (tests / introspection)."""
    return {key: list(value) for key, value in TEMPLATES.items()}


def normalize_steps_done(steps_done: list[int] | None, steps: list[str]) -> list[int]:
    """Validate and normalize `steps_done` indices against `steps`.

    Rejects duplicates, non-integers, negative values, and indices >= len(steps)
    with ValueError (callers map to 400). Returns sorted unique indices.
    """
    if steps_done is None:
        return []
    cleaned: list[int] = []
    seen: set[int] = set()
    for index in steps_done:
        if isinstance(index, bool) or not isinstance(index, int):
            raise ValueError("steps_done must contain only integers")
        if index < 0:
            raise ValueError("steps_done indices must be non-negative")
        if index >= len(steps):
            raise ValueError("steps_done index out of range")
        if index in seen:
            raise ValueError("steps_done contains a duplicate index")
        seen.add(index)
        cleaned.append(index)
    return sorted(cleaned)
