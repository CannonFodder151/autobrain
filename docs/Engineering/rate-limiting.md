# API Rate Limiting (AUT-1032)

AutoBrain enforces rate limits at three layers so no single user, IP, or
feature can exhaust shared resources (9Router spend, database, upstream feeds):

1. **Global per-IP middleware** — `RateLimitMiddleware` (AB-06)
2. **Per-user AI & rego limits** — `backend/app/services/rate_limit.py` (AUT-302 / AUT-1607)
3. **Auth endpoint limits** — `LOGIN_MAX_ATTEMPTS` / `LOGIN_WINDOW_SECONDS` (Security)

All limits are Redis-backed fixed-window counters and **fail-open** on Redis
unavailability (except the AI burst limit, which fail-closes with 503).

---

## 1. Global per-IP middleware — `RateLimitMiddleware`

Registered on the FastAPI app (`backend/app/main.py`). Applied to every request
before route handlers, keyed by client IP + route pattern.

| Setting | Value | Meaning |
|---------|-------|---------|
| Default limit | 60 req | per window |
| Default window | 60 s | per IP |

Per-route overrides (tighter limits on sensitive auth endpoints):

| Method | Path | Limit | Window |
|--------|------|-------|--------|
| POST | `/api/v1/auth/signup` | 5 | 60 s |
| POST | `/api/v1/auth/password-reset/request` | 3 | 60 s |
| POST | `/api/v1/auth/login` | 10 | 60 s |
| POST | `/api/v1/auth/mfa/verify` | 10 | 60 s |
| POST | `/api/v1/auth/mfa/complete-setup` | 10 | 60 s |

Path matching: exact match first, then prefix match on the normalized route
(e.g. `POST /api/v1/vehicles/...` matches the pattern if present).

Exempt paths: `OPTIONS`, `/health`, `/docs`, `/redoc`, `/openapi.json`, and
anything under `/api/v1/ai/` (AI routes use the per-user AI limiter instead).

On exceeding the limit, the middleware returns `429` with:

```json
{
  "detail": "Rate limit exceeded. Please slow down.",
  "retry_after": <seconds>
}
```

and headers `X-RateLimit-Limit`, `X-RateLimit-Remaining`,
`X-RateLimit-Reset`, `Retry-After`. Successful responses also carry
`X-RateLimit-*` headers.

Redis outage → fail-open (request proceeds, warning logged) so a Redis incident
cannot lock out the entire API.

---

## 2. Per-user limits — `backend/app/services/rate_limit.py`

Redis-backed fixed-window counters, shared across backend workers (correct for
multi-worker deploys, unlike process-local windows).

### AI rate limit — `require_ai_rate_limit` (fail-closed)

Two counters per user:

- **Burst**: `ai:burst:{user_id}:{window_index}` over
  `AI_RATE_WINDOW_SECONDS`, capped by `AI_RATE_LIMIT_PER_WINDOW`
- **Day total**: `ai:day:{user_id}:{day_index}` over 86400 s, capped by
  `AI_DAILY_LIMIT`

Enforced **before any 9Router spend** so a user cannot dodge the cap by
rotating between AI modules. Counting is shared across all AI modules.

On Redis failure → `503 "AI rate limiter unavailable"` (fail-closed: AI spend
must not proceed when the limiter is down).

On budget exceeded → `429 "AI request limit reached. Try again later."` with
`Retry-After: <AI_RATE_WINDOW_SECONDS>`.

### Best-effort AI rate limit — `require_ai_rate_limit_best_effort`

Same counters, but fail-**open**: on Redis failure the request proceeds (only
the 9Router enrichment is AI spend, and `enhance()` already falls back to the
deterministic baseline). Used by endpoints whose core operation is deterministic
(receipt upload, local OCR). Still returns `429` when the user is genuinely
over budget and Redis is up.

### Rego rate limit — `require_rego_rate_limit` (fail-open)

Single per-(user, UTC-hour) counter keyed
`rego:hour:{user_id}:{window_index}` over `REGO_RATE_WINDOW_SECONDS`, capped by
`REGO_RATE_LIMIT_PER_HOUR`.

On Redis failure → proceed with a warning (rego lookup is not cost-critical
enough to block users). On budget exceeded → `429` with
`Retry-After` computed from the hour boundary.

---

## 3. Auth endpoint limits — Security (AUT-1606 / Security hardening)

Login and auth endpoints are rate-limited per IP:

| Setting | Default | Meaning |
|---------|---------|---------|
| `LOGIN_MAX_ATTEMPTS` | 5 | max failed attempts |
| `LOGIN_WINDOW_SECONDS` | 10800 (3 h) | window for attempts |

Hosted instance enforces MFA, rate-limits auth endpoints, and runs behind a
Cloudflare-reverse-proxied domain. See `docs/Security/security.md`.

---

## Configuration (environment variables)

| Variable | Default | Layer |
|----------|---------|-------|
| `AI_RATE_WINDOW_SECONDS` | — | AI burst window (s) |
| `AI_RATE_LIMIT_PER_WINDOW` | — | AI burst cap per window |
| `AI_DAILY_LIMIT` | — | AI day-total cap |
| `REGO_RATE_WINDOW_SECONDS` | — | rego window (s) |
| `REGO_RATE_LIMIT_PER_HOUR` | — | rego hourly cap |
| `LOGIN_MAX_ATTEMPTS` | 5 | auth attempts |
| `LOGIN_WINDOW_SECONDS` | 10800 | auth window (s) |
| `REDIS_URL` | — | shared counter store |

---

## Summary table

| Layer | Scope | Key | Backing | Fail behaviour | Over limit |
|-------|-------|-----|---------|----------------|------------|
| Global middleware | Per IP + route | `ratelimit:{ip}:{method}:{path}:{window}` | Redis | open | `429` |
| AI limiter | Per user | `ai:burst:*` / `ai:day:*` | Redis | closed → `503` | `429` |
| AI best-effort | Per user | `ai:burst:*` / `ai:day:*` | Redis | open | `429` (Redis up) |
| Rego limiter | Per user + hour | `rego:hour:*` | Redis | open | `429` |
| Auth | Per IP | login attempts | app | — | `403`/`429` |
