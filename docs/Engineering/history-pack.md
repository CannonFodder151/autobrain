# Shareable history pack (AUT-400 Phase 3b / AUT-1666)

Read-only, expiring, revocable service-history pack. Gated by
`HISTORY_PACK_ENABLED` (default `false`; all routes return 404 when off).
Do **not** enable in any deployed environment until Security sign-off on the
implementation is recorded (AUT-1665 checklist).

## API

- `POST /api/v1/vehicles/{vehicle_id}/history-pack` — owner only
  (`require_write` + ownership). Body (unknown fields rejected):
  `expires_in_hours` (default 168, min 1, max 720), `format` (`zip` default,
  `pdf`), `include_fields` (`rego`, `nickname`), `confirm_include_fields`
  (must be `true` when `include_fields` is non-empty). Returns `{id, url,
  expires_at}`; the raw token in `url` is shown once.
- `DELETE /api/v1/vehicles/{vehicle_id}/history-pack/{pack_id}` — owner only,
  immediate + idempotent revoke. Deletes the MinIO object and invalidates the
  token.
- `GET /api/v1/history-packs/{token}` — public, no account. `application/zip`
  or `application/pdf` attachment. Unknown/expired/revoked/missing object all
  return uniform `404`. Route-level fail-closed limits: 30 req/min per IP and
  10 req/min per token (429 + `Retry-After`; 503 if Redis is unavailable).
  `Cache-Control: no-store`, `Referrer-Policy: no-referrer`,
  `X-Robots-Tag: noindex, nofollow`, `X-Content-Type-Options: nosniff`.

Create limits: 10/hour per user, 3 active packs per vehicle, one concurrent
generation per vehicle. Caps: 500 records, 20 MB output.

## Pack contents (allowlist)

Defaults: completed service records with `id`, `status`, `service_date`,
`completed_date`, `created_at`, `odometer_km`, `service_type`, `cost`,
`currency`, `next_due_km`, `next_due_date`, items (`name`, `quantity`,
`unit_cost`, `kind`, `part_no`), `generated_at`, `schema_version`
(`history-pack-v1`) and non-identifying vehicle label (make/model).

Excluded by default: owner name/email/phone/address/user ID, VIN, rego,
nickname, receipt images/`photo_keys`, internal MinIO keys, raw AI fields and
free-text notes/workshop/description (may contain PII/VIN). Rego/nickname only
included when explicitly requested **and** confirmed; the server records the
confirmed field list, timestamp and `history-pack-consent-v1`.

Storage: private bucket prefix `history-packs/{pack_id}.{ext}` (key independent
of token; no presigned URLs returned). Only `token_hash` (SHA-256) is stored in
DB. `history-packs/` is excluded from admin asset backup/restore exports; DB
backups contain only hashes/keys (no raw tokens, no pack object bytes).
Access logs are minimal (`pack_id`, event, outcome, timestamp); nginx access
logging is off for `/api/v1/history-packs/`, uvicorn access log filter and the
global rate-limit key redact the token.

## Cleanup and MinIO lifecycle

Celery beat runs `app.workers.tasks.purge_expired_history_packs` hourly:
deletes expired/revoked rows + objects, and removes orphan objects under
`history-packs/`. Runs even when the flag is off (rollback path).

Platform-owned MinIO lifecycle backstop: add a bucket lifecycle rule for prefix
`history-packs/` expiring objects 31 days after creation (max token expiry is
30 days; gives >=1 day margin). Example `mc` command:

```bash
mc ilm rule add myminio/autobrain-assets \
  --prefix "history-packs/" --expire-days 31
```

## Rollback

1. Set `HISTORY_PACK_ENABLED=false` in the environment and restart backend.
   All history-pack routes return 404; no new packs can be created or read.
2. Purge existing packs + objects (deletes every row/object, not just expired):

```bash
docker compose exec backend python - <<'PY'
import asyncio
from datetime import datetime, timezone

from sqlalchemy import update

from app.db.session import SessionLocal
from app.models.history_pack import HistoryPack
from app.services.history_pack import purge_expired_history_packs

async def main():
    async with SessionLocal() as db:
        await db.execute(update(HistoryPack).values(expires_at=datetime.now(timezone.utc)))
        await db.commit()
        print(await purge_expired_history_packs(db))

asyncio.run(main())
PY
```

Alternatively
`docker compose exec worker celery -A app.workers.celery_app call app.workers.tasks.purge_expired_history_packs`
for expired/revoked only. Verify share URLs now return 404 and
`mc ls myminio/autobrain-assets/history-packs/` is empty.
