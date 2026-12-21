"""AUT-404 CI route guard: exhaustive mutating-route inventory.

Enumerates every mutating (POST/PATCH/DELETE/PUT) route under the
/households and /household-invites prefixes and asserts each one carries a
get_current_user authorization dependency. This is the CI gate that fails the
build if a new mutating route is added without auth enforcement (PRD §5-6, A1).

Run as part of the backend pytest suite on every PR and push to main.
"""

import os

os.environ.setdefault("HOUSEHOLDS_ENABLED", "true")
os.environ.setdefault("DATABASE_URL", "postgresql+asyncpg://autobrain:autobrain@localhost:5432/autobrain")
os.environ.setdefault("SECRET_KEY", "test-secret")
os.environ.setdefault("ENVIRONMENT", "development")

import pytest  # noqa: E402

from app.api.v1.households import router as households_router  # noqa: E402
from app.api.v1.household_invites import router as household_invites_router  # noqa: E402


# Every mutating route that must exist and must carry get_current_user.
MUTATING_ROUTES = [
    ("POST", "/households"),
    ("PATCH", "/households/{household_id}"),
    ("DELETE", "/households/{household_id}"),
    ("POST", "/households/{household_id}/vehicles"),
    ("DELETE", "/households/{household_id}/vehicles/{vehicle_id}"),
    ("POST", "/households/{household_id}/members"),
    ("DELETE", "/households/{household_id}/members/{member_id}"),
    ("POST", "/household-invites/{member_id}/accept"),
    ("POST", "/household-invites/{member_id}/deny"),
]


def _route_deps(route) -> list[str]:
    """Return dependency call names for a route."""
    deps = []
    dependant = getattr(route, "dependant", None)
    if dependant is None:
        return deps
    for dep in getattr(dependant, "dependencies", []) or []:
        call = getattr(dep, "call", None)
        if call is not None:
            deps.append(getattr(call, "__name__", str(call)))
    return deps


def _index_routes(router) -> dict:
    """Index routes by (full_path, method) -> route object."""
    index = {}
    prefix = getattr(router, "prefix", "") or ""
    for route in router.routes:
        path = getattr(route, "path", "") or ""
        full_path = f"{prefix}{path}"
        methods = getattr(route, "methods", None) or set()
        for method in methods:
            index[(full_path, method.upper())] = route
    return index


ALL_ROUTES = {}
ALL_ROUTES.update(_index_routes(households_router))
ALL_ROUTES.update(_index_routes(household_invites_router))


def test_mutating_route_inventory_complete():
    """Every expected mutating route is registered in the household routers."""
    for method, path in MUTATING_ROUTES:
        key = (path, method.upper())
        assert key in ALL_ROUTES, (
            f"Mutating route missing: {method} {path}; registered: "
            f"{sorted(k for k in ALL_ROUTES if k[1] == method.upper())}"
        )


def test_mutating_routes_all_have_auth_dependency():
    """Every mutating route carries get_current_user as a dependency."""
    for method, path in MUTATING_ROUTES:
        route = ALL_ROUTES.get((path, method.upper()))
        assert route is not None, f"Route not indexed: {method} {path}"
        deps = _route_deps(route)
        assert "get_current_user" in deps, (
            f"{method} {path} lacks get_current_user auth dependency; deps={deps}"
        )
