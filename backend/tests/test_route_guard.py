"""CI route guard (AUT-1828 AC2/AC9).

Every mutating route (POST / PUT / PATCH / DELETE) must enforce permission
(an auth/session dependency such as ``get_current_user`` / ``require_*`` or a
machine-to-machine key dependency). This test introspects the FastAPI route
registry at import time and fails the build if any mutating route is added
without protection — an exhaustive inventory with no DB required.

Run:
    cd backend && python3 -m pytest tests/test_route_guard.py -q
"""

import inspect

from fastapi.params import Depends

from app.api.deps import (
    get_current_user,
    require_admin,
    require_ai,
    require_premium,
    require_premium_write,
    require_rego,
    require_write,
    require_admin_api_key,
    verify_dongle_server,
    get_device_from_key,
    get_ha_user,
)
from app.main import app
from app.services.rate_limit import require_rego_rate_limit

MUTATING = {"POST", "PUT", "PATCH", "DELETE"}

# Dependency callables that count as permission enforcement on a route.
AUTH_DEPS = {
    get_current_user,
    require_admin,
    require_write,
    require_ai,
    require_premium,
    require_premium_write,
    require_rego,
    require_admin_api_key,
    verify_dongle_server,
    get_device_from_key,
    get_ha_user,
    require_rego_rate_limit,
}

# Mutating routes that intentionally do not require a caller session:
# public auth / password-reset / passkey entry points that authenticate via
# credentials or a challenge rather than an existing access token, and
# webhook endpoints that validate a provider signature inside the handler.
PUBLIC_MUTATING_ROUTES = {
    "/api/v1/auth/login",
    "/api/v1/auth/register",
    "/api/v1/auth/signup",
    "/api/v1/auth/password-reset/request",
    "/api/v1/auth/password-reset/confirm",
    "/api/v1/auth/mfa/verify",
    "/api/v1/auth/mfa/setup-session",
    "/api/v1/auth/mfa/complete-setup",
    "/api/v1/auth/refresh",
    "/api/v1/auth/logout",
    "/api/v1/auth/passkey/authenticate/begin",
    "/api/v1/auth/passkey/authenticate/complete",
    "/api/v1/billing/webhook",
    "/api/v1/billing/iap/webhook/apple",
    "/api/v1/billing/iap/webhook/google",
}


def _route_auth_deps(route) -> set:
    """Collect the auth-enforcing dependency callables bound to a route."""
    found = set()
    for dep in getattr(route, "dependencies", []) or []:
        cb = getattr(dep, "dependency", None)
        if cb is not None:
            found.add(cb)
    endpoint = getattr(route, "endpoint", None)
    if endpoint is not None:
        try:
            sig = inspect.signature(endpoint)
        except (ValueError, TypeError):
            sig = None
        if sig is not None:
            for param in sig.parameters.values():
                default = param.default
                if isinstance(default, Depends):
                    cb = getattr(default, "dependency", None)
                    if cb is not None:
                        found.add(cb)
    return found


def _mutating_routes():
    for route in app.routes:
        if getattr(route, "websocket", False):
            continue
        methods = getattr(route, "methods", None)
        if not methods or not (methods & MUTATING):
            continue
        yield route


def test_every_mutating_route_enforces_permission():
    unprotected = []
    for route in _mutating_routes():
        path = getattr(route, "path", "")
        if path in PUBLIC_MUTATING_ROUTES:
            continue
        deps = _route_auth_deps(route)
        if not (deps & AUTH_DEPS):
            unprotected.append((path, sorted(getattr(route, "methods") or [])))
    assert not unprotected, (
        "Mutating routes without permission enforcement: "
        + ", ".join(f"{p} {m}" for p, m in unprotected)
    )
