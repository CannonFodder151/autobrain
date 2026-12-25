# Changelog

All notable changes to this project are documented in this file.
Format follows [Keep a Changelog](https://keepachangelog.com/).

> This is the single shared changelog for BOTH the hosted (web) app (`frontend/`)
> and the mobile app (`CannonFodder151/autobrain-mobile`). Every feature or
> user-facing change ships with an entry here under `[Unreleased]` — see
> `CONTRIBUTING.md` for the frontend-parity + changelog rules.


## [Unreleased]

### Added (AUT-2075)
- feat(backend): add /vehicles/{vehicle_id}/electricity CRUD endpoints (GET/POST/PATCH/DELETE) with ElectricityLog model, schema, service, and alembic migration; recomputes km_per_kwh/cost_per_km efficiency chaining on create/update-delete

### Fixed (AUT-1465)
- chore(deploy): bump demo/default compose digest pins to the clean 0.3.331 images (backend 0bece3ed, ai 1c17d8e8, demo frontend 1236e1c5, default frontend d9784f38) — removes the broken 0.3.327 digest pin that caused the default.autobrainservice.app crash loop

### Fixed (AUT-1467)
- ci: add merge-conflict-marker, compileall, app.main import and passkey regression gates
- ci: post-build backend container smoke test (/health, /api/v1/auth/config, login 401, no Celery VersionMismatch)
- ci: external synthetic monitor for default/demo/hosted health with Discord alerts

## [0.3.353] - 2026-12-25

### Fixed (AUT-1034)
- fix(security): parameterize SQL in engineer search (AUT-1034)

## [0.3.352] - 2026-12-25

### Fixed (AUT-2093)
- fix(alembic): unify migration heads into single head `m3rge09` (merge aut402_repair_hints + aut908_db_indexes), resolve repair_hints FK violation on fresh DB by validating authored_by/reviewed_by against users (AUT-2093)

## [0.3.351] - 2026-12-25

### Added (AUT-2155)
- feat(frontend): Community Garage build-sheet publish/unpublish UI with opt-in field gating (share scope) + share link generation in the build editor; author can hide a build from the feed while keeping it editable

## [0.3.350] - 2026-12-25

### Added (AUT-1675)
- feat(frontend): Ownership Insights report UI + PDF export — readiness score, valuation, trend and TCO cards, sample-data banner, graceful 404/403 gating behind `INSIGHTS_PACK_ENABLED`, PDF export via `GET /vehicles/{id}/insights-pack/export?format=pdf`, plus unit widget tests

## [0.3.349] - 2026-12-25

### Added (AUT-1749)
- feat(frontend): household multi-vehicle UI — household list/create/pending invites, shared dashboard, member and vehicle management, owner export ZIP, shared vehicle badge, flag-gated home tile (`HOUSEHOLDS_ENABLED`)
