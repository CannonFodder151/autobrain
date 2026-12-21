# Security Policy

## Reporting a vulnerability

Do **not** open a public issue. Email `security@nathanmartina.com` with details. You will receive a response within 48 hours and a timeline for resolution.

## Supported versions

Only the latest release (`main` branch) receives security patches. The hosted instance is kept current by the Deployment team.

## Security scanning (CI)

The following scans run automatically in GitHub Actions:

| Scan | Workflow | Trigger | Scope |
|------|----------|---------|-------|
| Dependency (pip-audit direct) | `.github/workflows/security-pr-gate.yml` | PR / push to main | backend, ai, market-data direct deps |
| Dependency (pip-audit resolved tree) | `.github/workflows/security-pr-gate.yml` | PR / push to main | backend, ai, market-data transitive deps |
| Base image (trivy) | `.github/workflows/trivy-image-scan.yml` | PR / push / weekly | postgres, nginx frontend, python base |
| Image CVE (trivy) | `.github/workflows/security-scan.yml` | Weekly | 9Router AI gateway, MinIO |
| Secret detection (gitleaks) | `.github/workflows/security-pr-gate.yml` | PR / push to main | all committed files |
| Dockerfile misconfig (trivy config) | `.github/workflows/security-pr-gate.yml` | PR / push to main | all Dockerfiles |
| Compose pin guard | `.github/workflows/security-pr-gate.yml` | PR / push to main | all compose image: refs |
| Env-var check | `.github/workflows/security-pr-gate.yml` | PR | every compose ${VAR} in .env.example |
| Flutter (osv-scanner) | `.github/workflows/security-pr-gate.yml` | PR / push to main | frontend/pubspec.lock |
| libexpat fix-detect | `.github/workflows/libexpat-version-check.yml` | Daily | nginx frontend image |

All scans fail the build on HIGH/CRITICAL findings. Known-unreachable CVEs are listed in `.trivyignore` with justifications and time-boxed review dates.

## Container hardening

### Production (`docker-compose.prod.yml`)

All services run with:
- `read_only: true` root filesystem
- `cap_drop: [ALL]`
- `tmpfs` for `/tmp` and service-specific writable paths
- Non-root users (postgres: 999, redis: 999, minio: 1000, backend: 1000, frontend: 101)
- Digest-pinned base images (no floating tags)

### Development (`docker-compose.yml`)

Mirror of production hardening where feasible:
- `read_only: true` + `tmpfs` for datastores and frontend
- `cap_drop: [ALL]` + `security_opt: [no-new-privileges:true]` on all services
- Non-root users on all services
- Backend uses a bind mount (`./backend:/app`) so `read_only` is not applied there

All Dockerfiles pin base images by `@sha256` digest (AUT-1735, AUT-2656) and run as non-root users.

## Security headers and CSP (frontend)

Served by nginx (`docker/frontend/security-headers.inc`, included from `docker/frontend/nginx.conf`):

- **Content-Security-Policy**: `default-src 'self'` with allowlisted script-src (`'self'`, `'wasm-unsafe-eval'` for CanvasKit, `https://www.gstatic.com`), style-src (`'self'`, `'unsafe-inline'`), img-src (`'self'`, `data:`, `blob:`, `https://www.gstatic.com`), font-src (`'self'`, `data:`, `https://fonts.gstatic.com`), connect-src (`'self'`, `blob:`, `https://www.gstatic.com`, `https://fonts.gstatic.com`), `frame-ancestors 'none'`, `base-uri 'self'`, `form-action 'self'`
- **X-Frame-Options**: `DENY`
- **Referrer-Policy**: `no-referrer`
- **Strict-Transport-Security**: `max-age=31536000; includeSubDomains`

## Secrets management

- `.env` is never committed (`.gitignore` excludes `.env`, `.env.*`, `*.pem`, `*.key`, `secrets/`)
- `.env.example` contains placeholder values only; deployers must replace with real values
- `SECRET_KEY` is required; insecure placeholder values are refused outside `development` (AUT-1181)
- `SECRET_KEY` must be >= 32 characters in non-development environments
- `ADMIN_API_KEY` must be >= 32 characters when enabled
- `STRIPE_WEBHOOK_SECRET` is required when `STRIPE_SECRET_KEY` is set
- Secret-file pattern (`*_FILE`) supported for `AI_ROUTER_API_KEY`, `ADMIN_INITIAL_PASSWORD`, `BACKUP_OFFSITE_*_KEY`, `IAP_*` credentials (AUT-1533)
- Gitleaks scans all committed files on every PR/push (`.gitleaks.toml` allowlists known non-secret fixtures)
- `BACKUP_OFFSITE_URL` has an SSRF allowlist (`BACKUP_OFFSITE_HOST_ALLOWLIST`) (AUT-3977)

## Hardening checklist (deployers)

- [ ] Rotate all default credentials (postgres, minio, `SECRET_KEY`, `ADMIN_INITIAL_PASSWORD`)
- [ ] Set a real `AI_ROUTER_URL` and `AI_ROUTER_API_KEY`
- [ ] Restrict CORS origins (`CORS_ORIGINS` in production)
- [ ] Enable HTTPS (TLS termination on nginx or load balancer)
- [ ] Restrict SSH to key-only authentication
- [ ] Encrypt backup artifacts at rest and store off-site
- [ ] Set `MFA_ENFORCED=true` on hosted/production instances
- [ ] Rotate `ADMIN_API_KEY` regularly if enabled
- [ ] Run `docker compose` as non-root user
- [ ] Pin Docker base image digests in CI/production
- [ ] Review `.trivyignore` entries at each time-boxed review date

## Architecture security notes

- Passwords: bcrypt (`passlib`, `bcrypt==4.0.1`)
- Sessions: JWT access (30min) + refresh (30d); refresh tokens rotate on use (denylisted `jti`) and are revoked by logout/password change via `token_version`
- MFA: TOTP (RFC 6238); MFA tokens are short-lived (5min) and scoped
- No self-signup by default — admin-provisioned accounts only
- `.env` never committed; secrets injected via env vars at runtime
- AI router payloads exclude credentials and raw receipt images
- MinIO object keys are random per upload; bucket is private by default
- Rate limiting on auth endpoints (`LOGIN_MAX_ATTEMPTS`, `LOGIN_WINDOW_SECONDS`)
- Admin backup/restore is admin-authenticated; restore wipes the database
- CORS allow-list only (no wildcard with credentials)
- Redis requires auth even in dev (AB-INFRA-004)

## Dependency policy

- Python dependencies pinned with exact `==` versions in `requirements.txt`
- Transitive pins for known-CVE packages (idna, pycryptodome, pygments) per AUT-1189
- Base images updated on each release build; digest-pinned for reproducibility
- orjson CVEs (PYSEC-2026-4403/4405/4406) temporarily ignored in pip-audit until upstream fixes ship

## Cross-repo security audit — AUT-1111 (2026-12-21)

Scope: autobrain, autobrain-shop, autobrain-mobile, autobrain-shop-mobile, autobrainservice-website, autobrain-dongle-server, autobrain-market-data-api.

### Scans run
- SAST: bandit over backend (2597 findings, overwhelmingly low-severity).
- Dependency: npm audit (autobrain-shop: 0 vulns); pip-audit/gitleaks run via CI gates on PRs/push.
- Secret scan: gitleaks via CI on all committed files.
- Config review: CSP/HSTS/X-Frame-Options/Referrer-Policy on frontend nginx (verified strong); CORS allow-list only, no wildcard+credentials; rate limiting on auth endpoints and AI gateway.

### Findings and remediation

| Repo | Finding | Severity | Remediation |
|------|---------|----------|-------------|
| autobrain-shop | `app/config.py` hardcoded `SECRET_KEY` fallback `"secret"` | Medium | Fail-closed: `SECRET_KEY` now read via `os.environ["SECRET_KEY"]`; running app uses `backend/app/core/config.py` which refuses insecure defaults and refuses to start with placeholder values outside `development`. |
| autobrain-dongle-server | `Dockerfile` used floating tag `python:3.12-slim` | Low | Base image digest-pinned: `python:3.12-slim@sha256:d348349087e79cfc52b4a3eda389c62ff9cee8f71f01cafb9e0f4e3e7eb70c14` (multi-arch index, verified via registry API). |
| autobrain-market-data-api | `Dockerfile` used floating tag `python:3.12-slim` | Low | Base image digest-pinned (same digest as above). |
| autobrain | bandit hardcoded password in `config.py` | Low | Refused in prod via validator (AUT-1181). |
| autobrain | bandit XML vulnerability in `obd.py` | Low | Numeric `strftime` format string; low risk, accepted. |
| autobrain | bandit SQL injection in `engineer.py` | Low | `strftime` with numeric format; low risk, accepted. |
| autobrain | orjson CVEs PYSEC-2026-4403/4405/4406 | High | Replaced with meteorjson in ai + market-data requirements (AUT-1705, commit 29bc178e); pip-audit ignores time-boxed until upstream fixes ship. |
| autobrain-shop | Express `helmet` never imported | Low | Confirmed vestigial: shop runs Python FastAPI; no Node server entry point, no helm usage. No change. |
| autobrainservice-website | CSP/HSTS/XFO/Referrer-Policy | — | Verified strong; no change. |

### Open items (require deployment/approval, not code changes)
- Rotate all default credentials (postgres, minio, SECRET_KEY, ADMIN_INITIAL_PASSWORD) on hosted/demo instances (hardening checklist).
- Enable `MFA_ENFORCED=true` on hosted/production.
- Review `.trivyignore` entries at each time-boxed review date.

All remediated findings are committed on per-repo `security/AUT-1111-*` branches with PRs opened against `main`.

