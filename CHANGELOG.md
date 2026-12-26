# Changelog

All notable changes to this project are documented in this file.
Format follows [Keep a Changelog](https://keepachangelog.com/).

> This is the single shared changelog for BOTH the hosted (web) app (`frontend/`)
> and the mobile app (`CannonFodder151/autobrain-mobile`). Every feature or
> user-facing change ships with an entry here under `[Unreleased]` — see
> `CONTRIBUTING.md` for the frontend-parity + changelog rules.


## [Unreleased]

### Added (AUT-2405, AUT-2407, AUT-2408)
- feat(shop-website): workshop management page (/workshops) with create/edit/delete, inline validation + API errors, backed by `/api/v1/workshops` (AUT-2405)
- feat(shop-website): appointment scheduling page (/appointments) with booking form + list linked to workshop + customer selectors, backed by `/api/v1/appointments` (AUT-2407)
- feat(shop-website): inventory + customer management page (/operations) with stock adjust + customer create/edit, backed by `/api/v1/inventory` and `/api/v1/customers` (AUT-2408)
- feat(shop-website): shared API client (`src/lib/api.js`) + form validators (`src/lib/validation.js`) with unit tests (AUT-2405, AUT-2407, AUT-2408)
- feat(shop-website): register new pages in Vite MPA config + Azure SWA role routes; document pages in shop-website README (AUT-2405, AUT-2407, AUT-2408)

### Added (AUT-1825)
- feat(frontend): household invite/accept UI, role-gated dashboard, alerts and export — household invite/accept UI (owner initiates, viewer sees), role-based views (owner full / viewer read-only), aggregate maintenance/fuel/cost dashboard, per-vehicle rego + service alerts display, privacy-safe export bundle UI, compile-time `HOUSEHOLDS_ENABLED` flag (default off)
- feat(frontend): global active-vehicle provider + VehicleScope + VehicleSwitcher widget; selection persists across tabs/restarts (AUT-2244)

## [0.3.356] - 2026-12-25

### Fixed (AUT-2081)
- fix(backend): resolve backend ai_fallbacks CI test collection failure by correcting estimate_value_fallback import and predict_service assertions (AUT-2081)

## [0.3.355] - 2026-12-25

### Added (AUT-1677)
- feat(aut-1677): wire INSIGHTS_PACK_ENABLED env flag across compose tiers + gating tests (PR #2008)

## [0.3.354] - 2026-12-25

### Changed (AUT-2052)
- fix(docker-compose): expose INSIGHTS_PACK_ENABLED env var across all backend tiers (default/demo/hosted/prod) (AUT-2052)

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
