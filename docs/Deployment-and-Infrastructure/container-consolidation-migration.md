# Container Consolidation — Migration Checklist (AUT-3153, AUT-3810, AUT-3824, AUT-3827)

Phase 1(a): reduce the number of containers in the AutoBrain stack.

## Exception — EP2 personal/non-AutoBrain containers STAY (AUT-4502, board directive 2026-09-29)

**Do NOT move personal apps off Portainer endpoint 2 (Portainer-Host, 10.0.3.17).**
Nathan denied the AUT-4502 migration plan in writing: *"DO NOT move these. Add an
exception — not to move containers off this host. Default is for my use only."*

EP2 carries both the AutoBrain Demo + Default stacks and Nathan's personal
self-hosted services. The personal set is **in scope for hosting on EP2 and out
of scope for every container-consolidation, migration and image-prune task.**
Container count on EP2 is therefore *not* a consolidation KPI — do not derive
"remove N containers" work from it.

Personal / non-AutoBrain containers on EP2 (as of 2026-09-29; 37 containers total
on the host):

| Group | Containers |
|-------|-----------|
| Photos | `immich_server`, `immich_machine_learning`, `immich_postgres`, `immich_redis` |
| Game hosting | `pterodactyl-panel-panel-1`, `pterodactyl-panel-database-1`, `pterodactyl-panel-cache-1` |
| Media / *arr | `Prowlarr`, `Ombi`, `Huntarr`, `FlareSolverr` |
| Network | `UniFi-OPSAT`, `unifi-fubar`, `unifi-mongo` |
| Apps | `mealie`, `Whoogle-Search`, `cards-against-docker`, `Headroom`, `Stirling-PDF`, `Draw.io` |
| Platform / tooling | `Grafana`, `n8n-n8n-1`, `n8n-traefik-1`, `outline`, `outline-postgres`, `outline-redis`, `portainer`, `portainer-mcp`, `watchtower-noaccess-watchtower-1`, `9Router` |

Rules:

- **No migration.** Do not create a "personal services host" for these. EP2 is
  Nathan's host; its personal services are permanent there.
- **No consolidation.** Do not merge, containerise or refactor personal
  containers as part of AutoBrain work.
- **No pruning.** `scripts/prune-images.sh` and any EP2 image/cleanup pass must
  **exclude images used by the personal containers listed above**. Prune
  AutoBrain images only (`cannonfodder151/autobrain-*`,
  `ghcr.io/cannonfodder151/*`).
- **No redeploys.** Per the AUT-2409 promotion override, EP2 (Demo + Default)
  deploys stay paused; that pause also covers these personal stacks.
- Any future request to "tidy up" EP2 requires a new, explicit board directive
  from Nathan. This exception is only lifted by that directive.

## Current Hosted Stack Architecture (EP5 — Oracle Cloud 152.69.188.133)

**Portainer stack:** `autobrain-hosted` (stack 122, endpoint 5)  
**Compose file:** `docker-compose.hosted.yml` (INLINE stack, GitConfig: null)  
**Network:** `172.18.0.0/16` (static IPs: backend `.15`, frontend `.14`)  
**Secrets:** bind-mounted from `/data/autobrain/secrets` (read-only, root:1000, 0640) via `docker/lib-load-secrets.sh` (AUT-1533)

### Service List (9 long-running containers)

| Service | Image | Ports | Key Details |
|---------|-------|-------|-------------|
| `postgres` | `pgvector/pgvector:pg17@sha256:ac08538c...` | 5432 (internal) | Healthcheck via TCP (`pg_isready -h 127.0.0.1`) |
| `redis` | `redis:7.2.5-alpine@sha256:6aaf3f5e...` | 6379 (internal) | `requirepass` from secret file (AB-INFRA-004) |
| `minio` | `elestio/minio@sha256:25348a25...` | 9000, 9001 (console) | Digest-pinned community mirror of official MinIO (AUT-1087); bucket init in entrypoint (AUT-1242/C2) |
| `backend` | `ghcr.io/cannonfodder151/autobrain-backend:hosted@sha256:0c524c1e...` | 8000 (API), 8001 (AI) | Runs uvicorn (API + AI) + celery worker -B; `shm_size: 256m` for Chromium; static IP `.15` |
| `dongle-server` | `ghcr.io/cannonfodder151/autobrain-dongle-server:hosted@sha256:c5768948...` | 8000 (internal) | Firmware distribution + serial whitelist (AUT-1673) |
| `frontend` | `ghcr.io/cannonfodder151/autobrain-frontend:hosted@sha256:74691fe7...` | `127.0.0.1:8086:8080` | nginx-unprivileged; healthcheck probes backend `/health`; static IP `.14` |
| `hub` | `ghcr.io/cannonfodder151/autobrain-federation-hub:hosted@sha256:d1d9bde1...` | 8000 (internal) | Community Garage federation (AUT-333); private repo/image |
| `9router` | `decolua/9router:0.5.55@sha256:f00fe389...` | `0.0.0.0:20128:20128` | AI router; firewall allows internal subnet + dev egress IP only (AUT-1754) |
| `backup` | `ghcr.io/cannonfodder151/autobrain-backup:hosted@sha256:e76fac3c...` | `127.0.0.1:8080:8080` | Backup GUI; renamed from `autobrain-backup` (AUT-3944) |

**Excluded:** `gh-runner` runs as separate Portainer stack `gh-runner-autobrain-arm64` (stack 123) on the external `autobrain-hosted_default` network (AUT-4911).

### Image Pinning & Deployment

- All app images are **digest-pinned** (AUT-5132/AUT-5669). Pins advance when `build-hosted.yml` publishes fresh multi-arch (amd64+arm64) digests and runs `scripts/update-compose-pins.py`.
- Portainer stack 122 is an **INLINE stack** — it stores the compose verbatim. A `pullImage=true` redeploy re-resolves the same immutable digests; it does NOT fetch new images.
- To ship new images you **must UPLOAD** the updated compose via `scripts/sync-compose-to-portainer.py` (the CI gate enforces this).

### Network & Firewall

- Default network subnet pinned to `172.18.0.0/16` (AUT-372) so nginx-proxy-manager (npm) caches a stable frontend IP.
- 9router binds `0.0.0.0:20128` but host firewall (`fw-keeper`) restricts to internal docker subnet (`172.18.0.0/16`) + dev egress IP (`103.232.252.9`). Backend reaches it via docker DNS `http://9router:20128/v1`.

## Scope

- **Target:** `docker-compose.hosted.yml` (Portainer stack `autobrain-hosted`,
  endpoint 5, Oracle Cloud VM 152.69.188.133).
- **Changes:**
  - Merge standalone Celery `worker` service into `backend` (AUT-3153).
  - Merge standalone `ai` gateway service into `backend` (AUT-3824).
  - Merge `market-data` scraper into `backend` Celery tasks (AUT-3810).
  - Remove standalone `backup-agent` service; hourly snapshot push runs as Celery beat task in `backend` (AUT-3827).
  - Rename the `autobrain-backup` GUI service to `backup` so the compose service, docker DNS name and image repo agree (AUT-3944).
  - MinIO bucket init folded into `minio` entrypoint (AUT-1242/C2).
- **Result:** hosted stack reduced from 12 → **9 long-running containers**, which
  is exactly the service list in `docker-compose.hosted.yml`:
  postgres, redis, minio, backend (API:8000 + AI:8001 + Celery), dongle-server,
  frontend, hub, 9router, backup.
  (gh-runner is NOT part of this stack — it runs as a separate Portainer stack
  `gh-runner-autobrain-arm64` on EP5, so it does not count toward the 9.)

## What is consolidated

| Service | Status | Details |
|---------|--------|---------|
| `worker` (Celery) | **Merged** (AUT-3153) | Backend image runs `celery worker -B` alongside API. `docker/worker/Dockerfile` retained as reference only. |
| `ai` (AI gateway) | **Merged** (AUT-3824) | `ai_app.main:app` co-process on :8001 inside `backend`. No separate `ai` service. |
| `market-data` (fuel scraper) | **Merged** (AUT-3810) | Runs as local Celery beat tasks in `backend`. `shm_size: 256m` added for Chromium. |
| `minio-init` | **Merged** (AUT-1242/C2) | Runs inside `minio` entrypoint; no sidecar. |
| `backup-agent` | **Removed** (AUT-3827) | Hourly off-site backup push is a Celery beat task in `backend` (`app.workers.tasks.backup_offsite_hourly`). |
| `autobrain-backup` | **Renamed → `backup`** (AUT-3944) | One backup container serves the GUI; the cron that used to live in the agent sidecar runs in `backend` beat. GUI still on `127.0.0.1:8080`. |

- **Market-data scraper** runs inside the **backend** image (`docker/backend/Dockerfile`,
  no separate service) — AUT-4113 / AUT-3843. Playwright + Chromium installed in
  the backend image; `shm_size: "256m"` declared on the backend service for
  Chromium sandbox shared memory. Scraper source lives in
  `backend/app/services/market_scraper/`.
- MinIO bucket initialization runs inside the `minio` service entrypoint —
  AUT-1242/C2. There is no separate `minio-init` sidecar in the hosted stack.
- Celery beat runs inside the backend (`-B`) — AUT-1242/C1 / AUT-3153.

## Pre-deploy

- [ ] Open a PR with the consolidated `docker-compose.hosted.yml` and this
      checklist. Get QA + Security sign-off; then merge with the AUT-2230 gate
      script (`merge-gated.mjs`, AUT-5561). Do not arm GitHub auto-merge.
- [ ] Confirm the new `backend` image digest (with Celery + AI gateway) is
      published to GHCR and multi-arch (amd64 + arm64). The hosted backend
      image already contains the Celery app, AI gateway, and dependencies.
- [ ] Confirm the hosted Portainer stack env still carries the required
      non-secret vars (`POSTGRES_USER`, `POSTGRES_DB`) and the secret files
      under `/data/autobrain/secrets` (see `scripts/seed-secrets.sh`).
- [ ] Confirm the `FUEL_*` secret files are seeded:
      `fuel_nsw_api_key`, `fuel_nsw_api_secret`, `fuel_vic_api_key`,
      `fuel_vic_api_secret`, `fuel_qld_api_key`, `fuel_sa_api_key`.
      The market-data scraper env moved into the backend service.
- [ ] Confirm the `AI_ROUTER_API_KEY` secret file is seeded and the backend
      command still exports it for `config.py` (which reads the plain var).
- [ ] Confirm backup off-site keys are seeded:
      `backup_offsite_gui_key`, `backup_offsite_ingest_key`.
- [ ] Confirm Store-native IAP (AUT-6078) secret files are seeded:
      `iap_google_service_account_json`, `iap_apple_private_key`.
      Defaults for `IAP_APPLE_ISSUER_ID` and `IAP_APPLE_KEY_ID` are in the compose
      file; override via Portainer stack env if needed.

## Deploy (promotion order — do not skip tiers)

1. **Demo** → verify `/health`, backend logs, Celery worker+beat startup,
   AI gateway on :8001, fuel-poll tasks, backup-offsite task, MinIO bucket private.
2. **Default** → same verification.
3. **Hosted** (Portainer EP5) → upload the updated `docker-compose.hosted.yml`
   to Portainer stack 122 (`autobrain-hosted`) via
   `scripts/sync-compose-to-portainer.py` (or the Portainer UI), then redeploy
   with `pullImage=true` and verify. Stack 122 is INLINE, so `pullImage=true`
   alone reuses the previously uploaded compose and immutable digests.

The compose update removes the standalone `worker`, `ai`, `market-data`, `backup-agent` containers and recreates `backend` with the merged command.

## Verify

- [ ] `backend` is healthy: `curl -fsS http://localhost:8000/health` →
      `{"status":"ok", ...}`.
- [ ] AI gateway is reachable: `curl -fsS http://backend:8001/health` (internal) → `{"status":"ok"}`.
- [ ] Backend logs show `celery` worker started with beat (`-B`) and
      `alembic_migrations_applied` after `python -m app.db.bootstrap`.
- [ ] Celery tasks still run: trigger a fuel-poll task or inspect the beat
      schedule; confirm no duplicate worker processes.
- [ ] Backup off-site hourly task runs: check Celery beat schedule for `offsite-backup-hourly`.
- [ ] MinIO bucket `autobrain-assets` exists and is private (`mc anonymous
      get` → `none`).
- [ ] No `worker`, `ai`, `market-data`, or `backup-agent` containers exist in the hosted stack.
- [ ] `docker-compose.hosted.yml` service list has no `worker`, `ai`, `market-data`, or `backup-agent` service.
- [ ] Container count is 9 (postgres, redis, minio, backend, dongle-server, frontend, hub, 9router, backup) — matches the service list in `docker-compose.hosted.yml`. gh-runner is a separate Portainer stack and is not counted.
- [ ] No container or network alias named `autobrain-backup` remains; the
      GUI resolves at `http://backup:8080` from inside the stack.
- [ ] `BACKUP_OFFSITE_URL` on the EP5 stack env is either unset (compose
      default `http://backup:8080`) or explicitly `http://backup:8080` — a
      stale `http://autobrain-backup:8080` override silently stops hourly
      pushes (AUT-3944).
- [ ] `BACKUP_OFFSITE_HOST_ALLOWLIST` (AUT-3977) includes the backup host
      (`backup` by default). If you override `BACKUP_OFFSITE_URL`, you must
      also add the new hostname to this allowlist or the backend will refuse
      to boot (fail-closed SSRF guard).
- [ ] An hourly snapshot appears in the GUI backup list (task
      `offsite-backup-hourly`, `crontab(minute=0)`).
- [ ] `python3 scripts/check-compose-consolidation.py` passes.

## Rollback

If the merged backend fails health or task execution:

1. Stop the rollout at the failing tier (AUT-107).
2. Re-apply the previous `docker-compose.hosted.yml` (with the standalone
   `worker`, `ai`, `market-data`, `backup-agent` services) from the previous commit / Portainer stack history.
3. Redeploy the tier and verify `/health` + Celery tasks.
4. Keep the DB volume and MinIO volume — they are untouched by this change.

## Follow-ups (child issues)

- **Consolidate MinIO init into the `minio` entrypoint for `docker-compose.prod.yml`
  and `docker-compose.yml`** — was running the one-shot `/init-minio.sh` from
  the backend command. **Done (AUT-3196):** both compose files now fold bucket
  initialization into the minio service entrypoint, matching hosted.
- **Align the dev `ai` service** to run the full `docker/ai/entrypoint.sh`
  (market-data + AI gateway) instead of the gateway-only command override,
  so dev parity matches prod/hosted.
- **CI triage receiver removed (AUT-5718):** the dead `POST /api/v1/ci/webhook`
  receiver and its `CI_TRIAGE_*`/`PAPERCLIP_*` env wiring were dropped from the
  hosted backend config. CI triage is now woken exclusively by the Paperclip
  routine trigger (`.github/workflows/ci-triage-webhook.yml` fires via
  `secrets.CI_TRIAGE_WEBHOOK_URL`). Nothing POSTs to this backend for CI triage.
