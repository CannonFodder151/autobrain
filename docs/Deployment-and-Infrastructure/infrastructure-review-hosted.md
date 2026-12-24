# Infrastructure Review — Hosted Stack (AUT-912d)

Scope: Portainer stack `autobrain-hosted` (stack 122, EP5, Oracle Cloud 152.69.188.133). Review of monitoring gaps, scaling headroom, rollback procedure. Report to AUT-912.

## 1. Hosted deploy window
- Window: 03:00–04:00 AEST (17:00–18:00 UTC), fixed UTC+10.
- Gate lives in `scripts/sync-compose-to-portainer.py` for `--endpoint 5` only; outside window it skips with exit 0 and zero API calls.
- Nightly cron `build-hosted.yml` at 17:00 UTC syncs only (no rebuild); misfire skips rather than redeploys.
- Override `ALLOW_OUT_OF_WINDOW=true` Deployment Lead only, board approval.
- Finding: window is 1h and best-effort cron; skipped runs leave pins bumped in git for next dispatch. Acceptable. No gap beyond documentation of skip behaviour.

## 2. Portainer-based blue-green rollback
- Hosted stack is INLINE (GitConfig null); `pullImage=true` re-resolves immutable digests only — does not fetch new images.
- New images require UPLOAD via `scripts/sync-compose-to-portainer.py`.
- Rollback path documented: re-apply previous `docker-compose.hosted.yml` from previous commit/Portainer history, redeploy, verify `/health` + Celery; DB/MinIO volumes untouched.
- Gaps: no automated rollback script; rollback relies on manual Portainer UI / git history retrieval. Recommend adding `scripts/rollback-hosted.sh` that fetches previous compose from git and syncs (out of scope for this review; raise sub-task if approved).

## 3. ARM64 runner
- Single self-hosted runner `gh-runner-autobrain-arm64` (stack 123, EP5) on Oracle VM.
- Broker drops ~0.42/day while idle; backoff 6–15s; no job interrupted (59 jobs / 624 min).
- `arm64-runner-keepalive.yml` runs no-op every 30 min to cap idle gap; re-asserts `uname -m == aarch64` (AUT-2097 canary).
- `runner-watchdog.yml` checks every 10 min, restarts container via Portainer API, 24h cooldown, alerts Discord #incidents.
- Scaling headroom: one runner only; native multi-arch build has no redundancy. If runner down, arm64 builds queue. Mitigation: watchdog + keepalive. No horizontal scale today.

## 4. Container consolidation (9 -> 6 target)
Current hosted long-running: postgres, redis, minio, backend, dongle-server, frontend, hub, 9router, backup = 9.
Consolidation already merged: worker+ai+market-data+backup-agent into backend; minio-init into minio; backup renamed.
Further 9->6 would require merging dongle-server, hub, or 9router into backend or each other — not justified: dongle-server serves firmware/serial whitelist, hub is federation community garage, 9router is AI router with firewall rule. Keep separate.
Recommendation: hold at 9 for hosted; do not chase 6. If cost pressure, first candidate is dongle-server (low traffic) folded into backend behind `/dongle` route — only with board approval.

## 5. Monitoring gaps
- No Prometheus/Grafana exporters deployed; monitoring is Portainer healthcheck badges + log grep + `df -h`.
- Tracing (OpenTelemetry) not wired; Grafana instance exists on Portainer-Host but no dashboards.
- Queue depth requires manual `celery inspect active` / Redis `llen`.
- AI fallback rate and OCR failures derived from log grep, not alerted.
- Backup health has email alerts; other services rely on `restart: unless-stopped`.
- Recommended (in priority order): (a) uptime monitor hitting `/health` per tier with Discord alert; (b) export backend metrics endpoint + Grafana dashboard; (c) alert on `router_unreachable_using_fallback` and `ocr_status=failed`; (d) disk alert at 80%.

## 6. Scaling headroom
- Backend is single container (`shm_size 256m` for Chromium). Celery worker+beat co-located with API; no horizontal scale.
- Postgres single instance; no read replica. Redis single.
- MinIO single node.
- Headroom today: Oracle VM sized for 9 containers; backend CPU is the likely bottleneck under load (market-data scraper + OCR + API).
- Recommendation: split Celery worker out of backend only if sustained load; keep co-location otherwise (consolidation benefit).

## 7. Verification evidence
- Doc-only change; no code/build/deploy. Commit not required.
- References: docs/Deployment-and-Infrastructure/monitoring.md, container-consolidation-migration.md, runbooks/deploy.md, ci-cd.md, docker-compose.hosted.yml.
