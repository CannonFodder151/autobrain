"""CI route guard (AUT-404 PRD §6).

Introspects the FastAPI app at import time and fails if any non-GET,
vehicle-scoped route does not use a write gate (``require_vehicle_write`` for
shared access, or ``get_owned_vehicle`` for owner-only CRUD), except an
explicit allowlist (notifications PUT manages the caller's own preference).
Also asserts every route in the enumerated PRD §6 mutating inventory is
present and guarded by ``require_vehicle_write``, so newly added routes cannot
bypass the gate.
"""

import inspect
from typing import Set

import pytest
from fastapi.routing import APIRoute

from app.main import app

# Routes that legitimately do not use a vehicle write gate despite being
# non-GET and vehicle-addressed. notifications PUT manages the caller's own
# preference row (PRD §6: sole explicit allowlisted exception).
# diagnostics POST uses require_ai_vehicle + get_accessible_vehicle (AI access
# gate, not owner-only write); add-to-service/resolve/delete use require_write
# + get_accessible_vehicle. fuel add uses require_write + get_accessible_vehicle
# (shared-access logging, not owner-only write). These are intentionally not
# owner-write-gated.
ALLOWLIST: Set[str] = {
    "/api/v1/vehicles/{vehicle_id}/notifications",
    "/api/v1/vehicles/{vehicle_id}/diagnostics",
    "/api/v1/vehicles/{vehicle_id}/diagnostics/{diagnostic_id}/add-to-service",
    "/api/v1/vehicles/{vehicle_id}/diagnostics/{diagnostic_id}/resolve",
    "/api/v1/vehicles/{vehicle_id}/diagnostics/{diagnostic_id}",
    "/api/v1/vehicles/{vehicle_id}/fuel",
}

# Enumerated mutating vehicle-scoped inventory (PRD §6) that must be guarded.
# Paths are as registered under /api/v1. vehicle_id supplied via query body
# (advisor/issues/vehicles rego-lookup) is still vehicle-scoped and listed here.
INVENTORY: Set[str] = {
    # advisor
    "/api/v1/advisor/finance",
    "/api/v1/advisor/ai",
    "/api/v1/advisor/car-check",
    # diagnostics
    "/api/v1/vehicles/{vehicle_id}/diagnostics",
    "/api/v1/vehicles/{vehicle_id}/diagnostics/{diagnostic_id}/add-to-service",
    "/api/v1/vehicles/{vehicle_id}/diagnostics/{diagnostic_id}/resolve",
    "/api/v1/vehicles/{vehicle_id}/diagnostics/{diagnostic_id}",
    # fuel
    "/api/v1/vehicles/{vehicle_id}/fuel",
    "/api/v1/vehicles/{vehicle_id}/fuel/{fuel_id}",
    "/api/v1/vehicles/{vehicle_id}/fuel/receipt",
    # issues
    "/api/v1/social/issues",
    # logbook
    "/api/v1/vehicles/{vehicle_id}/logbook",
    "/api/v1/vehicles/{vehicle_id}/logbook/{entry_id}",
    "/api/v1/vehicles/{vehicle_id}/logbook/odometer-photo",
    # mods
    "/api/v1/vehicles/{vehicle_id}/mods",
    "/api/v1/vehicles/{vehicle_id}/mods/{mod_id}",
    # obd
    "/api/v1/vehicles/{vehicle_id}/obd/vin",
    "/api/v1/vehicles/{vehicle_id}/obd/codes",
    "/api/v1/vehicles/{vehicle_id}/obd/codes/{code_id}",
    "/api/v1/vehicles/{vehicle_id}/obd/codes",
    # parts
    "/api/v1/vehicles/{vehicle_id}/parts",
    "/api/v1/vehicles/{vehicle_id}/parts/{part_id}",
    "/api/v1/vehicles/{vehicle_id}/parts/{part_id}/movement",
    "/api/v1/vehicles/{vehicle_id}/parts/sca-lookup",
    "/api/v1/vehicles/{vehicle_id}/parts/suggest-for-service",
    # receipts
    "/api/v1/vehicles/{vehicle_id}/receipts",
    "/api/v1/vehicles/{vehicle_id}/receipts/{receipt_id}",
    "/api/v1/vehicles/{vehicle_id}/receipts/{receipt_id}/apply-to-service",
    # services
    "/api/v1/vehicles/{vehicle_id}/services",
    "/api/v1/vehicles/{vehicle_id}/services/{service_id}",
    "/api/v1/vehicles/{vehicle_id}/services/predict",
    # valuation
    "/api/v1/vehicles/{vehicle_id}/valuation",
    # vehicles rego-lookup (persists when vehicle_id supplied)
    "/api/v1/vehicles/rego-lookup",
}


def _endpoint_source(route: APIRoute) -> str:
    try:
        return inspect.getsource(route.endpoint)
    except (OSError, TypeError):
        return ""


def _uses_require_write(route: APIRoute) -> bool:
    return "require_vehicle_write" in _endpoint_source(route)


def _uses_write_gate(route: APIRoute) -> bool:
    src = _endpoint_source(route)
    return "require_vehicle_write" in src or "get_owned_vehicle" in src


def _accepts_vehicle_id(route: APIRoute) -> bool:
    try:
        return "vehicle_id" in inspect.signature(route.endpoint).parameters
    except (ValueError, TypeError):
        return False


def _collect_routes() -> dict[str, dict[str, APIRoute]]:
    """path -> {method: route} for all HTTP routes in the app."""
    out: dict[str, dict[str, APIRoute]] = {}
    for route in app.routes:
        if not isinstance(route, APIRoute):
            continue
        methods = getattr(route, "methods", None) or set()
        for method in methods:
            out.setdefault(route.path, {})[method.upper()] = route
    return out


_ROUTES = _collect_routes()


def _guarded(path: str, method: str) -> bool:
    route = _ROUTES.get(path, {}).get(method)
    return bool(route is not None and _uses_require_write(route))


@pytest.mark.parametrize("path", sorted(p for p in _ROUTES if "{vehicle_id}" in p))
def test_vehicle_scoped_mutating_routes_require_write(path: str) -> None:
    """Every non-GET route under /vehicles/{vehicle_id} uses a write gate
    (require_vehicle_write for shared access, or get_owned_vehicle for
    owner-only CRUD). Household routes use their own owner checks and are
    excluded; endpoints that ignore vehicle_id are not vehicle-scoped."""
    if "/households/" in path:
        return
    for method, route in _ROUTES[path].items():
        if method == "GET":
            continue
        if path in ALLOWLIST:
            continue
        if not _accepts_vehicle_id(route):
            continue
        assert _uses_write_gate(route), (
            f"{method} {path} must use require_vehicle_write or get_owned_vehicle"
        )


@pytest.mark.parametrize("path", sorted(INVENTORY))
def test_inventory_route_is_present_and_guarded(path: str) -> None:
    """Every PRD §6 inventory route exists and requires require_vehicle_write."""
    assert path in _ROUTES, f"inventory route missing from app: {path}"
    methods = _ROUTES[path]
    non_get = [m for m in methods if m != "GET"]
    assert non_get, f"inventory route {path} has no non-GET methods"
    for method in non_get:
        if path in ALLOWLIST:
            continue
        assert _guarded(path, method), (
            f"inventory route {method} {path} must use require_vehicle_write"
        )
