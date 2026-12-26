# AUT-2387 — Multi-Vehicle Garage + Maintenance Scheduling: DB Migration Plan

## Context
Parent: AUT-2382 (hosted stack cutover + multi-vehicle garage design). CTO design review of AUT-2242 P1/P2.

## Existing multi-vehicle design (reviewed)
- `vehicles.is_primary` (bool, default false) — primary vehicle flag.
- `users.max_vehicles` (int, default 1) — vehicle cap per user (tier-gated).
- `users.selected_vehicle_id` (str FK vehicles.id, SET NULL) — garage context selection (AUT-2243).
- `vehicle_shares` table — pending/accepted shares with invitee user (AUT-2290).
- Alembic head chain: single head `m3rge10` (verified via `alembic heads` + `test_alembic_heads.py`).

## New: maintenance scheduling
Table `maintenance_schedules`:
- `id` (PK str 36)
- `vehicle_id` FK vehicles.id ON DELETE CASCADE, indexed
- `title` str 120
- `service_type` str 60 (nullable)
- `interval_km` int (nullable) — recurrence in km
- `interval_days` int (nullable) — recurrence in days
- `next_due_date` date (indexed, nullable)
- `next_due_km` int (nullable)
- `last_completed_date` date (nullable)
- `last_completed_km` int (nullable)
- `status` str 20, default 'active', indexed (active/due/completed/paused)
- `notes` text (nullable)
- `created_at`, `updated_at` timestamptz

Indexes: vehicle_id, next_due_date, status.

## Migration strategy
- Revision: `aut2387_maint_sched`, revises `m3rge10` (current single head).
- Idempotent: `_has_table` guard so it is a no-op on hosted create_all fallback DBs.
- Re-run `alembic heads` after adding to confirm single head.
- Downgrade drops the table.

## Coordination with DevOps
- Hosted bootstrap runs `alembic upgrade head`; migration is idempotent for fallback.
- No breaking changes; additive only.
- Rollback plan: downgrade drops `maintenance_schedules` (no data loss beyond schedule rows).

## Verification
- `test_alembic_heads.py`: 7 passed, single head `aut2387_maint_sched`.
- Revision id length 20 <= 32 (fits `alembic_version.version_num`).
