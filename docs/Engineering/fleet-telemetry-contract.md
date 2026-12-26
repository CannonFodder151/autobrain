# Fleet Telemetry Contract with Provider (AUT-2433, parent AUT-2418)

Status: **Accepted draft** — Platform Engineer, 2026-12-26. Unblocks backend (AUT-2433 → Backend Engineer).

## Scope

Contract between AutoBrain platform and the telemetry provider (GPS device gateway).
Defines push transport, auth, payload schema, retention, and latency measurement.
Source of truth for backend ingest + WS fan-out and dashboard (PRD rev2, AUT-SD-002).

## Transport

- Device gateway → AutoBrain ingest over **HTTPS POST** (primary) and **WSS** (optional bi-directional control channel).
- Device pushes at 1–5 s intervals (OBD-II/ELD-style GPS feed). Server acks 204.
- TLS 1.2+ only. No HTTP fallback.
- Content-Type: `application/json`.

## Auth model

- **Per-fleet API key**, issued per company/fleet. Reuses existing `device_keys` pattern (`backend/app/services/device_keys.py`): opaque 256-bit random, prefix `abfleet_`, stored as sha256 digest only, prefix-index lookup, constant-time compare.
- Header: `X-Fleet-API-Key` (no Bearer), matching `X-Device-API-Key` / `X-HA-API-Key` convention.
- Key scoped to a single fleet (company). A key cannot read another fleet's vehicles.
- Rotation: revoke + reissue; `last_used_at` tracked per key for auditing.
- Platform auth (company-scoped RBAC) reused for dashboard users; no new identity system.

## Ingest endpoint

`POST /api/v1/fleet/telemetry` (X-Fleet-API-Key)

Payload (per vehicle, batched up to 100 samples):

```json
{
  "fleet_id": "uuid",
  "samples": [
    {
      "vehicle_id": "uuid",
      "t0": "2026-12-26T00:00:00.000Z",
      "lat": 0.0,
      "lon": 0.0,
      "speed_kph": 0.0,
      "heading_deg": 0.0,
      "status": "moving|idle|offline|alert",
      "odometer_km": 0.0
    }
  ]
}
```

- `t0` = device emit timestamp (ISO-8601 UTC, ms precision). Server records `t1` on ingest.
- `vehicle_id` must belong to the fleet; otherwise 403.
- Idempotent on (vehicle_id, t0); duplicate samples deduped.

## Fan-out

Server publishes validated samples to `WS /ws/fleet/telemetry` (company-scoped) for dashboard clients. Client records `t2` on render. p95(t2−t0) ≤ 5 s over 1k samples.

## Retention

- Telemetry: **30 days hot** (primary DB, indexed by vehicle_id + t0), **90 days cold** (archived partition / object store), then purged.
- Alerts: **1 year** (hot, indexed).
- Keys, audit logs: retained per platform default.

## Alerts

Alert events (geofence/speed/maintenance) emitted by provider or derived server-side; schema `{id, vehicle_id, type, severity, ts, acked_at, acked_by}`. Endpoints per PRD: `GET /api/fleet/alerts`, `POST /api/fleet/alerts/:id/ack`.

## Errors

- 401: missing/invalid `X-Fleet-API-Key` (never 404).
- 403: vehicle not in fleet.
- 413: batch > 100 samples.
- 429: rate limit (per fleet, 1000 req/min).
- 5xx: provider retries with exponential backoff, max 5 attempts.

## Open items (verify with provider)

- Exact provider field names / units (confirm before impl).
- Whether WSS control channel is needed in MVP (HTTPS push may suffice).
- Offline buffering on device side.