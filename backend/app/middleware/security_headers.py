"""Security response headers middleware (AUT-1034 finding: no HSTS/secure headers).

Adds a restrictive default set of headers to every response so the backend does
not rely solely on the reverse proxy for defense-in-depth:

- Strict-Transport-Security (HSTS) — enforce HTTPS for one year, preloadable.
- X-Content-Type-Options: nosniff — stop MIME sniffing.
- X-Frame-Options: DENY — prevent clickjacking via framing.
- Referrer-Policy: no-referrer — never leak URLs to third parties.

Existing values set by route handlers or other middleware are preserved (never
overridden) so rate-limit and CORS headers survive.
"""

from collections.abc import Callable

from fastapi import Request, Response
from starlette.middleware.base import BaseHTTPMiddleware

# Values mirror nginx hardening guidance; HSTS max-age=1 year, includeSubDomains.
SECURITY_HEADERS: dict[str, str] = {
    "Strict-Transport-Security": "max-age=31536000; includeSubDomains; preload",
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
}


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    """Append security headers to every response without clobbering existing ones."""

    async def dispatch(self, request: Request, call_next: Callable) -> Response:
        response = await call_next(request)
        for name, value in SECURITY_HEADERS.items():
            response.headers.setdefault(name, value)
        return response
