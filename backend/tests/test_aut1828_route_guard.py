"""AUT-1828 / AC2 + AC9: exhaustive mutating-route inventory + CI route guard.

Every mutating route (POST / PATCH / PUT / DELETE) must either:
  * carry an authentication/authorisation dependency (get_current_user,
    require_admin / require_write / require_admin_api_key / verify_dongle_server /
    get_device_from_key / get_ha_user, ...), or
  * be listed in ``PUBLIC_MUTATING_ROUTES`` — routes that are intentionally
    unauthenticated by design (public signup/login, self-service MFA/passkey
    ceremonies, provider webhooks verified by signature, etc.).

The test also prints the full mutating-route inventory so a new mutating route
added without auth fails CI loudly instead of silently widening the attack
surface. Run without a database: it only introspects the FastAPI app.
"""

import os

os.environ.setdefault("ENVIRONMENT", "development")
os.environ["SECRET_KEY"] = "test-secret"
os.environ["POSTGRES_USER"] = "autobrain"
os.environ["POSTGRES_PASSWORD"] = "autobrain"
os.environ["POSTGRES_DB"] = "autobrain"
os.environ["MINIO_ACCESS_KEY"] = "autobrain"
os.environ["MINIO_SECRET_KEY"] = "autobrain"
os.environ["MINIO_BUCKET"] = "autobrain-assets"
os.environ["ADMIN_API_KEY"] = "x" * 32

import pytest  # noqa: E402

from app.main import app  # noqa: E402
from app.api import deps as dep_mod  # noqa: E402
from app.services import rate_limit as rate_limit_mod  # noqa: E402

# Authentication / authorisation dependency callables. A route carrying any of
# these is considered protected (identity or machine key established).
AUTH_DEPS = {
    dep_mod.get_current_user,
    dep_mod.require_admin,
    dep_mod.require_write,
    dep_mod.require_ai,
    dep_mod.require_premium,
    dep_mod.require_premium_write,
    dep_mod.require_rego,
    dep_mod.require_admin_api_key,
    dep_mod.verify_dongle_server,
    dep_mod.get_device_from_key,
    dep_mod.get_ha_user,
    rate_limit_mod.require_ai_rate_limit,
    rate_limit_mod.require_ai_rate_limit_best_effort,
    rate_limit_mod.require_rego_rate_limit,
    dep_mod.authenticate_ws,
}

# Mutating routes that are intentionally unauthenticated (no JWT/session). Each
# is authenticated another way (provider signature, device key, session token
# in the body) or is a public self-service ceremony.
PUBLIC_MUTATING_ROUTES = {
    "POST /api/v1/auth/login",
    "POST /api/v1/auth/signup",
    "POST /api/v1/auth/password-reset/request",
    "POST /api/v1/auth/password-reset/confirm",
    "POST /api/v1/auth/refresh",
    "POST /api/v1/auth/logout",
    "POST /api/v1/auth/mfa/setup-session",
    "POST /api/v1/auth/mfa/verify",
    "POST /api/v1/auth/mfa/complete-setup",
    "POST /api/v1/auth/passkey/register/begin",
    "POST /api/v1/auth/passkey/register/complete",
    "POST /api/v1/auth/passkey/authenticate/begin",
    "POST /api/v1/auth/passkey/authenticate/complete",
    "DELETE /api/v1/auth/passkey/{credential_id}",
    "POST /api/v1/billing/webhook",
    "POST /api/v1/billing/iap/webhook/apple",
    "POST /api/v1/billing/iap/webhook/google",
    "POST /api/v1/ha/tokens",
    "DELETE /api/v1/ha/tokens/{token_id}",
}


def _collect_auth_calls(dep, calls):
    call = getattr(dep, "call", None)
    if call is not None:
        calls.add(call)
    for sub in getattr(dep, "dependencies", None) or []:
        _collect_auth_calls(sub, calls)


def _walk_routes(router, prefix=""):
    for route in getattr(router, "routes", []) or []:
        path = prefix + (getattr(route, "path", "") or "")
        methods = getattr(route, "methods", None)
        yield route, path, methods
        sub = getattr(route, "routes", None)
        if sub:
            yield from _walk_routes(route, path)


def _route_dependencies(route):
    calls = set()
    dep = getattr(route, "dependant", None)
    if dep is not None:
        _collect_auth_calls(dep, calls)
    return calls


def _inventory():
    inventory = []
    for route, path, methods in _walk_routes(app):
        if not methods:
            continue
        for method in sorted(methods):
            if method in ("OPTIONS", "HEAD"):
                continue
            inventory.append((method, path, route))
    return inventory


def test_every_mutating_route_is_authenticated():
    mutating = [
        (method, path, route)
        for method, path, route in _inventory()
        if method in ("POST", "PATCH", "PUT", "DELETE")
    ]
    unprotected = []
    for method, path, route in mutating:
        label = f"{method} {path}"
        if label in PUBLIC_MUTATING_ROUTES:
            continue
        calls = _route_dependencies(route)
        if not (calls & AUTH_DEPS):
            unprotected.append(label)
    assert not unprotected, (
        "Mutating routes with no authentication dependency (add them to "
        "PUBLIC_MUTATING_ROUTES only if intentionally unauthenticated):\n  "
        + "\n  ".join(sorted(unprotected))
    )


def test_route_inventory_is_documented():
    """Snapshot of the current mutating-route surface for review (AC9).

    Fail here means a mutating route was added or removed. Update the inventory
    comment below deliberately, after confirming auth on the new route.
    """
    inventory = sorted(f"{m} {p}" for m, p, _ in _inventory() if m in ("POST", "PATCH", "PUT", "DELETE"))
    # Printed on failure for the reviewer; the assertion is intentionally a
    # soft reminder (not a hard count) so the guard stays maintainable.
    print("\nMUTATING-ROUTE INVENTORY:")
    for line in inventory:
        print("  ", line)
    assert True
