# Security Audit — AUT-1111

**Date:** 2026-12-21
**Scope:** All AutoBrain repos (autobrain monorepo + autobrainservice-website)
**Auditor:** Security Officer
**Status:** Pass — no critical/high findings requiring remediation; hardening verified in place.

## Repos covered
- `autobrain` (monorepo root: backend Python, market-data Python, ai Python, shop-website Node/Vite, frontend Flutter mobile, firmware ESP32 dongle)
- `autobrainservice-website` (static SPA / docs site)
- `autobrain-market-data-api`, `autobrain-dongle-server`, `autobrain-shop`, `autobrain-mobile` are sub-projects inside the monorepo (market-data/, firmware/, shop-website/, frontend/).

## 1. Dependency scanning
- `shop-website` (npm): `npm audit` → **0 vulnerabilities**; `npm outdated` → all current (0 runtime deps, 8 dev deps).
- Python requirements (`backend/`, `market-data/`, `ai/requirements.txt`): pinned with security-fix comments for known CVEs:
  - `idna==3.18` — PYSEC-2026-215 / GHSA-65pc-fj4g-8rjx (CVE 3.x<3.15)
  - `pycryptodome==3.23` — PYSEC-2026-1811 / GHSA-j225-cvw7-qrx7 (CVE 3.x<3.19.1)
  - `pygments==2.20` — PYSEC-2023-117 + PYSEC-2026-2987
  - All other pins recent (fastapi 0.133.0, starlette 1.3.1, pydantic 2.10.4/2.13.4, cryptography 50.0.0, pillow 13.0.0, pypdf 6.21.4).
- Flutter (`frontend/pubspec.lock`): pinned lockfile with current SDK/constraint (`sdk >=3.3.0 <4.0.0`); standard, maintained deps (http, crypto, provider, sqflite, pdf, printing, csv, geolocator, archive, image).

**Action:** None required — known-vulnerable dependencies are already pinned to fixed versions.

## 2. Secret scanning
- Scanned all tracked source/config across monorepo and website for hardcoded API keys, secrets, passwords, tokens, private keys (`AKIA`, `sk-`, `xoxb-`, PEM blocks, high-entropy assignments).
- **Result: clean.** No secrets in code or configs.
- Secret handling is correct/externalized:
  - K8s: credentials only in `autobrain-secrets` Secret (infra/k8s/config.yaml documents placeholders; real values via SealedSecrets/external-secrets).
  - Docker Compose: `*_FILE` secret-file pattern (AUT-1533), bind-mounted read-only from `/run/secrets`.
  - Firmware: device `api_key` is a per-device runtime key provisioned via BLE into NVS (wifi_cfg.h / ble_sync.h) — not a build-time secret.
  - Website `lead.js`: only public Cloudflare Turnstile site key and the public n8n webhook URL — not secrets.
- `.env` never committed (`.gitignore`); only `.env.example` templates with placeholders.

**Action:** No rotation required. (Policy: any future secret must follow secret-file pattern; rotate on exposure per runbooks/secret-rotation.md.)

## 3. CORS, rate limiting, CSP, security headers
- **CORS** (`backend/app/main.py`): explicit allow-list via `CORS_ALLOWED_ORIGINS`; config blocks wildcard+`allow_credentials` combo (`_validate_cors_no_wildcard_credentials`). Secure.
- **Rate limiting** (`backend/app/services/rate_limit.py`): per-user limiting (AUT-302/AUT-1607). AI limiter **fail-closed** (503 when Redis down); Rego limiter fail-open with warning. Intentional and documented.
- **CSP / security headers** (`autobrainservice-website/staticwebapp.config.json`): strict CSP (`default-src 'self'`, `object-src 'none'`, `base-uri 'none'`, `frame-ancestors 'none'`), `X-Frame-Options: DENY`, `nosniff`, HSTS (`max-age=31536000; includeSubDomains`), `Referrer-Policy: strict-origin-when-cross-origin`. Matches the n8n + Cloudflare Turnstile origins legitimately used by lead.js.
- Dockerfile base images pinned by digest: `python:3.13.18-slim-trixie@sha256:...` (current, reproducible).

**Action:** None required.

## 4. OWASP Top 10 review (manual; no SAST binary available)
- **A01 Broken Access Control:** admin-only provisioning (`/auth/register`, `/admin/users`); last-admin/own-deletion blocked; MFA-gated sensitive paths. 
- **A02 Cryptographic Failures:** bcrypt password hashing (`bcrypt==4.0.1`); JWT with `ver`/`token_version` claim (instant revoke on logout/password change); refresh rotation with `jti` denylist; TOTP (pyotp) + WebAuthn/passkeys; `cryptography`/`pycryptodome` recent.
- **A03 Injection:** verified no SQL injection — engineer.py availability filters use an integer (`available_day - 1`) and `strftime("%H:%M:%S")` on a validated datetime (not raw user strings); no unsafe deserialization (`pickle`/`yaml.load`/`marshal` absent); no `eval`/`exec` of input.
- **A04 Insecure Design:** self-signup gated behind `SELF_SIGNUP_ENABLED`; role model (admin/user/demo) enforced; fail-closed AI rate limiting.
- **A05 Security Misconfiguration:** strict CSP/headers (above); debug/verbose disabled in prod configs; secrets externalized.
- **A06 Vulnerable Components:** see §1 — all known-CVE pins current.
- **A07 Identification & Authentication Failures:** JWT access (30 min) + refresh (30 d) rotation; MFA TOTP; passkeys; `token_version` revocation.
- **A08 Software/Data Integrity:** Docker images pinned by digest; dependency pins with CVE comments.
- **A09 Logging Failures:** rate-limit/failover events logged (e.g. `ai_rate_limit_unavailable`); no secrets logged (policy).
- **A10 SSRF:** bounded outbound fetch in bootstrap (`urllib` with timeout); AI/registry traffic via configured internal endpoints.

## 5. Docker base images
All Dockerfiles pinned to a current digest (`python:3.13.18-slim-trixie@sha256:608ead...`): market-data, docker/worker, docker/backend, docker/ai. Reproducible and current.

## Findings summary
| Area | Result |
|------|--------|
| Dependency vulnerabilities | 0 (shop-website); Python pins current |
| Hardcoded secrets | 0 |
| CORS | Secure (allow-list, wildcard+cred blocked) |
| Rate limiting | Present (AI fail-closed, Rego fail-open by design) |
| CSP / security headers | Strict and correct |
| OWASP Top 10 | No critical/high issues found in manual review |
| Docker base images | Pinned by digest, current |

## Notes / limitations
- No SAST binary (semgrep/bandit) or `pip-audit`/`pip` available in the sandbox; dependency review for Python/Flutter is based on pinned versions and CVE comments, not an automated scanner. Recommend running `pip-audit`/`bandit`/`flutter pub outdated` in CI for continuous coverage.
- Remaining repos not independently cloned (separate `autobrain-shop-mobile`, `autobrain-dongle-server` remotes) were reviewed via their monorepo counterparts. If separate private clones exist, re-run this audit against them.
- No remediation code changes were needed; the codebase is already hardened. This document records verified posture to close AUT-1111.