import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import 'app.dart';
import 'core/active_vehicle_provider.dart';
import 'core/auth_state.dart';
import 'core/active_vehicle_provider.dart';
import 'core/config.dart';
import 'core/connectivity_service.dart';
import 'core/misconfigured_backend_screen.dart';
import 'core/offline_cache.dart';
import 'core/models.dart';
import 'services/car/car_kit_service.dart';
import 'services/obd/obd_trip_monitor.dart';

void main() async {
  WidgetsFlutterBinding.ensureInitialized();
  AutoBrainApp.initialFragment = Uri.base.fragment;
  await AppConfig.load();
  await ConnectivityService.instance.init();
  // Drop expired SQLite cache rows before the first screen reads them.
  // Best-effort; never blocks boot on failure.
  OfflineCache.instance.clearExpired().catchError((_) {});
  // Boot-time reachability probe (AUT-2272 M0). Failures do not throw — we
  // mount MisconfiguredBackendScreen so the user can retry instead of
  // staring at a blank window. Server picker + login still work once the
  // probe passes.
  await AppConfig.validate();
  final bootError = AppConfig.lastValidationOk == false;
  runApp(
    MultiProvider(
      providers: [
        ChangeNotifierProvider(create: (_) => AuthState()),
        ChangeNotifierProxyProvider<AuthState, ActiveVehicleProvider>(
          create: (ctx) => ActiveVehicleProvider(auth: ctx.read<AuthState>()),
          update: (ctx, auth, prev) => prev ?? ActiveVehicleProvider(auth: auth),
        ),
      ],
      child: bootError
          ? const MaterialApp(home: MisconfiguredBackendScreen())
          : const _VehicleBoot(),
    ),
  );
  // Resume background OBD trip recording (auto-connect + any buffered trip)
  // without the user having to open the OBD screen. No-op when no vehicle has
  // been set up with an adapter yet.
  ObdTripMonitor.instance.start();
  // Phone-side auto trip path (AUT-367): re-arms the car-kit BT + GPS speed
  // monitor on the same recorder, so a drive starts logging without Android
  // Auto approval or an OBD adapter.
  CarKitTripMonitorService.instance.start();
}

/// Boot wrapper that loads the vehicle list once logged in and seeds the
/// [ActiveVehicleProvider], so the active selection persists across tabs and
/// restarts (AUT-2244).
class _VehicleBoot extends StatefulWidget {
  const _VehicleBoot();

  @override
  State<_VehicleBoot> createState() => _VehicleBootState();
}

class _VehicleBootState extends State<_VehicleBoot> {
  bool _loaded = false;

  @override
  void initState() {
    super.initState();
    _loadVehicles();
  }

  Future<void> _loadVehicles() async {
    final auth = context.read<AuthState>();
    if (!auth.isLoggedIn) {
      if (mounted) setState(() => _loaded = true);
      return;
    }
    final provider = context.read<ActiveVehicleProvider>();
    try {
      final data = await auth.api.get('/vehicles') as List;
      final vehicles = data
          .map((e) => Vehicle.fromJson(e as Map<String, dynamic>))
          .toList();
      if (!mounted) return;
      provider.setVehicles(vehicles);
    } catch (_) {
      // Vehicle list load is non-fatal; screens fall back to their own fetch.
    }
    if (!mounted) return;
    setState(() => _loaded = true);
  }

  @override
  Widget build(BuildContext context) {
    final provider = context.watch<ActiveVehicleProvider>();
    if (!_loaded || !provider.restored) {
      return const MaterialApp(
        home: Scaffold(body: Center(child: CircularProgressIndicator())),
      );
    }
    return VehicleScope(
      vehicle: provider.active,
      child: const AutoBrainApp(),
    );
  }
}