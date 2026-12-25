/// Global active-vehicle state (ChangeNotifier via provider).
library;

import 'package:flutter/widgets.dart';
import 'package:shared_preferences/shared_preferences.dart';

import 'models.dart';

const String kActiveVehiclePrefsKey = 'active_vehicle_id';

class ActiveVehicleProvider extends ChangeNotifier {
  ActiveVehicleProvider({this.apiFetch}) {
    _restore();
  }

  /// Optional async fetcher used to refresh the vehicle list (defaults to a
  /// no-op so the provider can be constructed in tests).
  final Future<List<Vehicle>> Function()? apiFetch;

  List<Vehicle> _vehicles = const [];
  Vehicle? _active;
  bool _restored = false;

  List<Vehicle> get vehicles => List.unmodifiable(_vehicles);
  Vehicle? get active => _active;
  bool get restored => _restored;

  Future<void> _restore() async {
    try {
      final prefs = await SharedPreferences.getInstance();
      final saved = prefs.getString(kActiveVehiclePrefsKey);
      if (saved != null && _vehicles.any((v) => v.id == saved)) {
        _active = _vehicles.firstWhere((v) => v.id == saved);
      }
    } catch (_) {
      // Ignore prefs errors; fall back to first vehicle.
    }
    _restored = true;
    notifyListeners();
  }

  /// Replace the vehicle list (e.g. after a fetch). Preserves the active
  /// selection when it still exists; otherwise resolves to primary/first.
  void setVehicles(List<Vehicle> vehicles) {
    _vehicles = vehicles;
    _active = Vehicle.resolveSelection(vehicles, _active);
    if (_active != null) {
      _persist(_active!.id);
    } else {
      _persist(null);
    }
    notifyListeners();
  }

  /// Select a vehicle by id. Persists the choice.
  void setActive(String? id) {
    if (id == null) {
      _active = null;
      _persist(null);
      notifyListeners();
      return;
    }
    final v = _vehicles.firstWhere(
      (v) => v.id == id,
      orElse: () => _vehicles.isEmpty ? _active! : _vehicles.first,
    );
    _active = v;
    _persist(v.id);
    notifyListeners();
  }

  void _persist(String? id) async {
    try {
      final prefs = await SharedPreferences.getInstance();
      if (id == null) {
        await prefs.remove(kActiveVehiclePrefsKey);
      } else {
        await prefs.setString(kActiveVehiclePrefsKey, id);
      }
    } catch (_) {}
  }
}

/// InheritedWidget exposing the active vehicle to a subtree.
class VehicleScope extends InheritedWidget {
  const VehicleScope({
    super.key,
    required this.vehicle,
    required super.child,
  });

  final Vehicle? vehicle;

  static Vehicle? of(BuildContext context) {
    final scope = context.dependOnInheritedWidgetOfExactType<VehicleScope>();
    return scope?.vehicle;
  }

  @override
  bool updateShouldNotify(VehicleScope oldWidget) => oldWidget.vehicle != vehicle;
}
