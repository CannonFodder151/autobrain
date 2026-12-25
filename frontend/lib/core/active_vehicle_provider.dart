import 'package:flutter/foundation.dart';

import '../core/auth_state.dart';
import '../core/models.dart';

/// Global active-vehicle state (multi-vehicle garage). Holds the fetched
/// vehicle list and the currently selected vehicle, and notifies listeners on
/// switch. Screens read [active] instead of keeping their own `_selected`.
class ActiveVehicleProvider extends ChangeNotifier {
  ActiveVehicleProvider({required this.auth});

  final AuthState auth;

  List<Vehicle> vehicles = const [];
  Vehicle? active;
  bool loading = false;
  String? error;

  Future<void> load() async {
    loading = true;
    error = null;
    notifyListeners();
    try {
      final data = await auth.api.get('/vehicles') as List;
      vehicles = data
          .map((e) => Vehicle.fromJson(e as Map<String, dynamic>))
          .toList();
      active = Vehicle.resolveSelection(vehicles, active);
    } catch (e) {
      error = '$e';
    }
    loading = false;
    notifyListeners();
  }

  void setActive(Vehicle v) {
    active = v;
    notifyListeners();
  }

  Future<void> refresh() => load();
}
