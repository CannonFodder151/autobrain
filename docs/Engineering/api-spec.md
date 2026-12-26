# AutoBrain API Specification

Base URL: `/api/v1`. Auth: `Authorization: Bearer <token>` (JWT). Interactive spec: `http://<host>/docs` (OpenAPI).

For partners integrating with AutoBrain, read
[integrating-autobrain.md](integrating-autobrain.md) first — it is the human-readable
guide with worked examples for the global API (auth + user management).

Access tiers: `role` ∈ `admin | user | demo`; `free_account` (per-user) disables **AI features and rego lookup** (403 on those endpoints). File exports are available on all plans. Demo accounts are read-only.

Vehicle sharing: a user with an accepted share on a vehicle can read and write its data. For shared vehicles, **AI and rego feature entitlement follows the owner's plan** — a free account invited to a paid owner's car gets the owner's features on that car.

## Auth

| Method | Path | Description |
|--------|------|-------------|
| POST   | `/auth/login` | Login; returns `token_pair` or `{mfa_required, mfa_token}` when MFA enabled |
| GET    | `/auth/config` | Public client config: `{signup_enabled, mfa_enforced}` (drives the app's signup button) |
| POST   | `/auth/mfa/verify` | Complete login with TOTP code |
| POST   | `/auth/refresh` | Refresh tokens |
| POST   | `/auth/logout` | Invalidate current session/refresh token |
| GET    | `/auth/me` | Current user (role, mfa_enabled, free_account, obd_enabled, obd_auto_connect, vehicle_count) |
| PATCH  | `/auth/settings` | Self-service toggles: `obd_auto_connect` (only this field — `free_account` is admin-managed) |
| GET    | `/auth/export` | Export your whole profile (user + vehicles + records) as JSON |
| POST   | `/auth/import` | Restore an exported profile **onto the logged-in account** (wipes that user's existing vehicles/records) |
| GET    | `/auth/mfa/setup` | Generate TOTP secret + QR |
| POST   | `/auth/mfa/setup-session` | Begin MFA setup (returns a session token) |
| POST   | `/auth/mfa/complete-setup` | Complete MFA setup with a verified code — returns a token pair |
| POST   | `/auth/mfa/enable` / `/auth/mfa/disable` | Verify code, enable/disable MFA |
| POST   | `/auth/password-reset/request` / `/confirm` | Email reset link / confirm |
| POST   | `/auth/signup` | Self-service Free-tier signup (display name + email; setup link emailed). **403 when `SELF_SIGNUP_ENABLED=false`** |
| POST   | `/auth/register` | **Admin-only** — create a user account |

### Passkeys (WebAuthn) (`/auth/passkey`)

WebAuthn passwordless login (AUT-3447). Supported COSE algorithms: ES256 (`-7`),
EdDSA (`-8`), RS256 (`-257`). Credentials live in `passkey_credentials`; a
`(user_id, credential_id)` pair is unique.

| Method | Path | Description |
|--------|------|-------------|
| POST   | `/auth/passkey/register/begin` | Get a `PublicKeyCredentialCreationOptions` challenge (user already authenticated) |
| POST   | `/auth/passkey/register/complete` | Store the attested credential; returns the new credential id |
| POST   | `/auth/passkey/authenticate/begin` | Get an assertion challenge for an email/username (no JWT required) |
| POST   | `/auth/passkey/authenticate/complete` | Verify the assertion; returns a token pair |
| GET    | `/auth/passkey/list` | Registered passkeys for the current user |
| DELETE | `/auth/passkey/{credential_id}` | Revoke a passkey |

## Admin users & server (admin role only)

| Method | Path | Description |
|--------|------|-------------|
| GET    | `/admin/users?q=` | List/search users |
| POST   | `/admin/users` | Create user (incl. free_account, obd_enabled, max_vehicles) |
| PATCH  | `/admin/users/{id}` | Update role/active/password/quota/free_account/obd_enabled |
| DELETE | `/admin/users/{id}` | Delete user |
| POST   | `/admin/users/{id}/re-upgrade` | Re-grant a paid tier to an account (default `enabled=true`) |
| GET    | `/admin/version` | Server version (local only — no GitHub check) |
| GET    | `/admin/backup` | Download full JSON database snapshot |
| POST   | `/admin/restore` | Upload a backup to wipe & restore the database (DANGEROUS) |

## Admin API (machine-to-machine, `X-Admin-API-Key` header, `ADMIN_API_KEY` env)

| Method | Path | Description |
|--------|------|-------------|
| GET    | `/admin-api/users` | List users |
| POST   | `/admin-api/users` | Create user (role, quota, free_account, obd_enabled, password/invite) |
| PATCH  | `/admin-api/users/{id}` | Update permissions (role, max_vehicles, free_account, obd_enabled, is_active, password) |
| POST   | `/admin-api/users/{id}/disable` | Disable an account |
| DELETE | `/admin-api/users/{id}` | Delete a user |
| GET    | `/admin-api/backup` | Download full JSON database snapshot (machine-to-machine) |
| POST   | `/admin-api/restore` | Wipe & restore the database from an uploaded backup (DANGEROUS) |

## Vehicles

| Method | Path | Description |
|--------|------|-------------|
| GET/POST | `/vehicles` | List / create. List returns owned vehicles plus vehicles shared with you (`is_shared`, `shared_by` set on shared rows) |
| GET/PATCH/DELETE | `/vehicles/{id}` | Detail / update / delete. Shared users can read, but only the owner can update/delete |
| POST   | `/vehicles/rego-lookup` | Plate + state → VIN, make, model, year, engine. **Paid only**; pass optional `vehicle_id` to gate by that vehicle's owner (a shared free invitee inherits the owner's plan) |
| GET    | `/vehicles/{id}/timeline` | Unified event timeline |
| POST   | `/vehicles/{id}/shares` | Owner invites another account by email (creates a pending share) |
| GET    | `/vehicles/{id}/shares` | Owner lists shares (`pending`/`accepted`, invitee name + email) |
| GET    | `/vehicle-shares` | Invitee lists shares on them (`pending`/`accepted`, vehicle nickname + owner name) |
| POST   | `/vehicle-shares/{id}/accept` | Invitee accepts a pending share → vehicle appears in their garage |
| POST   | `/vehicle-shares/{id}/deny` | Invitee declines a pending share → share removed |
| DELETE | `/vehicle-shares/{id}` | Owner revokes access, or invitee removes a shared vehicle from their garage |

Sharing flow: the owner shares by email → the invitee sees a pending invite with **Accept/Deny** in the Vehicles screen → only after accepting does the car appear in their garage (labelled `Invited by <owner>`), and either party can later remove access. Pending invites grant no data access.

`club_reg: bool` — club-registered vehicles have the **digital logbook disabled** (product rule [PR-1](product-rules.md#pr-1--club-reg-disables-the-digital-logbook-victoria): Victoria requires the physical VicRoads club log book).

## Services (`/vehicles/{id}/services`)

| Method | Path | Description |
|--------|------|-------------|
| GET/POST | `/vehicles/{id}/services` | List / create |
| GET/PATCH/DELETE | `/vehicles/{id}/services/{service_id}` | Detail / edit (items replace + status) / delete |
| POST   | `/vehicles/{id}/services/predict` | AI next-service prediction |
| GET    | `/vehicles/{id}/services/export?fmt=csv\|pdf\|zip` | Export completed history; `zip` bundles the CSV with the receipt/scan images |

Completing a scheduled service created from a diagnostic auto-resolves (green-tick) that diagnostic.

## Fuel (`/vehicles/{id}/fuel`)

| Method | Path | Description |
|--------|------|-------------|
| GET/POST | `` | List / add fill-up (updates vehicle odometer unless a newer logbook trip exists) |
| PATCH/DELETE | `/{fuel_id}` | Edit / delete a fill-up |
| GET    | `/stats` | Totals, averages, series |
| GET    | `/export?fy=` | CSV export per Australian financial year (also accepts `fmt=zip`) |
| POST   | `/receipt?ai=true\|false` | Fuel receipt photo. `ai=true` OCR-fills litres & price/L then user enters odometer; `ai=false` stores photo only. |
| GET    | `/prices/7eleven?region=&fuel_type=` | Accurate 7-Eleven prices (projectzerothree.info). Deterministic, no AI. `lat`+`lng` switches to nearest-store mode (`max_results`, `max_km`). |

## Servo Spy fuel map (`/api/fuel`) — PREMIUM ONLY

Deterministic, no-AI. All routes require a premium account; free accounts get
`403 "Fuel prices are a premium feature. Upgrade to enable it."`. Every response
carries `X-Fuel-Data-Attribution`. Data comes from the Celery `ingest_fuel_prices`
task (WA FuelWatch + NSW FuelCheck + QLD Fuel Prices). See [fuel-servo-spy.md](../Finance/fuel-servo-spy.md).

| Method | Path | Description |
|--------|------|-------------|
| GET    | `/fuel/types` | Data-driven catalogue of observed fuel types (91/95/98/E10/Diesel/LPG) |
| GET    | `/fuel/brands` | Brand list for station logos |
| GET    | `/fuel/stations?lat=&lon=&radiusKm=&fuelType=` | Stations within `radiusKm` of `(lat,lon)`, each with prices for `fuelType` |
| GET    | `/fuel/station/{id}/prices` | All fuel prices at a station (detail sheet) |
| GET    | `/fuel/attribution` | Open-data attribution for the aggregated feeds |

## Fuel price watchlist (`/api/v1/fuel-prices`)

User fuel-price watchlist (station alerts), separate from the premium Servo Spy map at `/api/fuel`.

| Method | Path | Description |
|--------|------|-------------|
| GET    | `/fuel-prices` | List tracked fuel price records |
| GET    | `/fuel-prices/watchlist` | User watchlist entries |
| POST   | `/fuel-prices/watchlist` | Add a station to the watchlist |
| DELETE | `/fuel-prices/watchlist/{watch_id}` | Remove a watchlist entry |

## Logbook (`/vehicles/{id}/logbook`) — ATO claiming, non-club-reg vehicles only

Product rule [PR-1](product-rules.md#pr-1--club-reg-disables-the-digital-logbook-victoria): club-reg vehicles return `403` on every logbook route (create, list, stats, update, export, odometer-photo); only `DELETE` stays open for cleanup.

| Method | Path | Description |
|--------|------|-------------|
| POST   | `` | Start a trip (time/date, GPS location, odometer, work/private, reason) |
| GET    | `?fy=` | List trips per financial year |
| GET    | `/stats?fy=` | Trip / distance / work % totals |
| PATCH  | `/{entry_id}` | Edit trip; set end time/date/odometer to complete (updates the vehicle odometer) |
| GET    | `/{entry_id}` | Single trip incl. `gps_samples` route (list stays light — no samples) |
| DELETE | `/{entry_id}` | Delete a trip |
| GET    | `/export?fy=` | ATO logbook CSV per financial year |
| POST   | `/odometer-photo` | OCR a dashboard photo → odometer reading (AI, paid) |

Trips may carry a GPS route: `gps_samples` is a list of `{"t": <epoch seconds>, "lat": deg, "lon": deg}` points (WGS84) accepted on POST/PATCH. Invalid `0,0` (no-fix) and out-of-range points are dropped server-side (deterministic, no AI). The board CSV schema `epoch,...,lat,lon` (raw degrees x10^7) is accepted by `backend/app/services/trip_gps.py::parse_board_csv`.

## Dongle devices (`/devices`) & WiFi trip upload — AUT-918

Dongle devices (esp32-diy board, BLE + WiFi) upload **completed** trips unattended. Design note (decision in AUT-918): a single idempotent device-scoped batch endpoint is used instead of the two-phase app logbook surface (POST start + PATCH complete) because the board deep-sleeps between drives and may upload days later — a split start/complete pair would leave orphan `in_progress` rows.

User-scoped routes use JWT; the upload route is authenticated by an opaque per-device key:

- **Device API key**: created via `POST /devices` (returned once, plaintext). Server stores only a sha256 digest + a 10-char prefix index. The dongle presents it as `X-Device-API-Key` — never a JWT (short-lived, would expire mid-offline queue).
- **Vehicle binding**: `vehicle_id` is set at create time (or in-app later); every uploaded trip lands in that vehicle's logbook. Same PR-1 club-reg rule applies (403).
- **Idempotency**: each trip carries the dongle's stable `device_trip_id`; server dedupes on `(device_id, device_trip_id)`, so WiFi retries never double-log.

| Method | Path | Description |
|--------|------|-------------|
| GET    | `/devices` | List my devices (id, name, vehicle_id, last_seen_at) — plaintext key never returned |
| POST   | `/devices` | Create device (`{name, vehicle_id?}`) → returns `{...device, api_key}` (**one-time**; save it) |
| POST   | `/devices/{device_id}/trips` | Upload batch of completed trips (`X-Device-API-Key`); returns `{accepted, duplicates, vehicle_id}` |
| POST   | `/devices/verify` | Dongle-server backchannel verify call |
| POST   | `/devices/{device_id}/codes` | Push OBD fault codes to the bound vehicle |
| POST   | `/devices/{device_id}/vehicle-type` | Set/update the device's vehicle type |

Upload payload — `POST /devices/{device_id}/trips`:

```json
{
  "trips": [{
    "device_trip_id": "trip-1767200000",
    "started_at": "2026-08-01T09:00:00Z",
    "ended_at": "2026-08-01T09:30:00Z",
    "start_odometer_km": null,
    "end_odometer_km": null,
    "distance_km": null,
    "gps_samples": [{"t": 1767200000, "lat": -33.8687241, "lon": 151.2109053}]
  }]
}
```

Trips are created `status=completed`, `source=diy_dongle`. `gps_samples` runs through the same deterministic cleaner as the app logbook. Errors: `401` bad/missing key, `404` key≠path device, `409` no vehicle bound / bound vehicle gone, `403` club-reg vehicle.

## OBD-II (`/vehicles/{id}/obd`)

| Method | Path | Description |
|--------|------|-------------|
| GET    | `/settings` | `{enabled, auto_connect}` (access is admin-granted) |
| POST   | `/vin` | Auto-populate the VIN if missing |
| POST   | `/codes/read` | Read live fault codes from the vehicle |
| POST   | `/codes/clear` | Clear fault codes |
| GET    | `/sessions` | List OBD sessions |
| POST   | `/sessions` | Start an OBD session |
| GET    | `/sessions/{session_id}` | Session detail |
| POST   | `/sessions/{session_id}/stop` | Stop a session |
| POST   | `/sessions/{session_id}/samples` | Ingest live samples |
| GET    | `/sessions/{session_id}/samples` | List session samples |
| GET    | `/sessions/{session_id}/export` | Export session CSV/KML |
| POST   | `/freeze-frames` | Request a freeze-frame snapshot |
| GET    | `/freeze-frames` | List freeze frames |
| POST   | `/readiness` | Get readiness monitors |
| GET    | `/readiness` | List readiness monitors |
| POST   | `/mode6` | Run Mode 6 tests |
| GET    | `/mode6` | List Mode 6 results |

Code entries can be pushed into the diagnostic AI tool.

## Diagnostics (`/vehicles/{id}/diagnostics`)

| Method | Path | Description |
|--------|------|-------------|
| POST   | `` | Run AI diagnosis (symptoms + OBD codes). AI & paid only. |
| GET    | `` | List (incl. `status`: open/resolved) |
| POST   | `/{id}/add-to-service` | Queue as a scheduled service |
| POST   | `/{id}/resolve` | Mark resolved once fixed |
| DELETE | `/{id}` | Delete a diagnostic |

A diagnostic auto-flips to `resolved` when its linked service is completed.

## Mods, Receipts, Parts, Valuation, Analytics, Notifications

- **Mods** (`/vehicles/{id}/mods`): GET/POST, PATCH/DELETE `/{mod_id}`, POST `/impact` (AI), GET `/export?fmt=csv|pdf|zip`.
- **Receipts** (`/vehicles/{id}/receipts`): POST (multipart → async OCR), GET, POST `/{id}/apply-to-service`.
- **Parts** (`/vehicles/{id}/parts`): GET/POST, PATCH/DELETE `/{id}`, POST `/{id}/movement`, GET `/reorder-suggestions` (rule-based: flags parts at or below `min_quantity` — not AI).
- **Parts — SCA lookup** (`/vehicles/{id}/parts/sca-lookup`): GET with `{rego, state, make, model, year, refresh}` → resolves the vehicle (rego+state via rego-lookup, else make/model/year), scrapes the Supercheap Auto parts-guide via the market-data container, and returns **Inventory-formatted** parts (`name`, `category`, `sku`, `supplier`, `brand`, `description`, `service_group`) normalised + 9Router-tidied. Cached 24h in `sca_parts_cache`.
- **Parts — service prefill** (`/vehicles/{id}/parts/suggest-for-service`): POST `{service_type, rego?, state?, refresh?}` → returns `items` (ServiceItemIn shape) for an AI-suggested service, **preferring parts already in the user's inventory** whose category matches the service, then Supercheap Auto suggestions for that service type.
- **Valuation** (`/vehicles/{id}/valuation`): POST (AI — disabled on free accounts), GET `/history`, GET `/market` (live CarsGuide/CarSales market data for the vehicle, cached 24h; `vehicle_type` routes cars vs motorcycles), GET `/market/search?q=` (search live listings across an arbitrary query, cached 24h). The estimate is anchored on the cached market median; when the user hasn't supplied a condition, it is inferred deterministically from diagnostics + service history (`condition` module) and surfaced in the response `factors` (`condition_estimate`, `condition_confidence`, `condition_score`, `condition_signals`).
- **Analytics** (`/vehicles/{id}/analytics`): GET (spend, TCO, cost/km, forecast, insights).
- **Notifications** (`/vehicles/{id}/notifications`): GET preferences, PUT update preferences (no `/test` endpoint).

## Engineer marketplace (`/engineers`) — AUT-3661

AutoBrain Shop: discover, review and verify engineers. Search is **deterministic**
(filters + keyword, no LLM). Profile `embedding` is a generated 9Router embedding
stored as a serialised float list in a `Text` column — it is **not** a pgvector
column and does not participate in the cosine-similarity search path.

| Method | Path | Description |
|--------|------|-------------|
| GET    | `/engineers/search?q=&postcode=&radius_km=&lat=&lon=&specialty=&min_rating=&sort_by=` | Search/filter engineers (keyword across name, specialties, certifications; optional geospatial radius) |
| GET    | `/engineers/{engineer_id}` | Engineer detail incl. reviews |
| POST   | `/engineers/` | Create an engineer profile |
| GET    | `/engineers/{engineer_id}/reviews` | Reviews for an engineer |
| POST   | `/engineers/{engineer_id}/reviews?rating=&title=&body=&service_type=&cost=` | Leave a review (1–5) |
| POST   | `/engineers/{engineer_id}/embeddings` | Generate the profile embedding; returns `{status: embedded \| no_text_for_embedding \| embedding_failed}` |

## Social issues blog (`/social/issues`) — AUT-627

Community help requests. Posts are federated to the hosted instance's hub when
`SOCIAL_FEDERATION_HOSTED=true`.

| Method | Path | Description |
|--------|------|-------------|
| GET    | `/social/issues?tag=&q=&cursor=` | List/search posts |
| POST   | `/social/issues` | Create a post |
| GET    | `/social/issues/{post_id}` | Post detail with comments |
| PATCH  | `/social/issues/{post_id}` | Edit own post |
| DELETE | `/social/issues/{post_id}` | Delete own post |
| POST   | `/social/issues/{post_id}/comments` | Add a comment |
| POST   | `/social/issues/{post_id}/comments/{comment_id}/answer` | Mark a comment as the accepted answer |
| POST   | `/social/issues/{post_id}/flag` | Flag a post |
| POST   | `/social/issues/{post_id}/comments/{comment_id}/flag` | Flag a comment |

## Dongle firmware (`/dongle`) — AUT-1673

Firmware manifests for the OBD2 dongle. Binaries are stored in MinIO and served
via signed URL; the client verifies `sha256` before flashing.

| Method | Path | Description |
|--------|------|-------------|
| GET    | `/dongle/firmware/latest?model=` | Latest firmware manifest for a model |
| GET    | `/dongle/firmware/installed?serial_number=&model=` | What a given dongle last reported it is running |
| POST   | `/dongle/firmware/report` | Dongle reports installed firmware (client-side) |
| POST   | `/dongle/firmware` | Publish a firmware manifest (admin) |



## Billing (`/billing`) — hosted (Stripe)

| Method | Path | Description |
|--------|------|-------------|
| POST   | `/checkout` | Create a Stripe Checkout session for a plan |
| GET    | `/pricing` | Public pricing (plans, early-adopter promo) |
| POST   | `/portal` | Open the customer billing portal |
| POST   | `/cancel` | Cancel the subscription |
| POST   | `/webhook` | Stripe webhook (subscription lifecycle) |
| GET    | `/iap/catalog` | Mobile in-app purchase product catalog (App Store / Google Play) |
| POST   | `/iap/verify` | Verify Apple/Google purchase receipt |
| POST   | `/iap/webhook/apple` | App Store server notifications |
| POST   | `/iap/webhook/google` | Google Play RTDN |

## Coverage matrix (`/coverage`) — AUT-1649

Versioned feature-coverage registry used by the mobile/web coverage badge
(AUT-1652). Default-off `enhanced_coverage_enabled` gate: the matrix reports
`enhanced: none` until Phase 1 enables enhanced coverage.

| Method | Path | Description |
|--------|------|-------------|
| GET    | `/coverage/matrix` | Coverage registry: schema version, generic/enhanced/limited states, reason codes, enabled flags (`enhanced_coverage_enabled`) |

## Service plan (`/vehicles/{id}/service-plan`) — AUT-1654

Explainable per-vehicle service plan (deterministic-first, optional 9Router
enrichment). Default-off `SERVICE_PLAN_ENABLED` rollout flag (AUT-400 Phase 0).
Requires access to the vehicle (owner or accepted share).

| Method | Path | Description |
|--------|------|-------------|
| GET    | `/vehicles/{id}/service-plan` | Structured service-plan basis/rationale, heuristic confidence, diagnostic safety handling, server-side telemetry |

## Ownership insights pack (`/vehicles/{id}/insights-pack`) — AUT-405 / AUT-1674

Deterministic resale-readiness/valuation drivers + trend status, TCO parity with
`/analytics`, cached market freshness, canonical disclaimer, PDF export.
Default-off `INSIGHTS_PACK_ENABLED` gate; structured telemetry on view/export.
See [insights-pack-api.md](insights-pack-api.md) for the full contract.

| Method | Path | Description |
|--------|------|-------------|
| GET    | `/vehicles/{id}/insights-pack` | Insights pack JSON (gated by `INSIGHTS_PACK_ENABLED`) |
| GET    | `/vehicles/{id}/insights-pack/export` | PDF export of the pack |

## Social feed & posts (`/api/v1/social`)

Community feed (distinct from the issues blog at `/social/issues`).

| Method | Path | Description |
|--------|------|-------------|
| GET    | `/social/feed` | Global/household feed |
| GET    | `/social/my-posts` | Caller's own posts |
| POST   | `/social/posts` | Create post |
| GET    | `/social/posts/{post_id}` | Post detail |
| PATCH  | `/social/posts/{post_id}` | Edit own post |
| DELETE | `/social/posts/{post_id}` | Delete own post |
| POST   | `/social/posts/{post_id}/comments` | Add comment |
| GET    | `/social/posts/{post_id}/comments` | List comments |
| POST   | `/social/posts/{post_id}/likes` | Like post |
| GET    | `/social/posts/{post_id}/likes` | List likes |
| POST   | `/social/posts/{post_id}/report` | Report post |
| POST   | `/social/posts/{post_id}/share-link` | Create share link |
| GET    | `/social/share/{token}` | Resolve share link |
| POST   | `/social/uploads` | Upload post media |
| POST   | `/social/posts/{post_id}/flag` | Flag post |
| POST   | `/social/posts/{post_id}/comments/{comment_id}/flag` | Flag comment |

## Search

| Method | Path | Description |
|--------|------|-------------|
| GET    | `/search?q=&entity_types=` | Hybrid search across diagnostics, services, modifications and receipts. Keyword ILIKE always runs; vector cosine similarity layers on top when the embedding router is reachable. `entity_types` is a comma-separated string (e.g. `diagnostic,service`); omit for all. |

## System

| Method | Path | Description |
|--------|------|-------------|
| GET    | `/health` | Liveness |
| GET    | `/ready` | Nginx readiness probe; proxies to backend `/health` (200 = ready) |
| WS     | `/ws/{user_id}` | Live push (receipt.processed, etc.) |

## AI gateway (port 8001)

| Method | Path | Description |
|--------|------|-------------|
| GET    | `/health` | Liveness + router status |
| GET    | `/v1/modules` | List modules |
| POST   | `/v1/{module}` | Infer — `diagnostics`, `service-prediction`, `ocr`, `fuel-ocr`, `odometer`, `resale`, `mod-impact`, `advisor`, `car-check`, `condition`, `parts-guide`, `social-image` |

All modules are deterministic-first (temperature 0) and validate/clamp numeric output (`resale` clamps low ≤ estimated ≤ high; `advisor` `decision` is immutable). The `social-image` module uses Pillow (always available) and optionally calls Pollinations for AI images.

## Ownership Advisor (`/advisor`) — premium-only, paid tier

The Ownership Advisor is a single in-app surface with six sub-modules. Five are deterministic; one (AI Advisor) reasons over the others via 9Router. Full IA, routing and fallback contract in [`docs/adr/0001-ownership-advisor.md`](adr/0001-ownership-advisor.md). All routes require the user to have access to a `vehicle_id` (owner or accepted share); Dream Car additionally takes a target `{make, model, year}` in the body. Entitlement gate: free accounts get `403`; demo accounts get `403` on AI Advisor only.

| Method | Path | Description |
|--------|------|-------------|
| GET    | `/advisor/value` | Current vehicle market value (low / mid / high), comparables (same make/model/year ±3y), trade-in band. Deterministic only. |
| GET    | `/advisor/replace` | Used replacement cost, new replacement cost, funding gap (`replace_cost - current_value - trade_in`), monthly saving target. Deterministic only. |
| GET    | `/advisor/upgrade` | Next 1-2 tier options (same model), similar-vehicle suggestions, trade-up delta (monthly + total). Deterministic only. |
| POST   | `/advisor/finance` | Body `{down_payment, term_months, rate_pct}`. Returns amortization table + total cost + effective monthly for `{buy, finance, lease}`. Novated lease returns `{mode: "novated", status: "coming_soon"}`. Deterministic only. |
| POST   | `/advisor/dream` | Body `{make, model, year}`. Returns lookup (live market median), affordability analysis, repayment estimate (re-uses `/advisor/finance` calc). |
| POST   | `/advisor/car-check` | Vehicle inspection checklist generation. |
| POST   | `/advisor/ai` | Body `{question, value, replace, upgrade, finance, dream?}`. Returns `{decision, confidence, rationale, next_actions, model, based_on}`. Routes through 9Router (`AI_ROUTER_URL`); deterministic fallback when unreachable — `model` is `"rule-based-fallback"` and the response shape is identical. |

Response envelope (every advisor response):

```json
{
  "module": "value|replace|upgrade|finance|dream|ai",
  "vehicle_id": "<uuid or null>",
  "generated_at": "<iso8601>",
  "model": "rule-based-fallback|rule-based+ai|9router/<combo>",
  "data": { /* module-specific structured output */ },
  "factors": { /* optional provenance / signals */ }
}
```

Caching: every response is cacheable for **24 h**. Frontend offline cache key is `sha256("advisor:{module}:{vehicle_id}:{stable_body_hash}")`; backend `market_listing_cache` keys remain `(make, model, year)`. Rate-limited via the existing `require_ai_rate_limit` dependency on AI paths.
## Home Assistant Integration (AUT-2541)

| Method | Path | Description |
|--------|------|-------------|
| `GET`  | `/ha/vehicles` | All accessible vehicles (HA token auth) |
| `GET`  | `/ha/vehicles/{id}/service-intervals` | Upcoming service intervals |
| `GET`  | `/ha/vehicles/{id}/analytics` | Analytics summary |
| `GET`  | `/ha/service-reminders` | All service reminders (all accessible vehicles) |
| `POST` | `/ha/tokens` | Create a new HA integration token |
| `GET`  | `/ha/tokens` | List the caller's HA tokens |
| `DELETE` | `/ha/tokens/{id}` | Revoke a token |

HA endpoints are authenticated via the `X-HA-API-Key` header (`abha_...`).
The token-management path (`/ha/tokens`) takes the normal Bearer JWT. Full
setup guide: [`docs/home-assistant-integration.md`](../home-assistant-integration.md).
