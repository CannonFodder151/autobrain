import 'package:flutter_test/flutter_test.dart';
import 'package:shared_preferences/shared_preferences.dart';

import 'package:autobrain/core/active_vehicle_provider.dart';
import 'package:autobrain/core/models.dart';

Vehicle _v(String id, {bool isPrimary = false, bool isShared = false}) =>
    Vehicle(
      id: id,
      nickname: id,
      isPrimary: isPrimary,
      isShared: isShared,
    );

void main() {
  setUp(() => SharedPreferences.setMockInitialValues({}));

  test('setVehicles resolves primary/first as active when none selected', () {
    final p = ActiveVehicleProvider();
    p.setVehicles([_v('a'), _v('b', isPrimary: true)]);
    expect(p.active?.id, 'b');
  });

  test('setVehicles preserves active selection when still present', () {
    final p = ActiveVehicleProvider();
    p.setVehicles([_v('a'), _v('b')]);
    p.setActive('a');
    p.setVehicles([_v('a'), _v('b'), _v('c')]);
    expect(p.active?.id, 'a');
  });

  test('setActive(null) clears selection', () {
    final p = ActiveVehicleProvider();
    p.setVehicles([_v('a')]);
    p.setActive('a');
    p.setActive(null);
    expect(p.active, isNull);
  });

  test('restored becomes true', () async {
    final p = ActiveVehicleProvider();
    await Future.delayed(const Duration(milliseconds: 50));
    expect(p.restored, isTrue);
  });
}
