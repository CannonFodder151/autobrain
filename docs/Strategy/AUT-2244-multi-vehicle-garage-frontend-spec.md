# AUT-2244 · P1 Multi-vehicle garage (consumer) — Frontend UI spec

**Owner:** Frontend Engineer | **Parent:** AUT-2242 | **Stack:** Flutter (web+mobile)

## Goal
Vehicle picker/switcher + per-vehicle navigation context across web and mobile shells, so every screen (diagnostics, fuel, services, receipts, mods, valuation, OBD) operates against the currently selected vehicle.

## Active vehicle state
- New `ActiveVehicleProvider` (ChangeNotifier) holding `Vehicle? active` and list `_vehicles`.
- Persisted in `SharedPreferences` key `active_vehicle_id`; restored on app start; falls back to first vehicle.
- Exposed via `context.watch<ActiveVehicleProvider>()`; `setActive(id)` updates + notifies.
- Auto-selects when only one vehicle; clears to null if deleted.

## Vehicle picker widget (`VehicleSwitcher`)
- Compact chip in AppBar of vehicle-scoped screens: `[2018 GTI ▼]`.
- Tap → bottom sheet / dropdown listing vehicles (nickname, rego, year/make/model) with checkmark on active + "Add vehicle" trailing action.
- Web: dropdown menu; Mobile: modal bottom sheet.
- Reusable as `VehicleSwitcher` in `lib/widgets/vehicle_switcher.dart` (both repos).

## Per-vehicle navigation context
- Routes that are vehicle-scoped accept optional `?vehicleId=` query param; default to active vehicle.
- `VehicleScope` InheritedWidget wrapping vehicle-scoped subtrees; screens read `context.vehicle` instead of fetching list.
- Tab bar / bottom nav keeps active vehicle across tabs (global provider).

## Screens touched
- Web (`autobrain/frontend`): diagnostics, fuel, services, receipts, mods, valuation, obd, logbook, electricity, insights.
- Mobile (`autobrain-mobile`): same set.
- Each screen header gains `VehicleSwitcher`; empty state prompts "Add a vehicle" when none.

## API
- No new endpoints; reuse `GET /vehicles`. Active selection client-side only.

## Acceptance
- Switching vehicle updates all scoped screens without full reload.
- Active vehicle persists across app restarts and tabs.
- Empty garage shows add-vehicle CTA.
- Web + mobile parity.

## Out of scope (Phase 2)
- Multi-vehicle comparison, household shared switching, OBD auto-detect vehicle.
"