# Explainable service-plan API (AUT-400 Phase 0)

## Endpoint

`GET /api/v1/vehicles/{vehicle_id}/service-plan`

- OAuth-protected; same vehicle ownership/share check as other vehicle routes.
- Gated by `SERVICE_PLAN_ENABLED` (default `false`). When disabled the route
  returns `404`, while existing service predict/CRUD routes are unaffected.
- Response (`plan_version: 1`): metadata (`vehicle_id`, `generated_at` UTC ISO,
  `odometer_km`, `plan_version`) plus `suggestions[]`. Every suggestion has
  `service_type`, `priority` (`normal`|`safety`), `next_due_km`,
  `next_due_date`, `due_in_km`, `due_in_days`, `confidence`,
  `confidence_basis: "heuristic"`, `source` (`ai`|`rule_fallback`), `rationale`,
  `basis[]` (`signal`: `mileage`|`time`|`service_history`|`make_interval`|
  `diagnostic`, `explanation`, `value`) and optional `diagnostic_refs[]`
  (`id`, `severity`).
- Suggestion numbers reuse `predict_service` with deterministic fallback
  (`backend/app/services/ai_fallbacks.py`). Structured `basis[]` is built
  server-side; no new AI provider or prompt dependency.
- Open diagnostics with `severity` `high`/`critical` produce a
  `diagnostic_inspection` suggestion with `priority: "safety"` and explicit
  inspection/repair rationale. Low/medium diagnostics never suppress due items.
  Diagnostic-driven output is informational and does not replace professional
  inspection.

## Rollout and rollback

Set `SERVICE_PLAN_ENABLED=true` to enable; leave unset/`false` to disable.
Rollback: set `SERVICE_PLAN_ENABLED=false` (endpoint returns 404; existing
predict/CRUD routes and data are unchanged). Compose files pass
`SERVICE_PLAN_ENABLED: ${SERVICE_PLAN_ENABLED:-false}`; `.env.example` defaults
to `false`.

## Telemetry

Server-side recorder: `product_events` table (`ProductEvent` model,
`backend/app/services/product_events.py`, migration
`aut1654_product_events`). No external analytics dependency.

| Event | Emitted when | Fields |
|---|---|---|
| `service_plan_viewed` | Plan endpoint returns successfully | `event_name`, `vehicle_id` (internal), `created_at` |
| `service_suggestion_scheduled` | A service record is created with `status="scheduled"` | `event_name`, `vehicle_id`, `service_type`, `source`, `priority`, `created_at` |
| `service_suggestion_unscheduled` | A `scheduled` service record is deleted | `event_name`, `vehicle_id`, `service_type`, `source`, `priority`, `created_at` |

Privacy: internal vehicle id + service metadata only. No VIN, email, tokens,
registration, or other PII; no request bodies or free-text descriptions.

Baseline query (last 30 days):

```sql
SELECT event_name, source, priority, COUNT(*) AS events
FROM product_events
WHERE created_at >= now() - interval '30 days'
GROUP BY event_name, source, priority
ORDER BY event_name, source NULLS FIRST, priority NULLS FIRST;
```

Scheduled-vs-completed baseline (plan-origin suggestion schedules):

```sql
SELECT COUNT(*) FILTER (WHERE event_name = 'service_suggestion_scheduled') AS scheduled,
       COUNT(*) FILTER (WHERE event_name = 'service_suggestion_unscheduled') AS unscheduled
FROM product_events
WHERE created_at >= now() - interval '30 days';
```
