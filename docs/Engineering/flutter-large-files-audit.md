# Flutter Large Files Audit — Phase 1 Modularisation

**Date:** 2026-12-17  
**Total .dart files:** 34,760 lines  
**Files >500 lines:** 11 files (identified for extraction)

---

## Files Requiring Extraction (>500 lines)

| File | Lines | Category | Suggested Extraction |
|------|-------|----------|---------------------|
| `lib/screens/servo_spy/servo_spy_screen.dart` | 1,352 | Fuel prices | Split into `widgets/` + `servo_spy/` feature module |
| `lib/screens/vass/precheck_wizard_screen.dart` | 1,044 | VASS compliance | Extract wizard steps to `widgets/vass/` |
| `lib/screens/settings/dongle_wifi_panel.dart` | 784 | Settings/Dongle | Extract to `widgets/dongle/` |
| `lib/screens/home/home_screen.dart` | 711 | Home | Extract feature cards to `widgets/home/` |
| `lib/screens/settings/license_screen.dart` | 646 | Settings/License | Extract plan cards to `widgets/license/` |
| `lib/screens/obd/obd_screen.dart` | 608 | OBD | Split into `widgets/obd/` |
| `lib/community_garage/screens/issue_detail_screen.dart` | 603 | Community Garage | Extract to `widgets/issues/` |
| `lib/screens/fuel/petrol_price_map_screen.dart` | 563 | Fuel | Extract map widgets to `widgets/fuel/` |
| `lib/screens/auth/login_screen.dart` | 536 | Auth | Extract form to `widgets/auth/` |
| `lib/screens/logbook/logbook_screen.dart` | 535 | Logbook | Extract list items to `widgets/logbook/` |
| `lib/screens/vass/compliance_results_screen.dart` | 532 | VASS compliance | Extract result cards to `widgets/vass/` |
| `lib/screens/admin/admin_screen.dart` | 513 | Admin | Extract admin sections to `widgets/admin/` |

---

## Recommended Structure After Extraction

```
lib/
├── core/                      # Shared core (api_client, auth_state, config, token_store)
├── features/                  # Feature modules (each with own widgets/, models/, services/)
│   ├── servo_spy/
│   │   ├── widgets/
│   │   │   ├── station_card.dart
│   │   │   ├── price_chart.dart
│   │   │   └── filter_bar.dart
│   │   ├── servo_spy_screen.dart (refactored < 300 lines)
│   │   └── servo_spy_controller.dart
│   ├── vass/
│   │   ├── widgets/
│   │   │   ├── wizard_step.dart
│   │   │   ├── compliance_card.dart
│   │   │   └── result_summary.dart
│   │   ├── precheck_wizard_screen.dart (refactored < 300 lines)
│   │   └── compliance_results_screen.dart (refactored < 300 lines)
│   ├── dongle/
│   │   ├── widgets/
│   │   │   ├── wifi_panel.dart
│   │   │   ├── ble_panel.dart
│   │   │   └── provisioning_flow.dart
│   │   └── dongle_settings_screen.dart
│   ├── obd/
│   │   ├── widgets/
│   │   │   ├── connection_status.dart
│   │   │   ├── live_data.dart
│   │   │   └── fault_codes.dart
│   │   └── obd_screen.dart (refactored < 300 lines)
│   ├── community_garage/
│   │   ├── widgets/
│   │   │   ├── build_card.dart
│   │   │   ├── issue_card.dart
│   │   │   ├── comment_thread.dart
│   │   │   └── share_button.dart
│   │   ├── social_screen.dart
│   │   ├── issue_detail_screen.dart (refactored < 300 lines)
│   │   └── edit_build_screen.dart
│   ├── fuel/
│   │   ├── widgets/
│   │   │   ├── price_map.dart
│   │   │   ├── station_list.dart
│   │   │   └── efficiency_chart.dart
│   │   ├── petrol_price_map_screen.dart (refactored < 300 lines)
│   │   └── fuel_screen.dart
│   ├── auth/
│   │   ├── widgets/
│   │   │   ├── login_form.dart
│   │   │   ├── signup_form.dart
│   │   │   └── mfa_setup.dart
│   │   └── login_screen.dart (refactored < 300 lines)
│   ├── logbook/
│   │   ├── widgets/
│   │   │   ├── trip_card.dart
│   │   │   ├── gps_map.dart
│   │   │   └── export_dialog.dart
│   │   └── logbook_screen.dart (refactored < 300 lines)
│   ├── admin/
│   │   ├── widgets/
│   │   │   ├── user_table.dart
│   │   │   ├── stats_cards.dart
│   │   │   └── backup_controls.dart
│   │   └── admin_screen.dart (refactored < 300 lines)
│   └── settings/
│       ├── widgets/
│       │   ├── license_cards.dart
│       │   ├── notification_prefs.dart
│       │   └── backup_restore.dart
│       ├── license_screen.dart (refactored < 300 lines)
│       └── settings_screen.dart
├── widgets/                   # Truly shared UI components (buttons, inputs, cards)
│   ├── common/
│   ├── forms/
│   └── layout/
├── theme/                     # AppTheme, colors, typography
├── main.dart                  # Entry point
└── app.dart                   # App widget
```

---

## Extraction Priority

### High Priority (Complex, business logic in UI)
1. **servo_spy_screen.dart** (1,352 lines) — Map, filtering, price charts, station details
2. **precheck_wizard_screen.dart** (1,044 lines) — Multi-step wizard with validation
3. **dongle_wifi_panel.dart** (784 lines) — Complex provisioning flow

### Medium Priority (UI-heavy, extract widgets)
4. **home_screen.dart** (711 lines) — Feature grid, stats, quick actions
5. **license_screen.dart** (646 lines) — Plan comparison, purchase flow
6. **obd_screen.dart** (608 lines) — Connection, live data, fault codes
7. **issue_detail_screen.dart** (603 lines) — Comments, photos, flagging
8. **petrol_price_map_screen.dart** (563 lines) — Map, markers, clustering

### Lower Priority (Simpler screens)
9. **login_screen.dart** (536 lines) — Form, validation, MFA
10. **logbook_screen.dart** (535 lines) — List, filters, export
11. **compliance_results_screen.dart** (532 lines) — Results display
12. **admin_screen.dart** (513 lines) — Tables, actions

---

## Pattern: Business Logic → Services/BLoC

For each feature, move business logic out of widgets:

```dart
// BEFORE: logic in widget (servo_spy_screen.dart)
class ServoSpyScreen extends StatefulWidget { ... }
class _ServoSpyScreenState extends State<ServoSpyScreen> {
  List<FuelStation> _stations = [];
  String _selectedFuel = 'ULP';
  Timer? _debounce;
  
  Future<void> _loadStations() async { ... }  // Business logic
  void _filterStations() { ... }              // Business logic
  Widget _buildMap() { ... }                  // UI
  Widget _buildList() { ... }                 // UI
}

// AFTER: separate controller/service
// lib/features/servo_spy/servo_spy_controller.dart
class ServoSpyController extends ChangeNotifier {
  List<FuelStation> stations = [];
  String selectedFuel = 'ULP';
  Timer? _debounce;
  
  Future<void> loadStations(LatLng center, double radius) async { ... }
  void filterStations(String fuelType) { ... }
}

// lib/features/servo_spy/widgets/station_map.dart
class StationMap extends StatelessWidget { ... }

// lib/features/servo_spy/servo_spy_screen.dart (now < 300 lines)
class ServoSpyScreen extends StatefulWidget { ... }
class _ServoSpyScreenState extends State<ServoSpyScreen> {
  final _controller = ServoSpyController();
  @override
  Widget build(BuildContext context) { ... }
}
```

---

## Shared Widgets to Extract First

Before feature extraction, create these shared widgets:

| Widget | Used In | Location |
|--------|---------|----------|
| `AsyncButton` | login, forms, settings | `lib/widgets/forms/async_button.dart` |
| `LoadingOverlay` | all async screens | `lib/widgets/common/loading_overlay.dart` |
| `ErrorBanner` | all error states | `lib/widgets/common/error_banner.dart` |
| `EmptyState` | empty lists | `lib/widgets/common/empty_state.dart` |
| `SectionHeader` | all settings/screens | `lib/widgets/layout/section_header.dart` |
| `InfoCard` | stats, summaries | `lib/widgets/common/info_card.dart` |
| `PhotoGrid` | build posts, issues, logbook | `lib/widgets/common/photo_grid.dart` |

---

## Verification Checklist

After extraction, verify each file:

- [ ] Main screen < 300 lines
- [ ] Business logic in `Controller`/`Service` (testable)
- [ ] Widgets in `widgets/` (reusable, composable)
- [ ] Models in `models/` (if feature-specific)
- [ ] Tests updated (widget tests for extracted widgets, unit tests for controllers)
- [ ] No circular imports
- [ ] `analysis_options.yaml` passes

---

## Related Issues

- Phase 1 Modularisation: AUT-XXXX (backend) + AUT-XXXX (frontend)
- Mobile app split: `docs/Engineering/mobile-app-split.md`
- Current test coverage: `flutter test --coverage`

---

## Next Steps

1. **Create shared widgets** (1-2 days)
2. **Extract highest-priority screens** (servo_spy, vass, dongle) — 1 week
3. **Extract medium-priority screens** — 1 week
4. **Extract lower-priority screens** — 3 days
5. **Run full test suite** and verify no regressions
6. **Update documentation** (this audit + widget catalog)