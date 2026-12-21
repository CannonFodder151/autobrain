# Electric Spy — EV Charging Station Watchlist (AUT-731)

Electric Spy is AutoBrain's premium EV charging-price feature. It aggregates
public EV charging feeds (ChargeUp WA, QLD Government EV Charging Data),
normalises them into per-station prices, runs source arbitration so each
(station, connector_type, day) has one winning price, and lets users watch
stations for price-drop alerts with push notifications.

Implemented on branch `feature/aut-731-charging-watchlist-alerts` (AUT-412 /
AUT-731). API routes live under `/api/charging`, are **deterministic** (no
9Router/AI), and are **premium-gated**: `require_charging_access` returns
`403 "Charging prices are a premium feature. Upgrade to enable it."` for
`free_account` and demo users.

Every response carries `X-Charging-Data-Attribution` with the open-data
attribution for the aggregated feeds.

## Data sources

| Source | Attribution | Licence |
|--------|-------------|---------|
| ChargeUp WA | Government of Western Australia | CC BY 4.0 |
| QLD Government EV Charging Data | Queensland Government | open data |

Ingestion runs in a Celery beat task (`ingest_charging_prices`) that populates
`charging_stations` / `charging_prices` / `charging_price_arbitrations`.

## Authentication

All routes require a bearer JWT and premium entitlement:

```
Authorization: Bearer <access_token>
```

## Endpoints

### `GET /charging/types` — connector type catalogue

Data-driven dropdown of connector types observed across feeds
(`CCS2`, `CHAdeMO`, `Type2`, plus feed defaults). Falls back to
`DEFAULT_CONNECTOR_TYPES` when no prices exist yet.

### `GET /charging/brands` — brand list + logos

Returns each observed station brand with its logo URL (`BRAND_LOGOS` keyed by
lowercase brand name).

### `GET /charging/stations` — stations near a location

```
GET /charging/stations?lat=&lon=&radius_km=&connector_type=&vehicle_id=&limit=
```

Returns stations within `radius_km` (great-circle distance, no PostGIS), each
with its latest prices. Radius clamped `1..2000`, default `25`. Limit default
`50`, max `200`.

- `connector_type` — when given, only stations with a price for that connector
  are returned, each carrying just that connector's latest price.
- `vehicle_id` — when given and accessible, each price is annotated with
  `cost_per_km` ($/km) derived from the vehicle's EV efficiency
  (`avg_efficiency_wh_per_km` from the EV stats service) — fully deterministic,
  no AI.

Live list picks the arbitration winner per (station, connector_type, day) so
the live list and the history chart tell the same story.

### `GET /charging/station/{station_id}/prices` — station detail sheet

All connector prices at a single station. Optional `vehicle_id` for
cost-per-km annotation. Returns `404` when the station is unknown.

### `GET /charging/attribution` — open-data attribution

Returns the attribution list and source identifiers (`wa`, `qld`).

### `GET /charging/stations/{station_id}/history` — 30-day price history

```
GET /charging/stations/{station_id}/history?connector_type=&days=
```

Reads exclusively from `charging_prices` cache +
`charging_price_arbitrations` (the daily Celery beat task is the only
refresher). `days` clamped `1..30` (default `PRICE_HISTORY_DAYS`).

Each series point carries the winning `source` + `arbitration_score` plus a
`raw_sources` array of every contributing feed observation for that
(station, connector_type, day) bucket, so clients can show inputs.

### Watchlist (price alerts) — `GET/POST/DELETE /charging/watchlist`

Per-user CRUD on `charging_price_watchlist` (station + connector_type +
optional `target_price_per_kwh` threshold). Duplicates on
`(user_id, station_id, connector_type)` upsert `target_price_per_kwh` instead
of creating a new row.

| Method | Path | Description |
|--------|------|-------------|
| GET | `/charging/watchlist` | Current user's watch list |
| POST | `/charging/watchlist` | Add / update a watch entry |
| DELETE | `/charging/watchlist/{watch_id}` | Remove a watch entry |

### `POST /charging/watchlist/notify` — on-demand price-check + push

Checks every watched station+connector against its target price and pushes an
alert when the current price meets or beats the threshold. Mirrors the periodic
Celery task `check_charging_price_alerts`. Dedupes per
`(user, station, connector_type, day)` via `notification_deliveries` so the
same alert isn't re-sent all day.

Returns `{checked, triggered, skipped_no_price, skipped_no_target, alerts}`.

## Schemas

**ChargingStationOut**: `id`, `source`, `brand`, `name`, `address`, `lat`,
`lon`, `connector_types` (CSV), `max_power_kw`, `logo`, `distance_km`,
`prices[]`.

**ChargingPriceOut**: `connector_type`, `price_per_kwh` (cents/kWh),
`effective_at`, `cost_per_km` ($/km when `vehicle_id` given), `source`,
`arbitration_score`.

**ChargingWatchlistIn**: `station_id`, `connector_type`,
`target_price_per_kwh` (optional cents/kWh alert threshold).

**ChargingWatchlistOut**: `id`, `user_id`, `station_id`, `connector_type`,
`target_price_per_kwh`, `created_at`.

**ChargingStationHistoryOut**: `station_id`, `source`, `connector_type`,
`days`, `series[]` of `ChargingHistoryPoint` (connector_type, price_per_kwh,
effective_at, source, score, raw_sources[]).

## Models

| Table | Purpose |
|-------|---------|
| `charging_stations` | One row per station (source, source_id, brand, location, connector types, max power) |
| `charging_prices` | One price observation per (station, connector_type, effective_at) |
| `charging_price_arbitrations` | Winner per (station, connector_type, day) with score + candidate count |
| `charging_price_watchlist` | Per-user watch entries (station + connector + target price) |

## Notes

- `price_per_kwh` is stored in **cents per kWh**.
- `cost_per_km` = `price × avg Wh/km / 100000` → $/km for the selected vehicle.
- Arbitration blends source authority, price freshness, and inter-source
  spread (see `charging_source_arbitration.py`).
- The daily Celery beat task refreshes prices and arbitrations; the on-demand
  `/watchlist/notify` endpoint triggers alerts without waiting for the beat.
