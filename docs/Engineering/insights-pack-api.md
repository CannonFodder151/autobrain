# Ownership Insights Pack API (AUT-405 Phase 0)

Authenticated, ownership-checked (`get_accessible_vehicle`) per-vehicle report
built deterministically from existing records. No AI calls, no new tables, no
market scraping in the request path.

## Feature flag

`INSIGHTS_PACK_ENABLED` (default `false`). When off, both routes return `404`
so clients hide the entry. Rollback = unset/set `false` and restart; existing
valuation, analytics and export routes are unchanged.

## Routes

### `GET /api/v1/vehicles/{vehicle_id}/insights-pack`

Returns a versioned pack:

- `schema_version` (`"1.0"`), `generated_at` (UTC ISO-8601)
- `vehicle` — `id`, safe `label`, `nickname`, `make`, `model`, `year` (no VIN,
  rego or owner PII)
- `readiness` — deterministic heuristic 0-100: `score`, `band`,
  `score_label: "heuristic"`, `confidence` (`high|medium|low`),
  `confidence_basis`, and `factors[]` (`id`, `label`, `points`, `max_points`,
  `impact`, `explanation`, `source`)
- `valuation` — latest stored `ValuationSnapshot` (`source: "valuation_snapshot"`)
  or deterministic fallback (`source: "rule_fallback"`), `drivers[]` with known
  human labels + unknown keys preserved, `recommendations`, `estimate_label`,
  `confidence`, `confidence_basis`, `trend[]` (real snapshots, ascending),
  `trend_status` (`available|insufficient_history|sample`), `trend_note`,
  `market` freshness (`source`, `as_of`, `sample_size`, `stale`, `note`)
- `tco` — exact `/analytics` response plus `forecast.confidence_basis:
  "heuristic"` and `forecast_label: "estimate"`
- `disclaimer` — canonical estimate/heuristic/market/forecast disclaimer
- `sample` — `true` for demo accounts (with `sample_marker`), excluded from
  telemetry baseline

Readiness rules: `service_history` max 40, `open_diagnostics` max 25,
`fuel_efficiency_trend` max 15, `documentation_completeness` max 20.
Confidence: high = 2+ completed services AND 4+ fuel logs AND 1+ diagnostics;
medium = 1+ completed service OR 2+ fuel logs; else low.

### `GET /api/v1/vehicles/{vehicle_id}/insights-pack/export?format=pdf`

Returns `application/pdf` with `Content-Disposition: attachment;
filename="ownership-report-{vehicle_id}-{YYYY-MM-DD}.pdf"` using existing
ReportLab helpers. Includes generated_at, vehicle safe label, readiness factors,
drivers, market freshness, trend table, TCO/forecast + basis, disclaimer and
schema_version. Sample PDFs carry a `SAMPLE DATA - NOT REAL RECORDS` watermark.

## Telemetry (v1 structured logs)

- View: `insights_pack_viewed` (`vehicle_id`)
- Export: `insights_pack_exported` (`vehicle_id`, `format`)
- Demo accounts are not logged.

Baseline query (backend container stdout, JSON structured logs):

```bash
docker logs paperclip2-paperclip-1 2>&1 \
  | grep -E '"event":"insights_pack_(viewed|exported)"' \
  | jq -r '.event' | sort | uniq -c
```

Rolling 24h baseline:

```bash
docker logs --since 24h paperclip2-paperclip-1 2>&1 \
  | grep -E '"event":"insights_pack_(viewed|exported)"' \
  | jq -r '.event' | sort | uniq -c
```
