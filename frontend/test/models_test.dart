import 'package:flutter_test/flutter_test.dart';

import 'package:autobrain/core/models.dart';

void main() {
  test('Vehicle.fromJson parses backend payload', () {
    final v = Vehicle.fromJson(const {
      'id': 'v1',
      'nickname': 'The Whip',
      'rego': 'ABC123',
      'make': 'Toyota',
      'model': 'Camry',
      'year': 2021,
      'odometer_km': 42000,
      'condition': 'good',
      'is_primary': true,
    });
    expect(v.displayName, contains('Toyota'));
    expect(v.year, 2021);
    expect(v.isPrimary, isTrue);
  });

  test('Part.needsReorder', () {
    final low = Part.fromJson(const {
      'id': 'p1',
      'name': 'Oil filter',
      'category': 'filters',
      'quantity': 1,
      'min_quantity': 3,
    });
    expect(low.needsReorder, isTrue);
  });

  test('ObdPartRecommendation.fromJson parses backend payload', () {
    final r = ObdPartRecommendation.fromJson(const {
      'code': 'P0301',
      'part_name': 'Spark Plug',
      'part_category': 'ignition',
      'fitment_confidence': 0.85,
      'reason': 'Cylinder 1 misfire',
      'cart_deep_link': 'https://www.supercheapauto.com.au/spare-parts/ignition',
      'vehicle': {'make': 'Toyota', 'model': 'Camry', 'year': 2021},
    });
    expect(r.partName, 'Spark Plug');
    expect(r.fitmentConfidence, 0.85);
    expect(r.cartDeepLink, contains('supercheapauto'));
  });

  test('Vehicle equality is id-based', () {
    final a = Vehicle.fromJson(const {'id': 'v1', 'nickname': 'A'});
    final b = Vehicle.fromJson(const {'id': 'v1', 'nickname': 'B'});
    final c = Vehicle.fromJson(const {'id': 'v2', 'nickname': 'A'});
    expect(a, equals(b));
    expect(a, isNot(equals(c)));
    expect(a.hashCode, b.hashCode);
  });

  test('Vehicle.resolveSelection re-syncs selection to a fresh instance', () {
    final fresh = Vehicle.fromJson(const {'id': 'v1', 'nickname': 'Edited'});
    final other = Vehicle.fromJson(const {'id': 'v2', 'nickname': 'Other'});
    final stale = Vehicle.fromJson(const {'id': 'v1', 'nickname': 'Old'});
    expect(Vehicle.resolveSelection([fresh, other], stale), same(fresh));
  });

  test('Vehicle.resolveSelection falls back when current is gone', () {
    final primary = Vehicle.fromJson(
        const {'id': 'p', 'nickname': 'Primary', 'is_primary': true});
    final other = Vehicle.fromJson(const {'id': 'o', 'nickname': 'Other'});
    final gone = Vehicle.fromJson(const {'id': 'x', 'nickname': 'Gone'});
    expect(Vehicle.resolveSelection([primary, other], gone), same(primary));
    expect(Vehicle.resolveSelection([primary, other], null), same(primary));
    expect(Vehicle.resolveSelection([], gone), isNull);
  });

  test('Vehicle.byId resolves the requested vehicle, not the first', () {
    final crown = Vehicle.fromJson(
        const {'id': 'crown', 'nickname': 'Crown', 'is_primary': true});
    final fazer = Vehicle.fromJson(const {'id': 'fazer', 'nickname': 'Fazer'});
    expect(Vehicle.byId([crown, fazer], 'crown'), same(crown));
    expect(Vehicle.byId([crown, fazer], 'fazer'), same(fazer));
    expect(Vehicle.byId([crown, fazer], 'missing'), same(crown));
    expect(Vehicle.byId([], 'missing'), isNull);
  });

  test('Vehicle.fromJson parses fuel_type (AUT-1819)', () {
    final v = Vehicle.fromJson(const {
      'id': 'f1',
      'nickname': 'The Whip',
      'fuel_type': '98',
    });
    expect(v.fuelType, '98');
  });

  test('Vehicle.fromJson tolerates missing fuel_type (AUT-1819)', () {
    final v = Vehicle.fromJson(const {'id': 'f2', 'nickname': 'No Fuel'});
    expect(v.fuelType, isNull);
  });

  test('Vehicle.fromJson parses share fields', () {
    final v = Vehicle.fromJson(const {
      'id': 's1',
      'nickname': 'The Whip',
      'is_shared': true,
      'shared_by': 'Alice Owner',
    });
    expect(v.isShared, isTrue);
    expect(v.sharedBy, 'Alice Owner');
    expect(v.dropdownLabel, 'The Whip (Invited by Alice Owner)');
  });

  test('Vehicle dropdownLabel unchanged when owned', () {
    final v = Vehicle.fromJson(const {'id': 'o1', 'nickname': 'Mine'});
    expect(v.isShared, isFalse);
    expect(v.dropdownLabel, 'Mine');
  });

  group('LogEntry auto source labels', () {
    test('car_auto trips are auto-logged as "auto (car kit)"', () {
      final e = LogEntry.fromJson(const {
        'id': 'l1',
        'source': 'car_auto',
        'status': 'completed',
        'started_at': '2026-08-01T09:00:00Z',
      });
      expect(e.isAutoLogged, isTrue);
      expect(e.autoSourceLabel, 'auto (car kit)');
    });

    test('obd_auto trips keep the OBD label', () {
      final e = LogEntry.fromJson(const {
        'id': 'l2',
        'source': 'obd_auto',
        'status': 'completed',
      });
      expect(e.isAutoLogged, isTrue);
      expect(e.autoSourceLabel, 'auto (OBD)');
    });

    test('manual trips are not auto-logged', () {
      final e = LogEntry.fromJson(const {'id': 'l3', 'source': 'manual'});
      expect(e.isAutoLogged, isFalse);
    });
  });
}

group('Household models', () {
  test('Household.fromJson parses backend payload', () {
    final h = Household.fromJson(const {
      'id': 'hh1',
      'name': "Family cars",
      'owner_user_id': 'u1',
      'created_at': '2026-01-01T00:00:00Z',
      'updated_at': '2026-01-02T00:00:00Z',
      'vehicle_count': 3,
      'member_count': 2,
    });
    expect(h.id, 'hh1');
    expect(h.name, 'Family cars');
    expect(h.ownerUserId, 'u1');
    expect(h.vehicleCount, 3);
    expect(h.memberCount, 2);
  });

  test('Household.fromJson tolerates missing counts', () {
    final h = Household.fromJson(const {
      'id': 'hh1',
      'name': 'H',
      'owner_user_id': 'u1',
      'created_at': '2026-01-01T00:00:00Z',
      'updated_at': '2026-01-02T00:00:00Z',
    });
    expect(h.vehicleCount, 0);
    expect(h.memberCount, 0);
  });

  test('HouseholdMember status helpers', () {
    final pending = HouseholdMember(
      id: 'm1', userId: 'u2', displayName: 'Bob', status: 'pending');
    final accepted = HouseholdMember(
      id: 'm2', userId: 'u3', displayName: 'Ada', status: 'accepted');
    expect(pending.isPending, isTrue);
    expect(pending.isAccepted, isFalse);
    expect(accepted.isAccepted, isTrue);
  });

  test('HouseholdMember.fromJson parses backend payload', () {
    final m = HouseholdMember.fromJson(const {
      'id': 'm1',
      'user_id': 'u2',
      'display_name': 'Bob Viewer',
      'role': 'viewer',
      'status': 'accepted',
      'accepted_at': '2026-01-03T00:00:00Z',
    });
    expect(m.displayName, 'Bob Viewer');
    expect(m.role, 'viewer');
    expect(m.status, 'accepted');
    expect(m.isAccepted, isTrue);
  });

  test('HouseholdInvite.fromJson parses backend payload', () {
    final inv = HouseholdInvite.fromJson(const {
      'id': 'inv1',
      'household_id': 'hh1',
      'household_name': 'Family cars',
      'email': 'bob@example.com',
      'status': 'pending',
      'invited_by': 'Alice',
      'created_at': '2026-01-01T00:00:00Z',
    });
    expect(inv.householdName, 'Family cars');
    expect(inv.email, 'bob@example.com');
    expect(inv.invitedBy, 'Alice');
    expect(inv.isPending, isTrue);
  });

  test('HouseholdDashboard.fromJson parses totals, monthly and vehicles', () {
    final d = HouseholdDashboard.fromJson(const {
      'totals': {'fuel': 120.5, 'service': 80.0, 'mods': 30.25, 'tco': 230.75, 'total_km': 5000},
      'monthly': [
        {'month': '2026-01', 'fuel': 40.0, 'service': 30.0, 'mod': 10.0},
        {'month': '2026-02', 'fuel': 50.0, 'service': 20.0, 'mod': 0.0},
      ],
      'vehicles': [
        {'vehicle_id': 'v1', 'nickname': 'Car A', 'fuel': 60.0, 'service': 40.0, 'mods': 15.0, 'tco': 115.0},
        {'vehicle_id': 'v2', 'nickname': 'Car B', 'fuel': 60.5, 'service': 40.0, 'mods': 15.25, 'tco': 115.75},
      ],
    });
    expect(d.totals.fuel, 120.5);
    expect(d.totals.tco, 230.75);
    expect(d.totals.totalKm, 5000);
    expect(d.monthly.length, 2);
    expect(d.monthly[0].month, '2026-01');
    expect(d.monthly[0].mod, 10.0);
    expect(d.vehicles.length, 2);
    expect(d.vehicles[1].nickname, 'Car B');
    expect(d.vehicles[1].tco, 115.75);
  });

  test('HouseholdDashboard tolerates missing fields', () {
    final d = HouseholdDashboard.fromJson(const {});
    expect(d.totals.fuel, 0);
    expect(d.monthly, isEmpty);
    expect(d.vehicles, isEmpty);
  });
});
