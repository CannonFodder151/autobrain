# Monitoring & Logging

## Current monitoring setup

All tiers are managed through **Portainer** (managed access point — see the ops
docs for the URL and endpoints). Portainer shows container state + healthcheck
badges per service, per environment:

- **Demo / Default** (dev box).
- **Hosted** (Oracle Cloud VM).
- Rego Lookup, backup service and the 9Router instance also run as Portainer
  stacks and appear in the same view.

## Logging

- Backend + AI use **structlog** → JSON lines on stdout, captured by Docker.
- Celery worker + beat log via Python logging to stdout.
- All containers have Docker healthchecks (see Dockerfiles / compose):
  - backend → `/health`
  - ai → `/health`
  - postgres → `pg_isready`
  - redis → `redis-cli ping`
  - minio → `mc ready local`

## Metrics / dashboards

Prometheus + Grafana are configured in the hosted stack (AUT-1854). The
`monitoring/` directory holds all config; it is bind-mounted from
`/data/autobrain/monitoring` on the Oracle VM host and must be seeded before
the stack comes up (same pattern as secrets via `scripts/seed-secrets.sh`).
Ports are bound to `127.0.0.1` only — external access goes through
nginx-proxy-manager + Cloudflare.

| Signal | Source |
|--------|--------|
| Uptime / restarts | `docker ps`, Portainer container list, Prometheus `up` |
| Health | Portainer healthcheck badges; `curl /health` per tier; blackbox probe |
| API errors | backend JSON logs (grep `"level":"error"`) |
| CPU / memory / disk | node_exporter (host) + Grafana dashboard |
| Service health | blackbox_exporter probes (backend HTTP /health, postgres/redis/minio TCP) |
| Router status | `GET http://ai:8001/health` → `router_enabled` |
| OCR failures | `ocr_status=failed` in receipts |
| Queue depth | Celery `inspect active`, Redis `llen` on broker queues |
| AI fallback rate | Log grep for `router_unreachable_using_fallback` (indicates router down; system works via fallbacks) |
| Backup health | `backup` web GUI (port 8080) health/stats; email alerts on failure/corruption |

### Alert rules (AUT-1854)

In `monitoring/prometheus/alert_rules.yml`:

- **Host**: `HighCPUUsage` (>80% 5m), `HighMemoryUsage` (>85% 5m),
  `HighDiskUsage` (<10% on `/` 5m), `NodeDown` (node_exporter unreachable).
- **Service health**: `BackendDown` (probe failed 2m), `PostgresDown`,
  `RedisDown`, `MinioDown` (TCP probes failed 2m).
- **HTTP error rate** (AUT-2152): `BackendHTTPErrorRate` (>5% probes
  failed 5m, warning), `BackendHTTPErrorRateCritical` (>25%, critical).

### Alerting routing (AUT-2152)

Prometheus alerts are routed through Alertmanager to the Discord `#ops`
channel. Alertmanager runs in the hosted compose stack (port 9093, bound to
127.0.0.1). Seed `monitoring/alertmanager/alertmanager.yml` on the host and
store the Discord webhook as `/data/autobrain/secrets/discord_ops_webhook`
(Alertmanager config references it via `__DISCORD_OPS_WEBHOOK__`).

### Host seeding

Before the first deploy with monitoring enabled, seed the config + secrets on
the Oracle VM host:

```bash
# Copy monitoring configs from the repo to the host
scp -r monitoring/* administrator@10.0.3.39:/data/autobrain/monitoring/

# Generate the Grafana admin password and store as a Paperclip secret
# (file: /data/autobrain/secrets/grafana_admin_password)
```

Then sync the updated compose into the Portainer stack (see
`scripts/sync-compose-to-portainer.py`).

## Alerting

- Healthcheck failures → restart (`restart: unless-stopped`) + investigate.
- Watch `processor` for AI fallback usage: `router_unreachable_using_fallback`
  indicates the 9Router is down (system still works via fallbacks).
- Service status → `#status` channel; incidents → `#incidents` channel
  (Deployment team owns triage).
- The `backup` service sends email alerts on backup failure/corruption.

## Tracing (future)

When needed, add OpenTelemetry to the FastAPI apps and export to
OTLP/collector. A Grafana instance exists on Portainer-Host; wire dashboards
when metrics exporters are deployed.
