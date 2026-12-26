import 'package:flutter_test/flutter_test.dart';

import 'package:autobrain/core/api_client.dart';
import 'package:autobrain/core/household_api.dart';
import 'package:autobrain/core/models.dart';

class _FakeApi extends ApiClient {
  _FakeApi() : super(null);
  String? lastPath;
  dynamic lastBody;
  Map<String, String>? lastQuery;

  @override
  Future<dynamic> get(String path, {Map<String, String>? query}) async {
    lastPath = path;
    lastQuery = query;
    if (path == '/households') {
      return [
        {
          'id': 'hh1',
          'name': 'H1',
          'owner_user_id': 'u1',
          'created_at': '2026-01-01T00:00:00Z',
          'updated_at': '2026-01-02T00:00:00Z',
        }
      ];
    }
    if (path == '/households/hh1/members') {
      return [
        {
          'id': 'm1',
          'user_id': 'u2',
          'display_name': 'Bob',
          'role': 'viewer',
          'status': 'accepted',
          'accepted_at': '2026-01-03T00:00:00Z'
        }
      ];
    }
    if (path == '/household-invites') {
      return [
        {
          'id': 'inv1',
          'household_id': 'hh1',
          'household_name': 'H1',
          'email': 'bob@x.com',
          'status': 'pending',
          'created_at': '2026-01-01T00:00:00Z'
        }
      ];
    }
    if (path == '/households/hh1/dashboard') {
      return {
        'totals': {'fuel': 1.0, 'service': 2.0, 'mods': 3.0, 'tco': 6.0, 'total_km': 100},
        'monthly': [],
        'vehicles': [],
      };
    }
    return null;
  }

  @override
  Future<dynamic> post(String path,
      [Object? body, Map<String, String>? headers]) async {
    lastPath = path;
    lastBody = body;
    return {
      'id': 'hh1',
      'name': 'H1',
      'owner_user_id': 'u1',
      'created_at': '2026-01-01T00:00:00Z',
      'updated_at': '2026-01-02T00:00:00Z',
    };
  }

  @override
  Future<dynamic> patch(String path, [Object? body]) async {
    lastPath = path;
    lastBody = body;
    return {
      'id': 'hh1',
      'name': 'Renamed',
      'owner_user_id': 'u1',
      'created_at': '2026-01-01T00:00:00Z',
      'updated_at': '2026-01-02T00:00:00Z',
    };
  }

  @override
  Future<dynamic> delete(String path) async {
    lastPath = path;
    return null;
  }

  @override
  Future<List<int>> export(String path) async {
    lastPath = path;
    return [1, 2, 3];
  }
}

void main() {
  test('households() GET /households', () async {
    final api = _FakeApi();
    final ha = HouseholdApi(api);
    final list = await ha.households();
    expect(list.length, 1);
    expect(list[0].id, 'hh1');
    expect(list[0].name, 'H1');
    expect(api.lastPath, '/households');
  });

  test('createHousehold POSTs name', () async {
    final api = _FakeApi();
    final ha = HouseholdApi(api);
    await ha.createHousehold('New household');
    expect(api.lastPath, '/households');
    expect(api.lastBody, {'name': 'New household'});
  });

  test('renameHousehold PATCHs /households/{id}', () async {
    final api = _FakeApi();
    final ha = HouseholdApi(api);
    await ha.renameHousehold('hh1', 'Renamed');
    expect(api.lastPath, '/households/hh1');
    expect(api.lastBody, {'name': 'Renamed'});
  });

  test('deleteHousehold DELETEs /households/{id}', () async {
    final api = _FakeApi();
    final ha = HouseholdApi(api);
    await ha.deleteHousehold('hh1');
    expect(api.lastPath, '/households/hh1');
  });

  test('addVehicle POSTs vehicle_id', () async {
    final api = _FakeApi();
    final ha = HouseholdApi(api);
    await ha.addVehicle('hh1', 'v1');
    expect(api.lastPath, '/households/hh1/vehicles');
    expect(api.lastBody, {'vehicle_id': 'v1'});
  });

  test('removeVehicle DELETEs /households/{id}/vehicles/{vid}', () async {
    final api = _FakeApi();
    final ha = HouseholdApi(api);
    await ha.removeVehicle('hh1', 'v1');
    expect(api.lastPath, '/households/hh1/vehicles/v1');
  });

  test('inviteMember POSTs email + role viewer', () async {
    final api = _FakeApi();
    final ha = HouseholdApi(api);
    await ha.inviteMember('hh1', 'bob@x.com');
    expect(api.lastPath, '/households/hh1/members');
    expect(api.lastBody, {'email': 'bob@x.com', 'role': 'viewer'});
  });

  test('members() returns parsed members', () async {
    final api = _FakeApi();
    final ha = HouseholdApi(api);
    final members = await ha.members('hh1');
    expect(members.length, 1);
    expect(members[0].displayName, 'Bob');
    expect(members[0].isAccepted, isTrue);
  });

  test('removeMember DELETEs /households/{id}/members/{mid}', () async {
    final api = _FakeApi();
    final ha = HouseholdApi(api);
    await ha.removeMember('hh1', 'm1');
    expect(api.lastPath, '/households/hh1/members/m1');
  });

  test('invites() returns parsed invites', () async {
    final api = _FakeApi();
    final ha = HouseholdApi(api);
    final invs = await ha.invites();
    expect(invs.length, 1);
    expect(invs[0].email, 'bob@x.com');
    expect(invs[0].isPending, isTrue);
  });

  test('acceptInvite POSTs accept', () async {
    final api = _FakeApi();
    final ha = HouseholdApi(api);
    await ha.acceptInvite('inv1');
    expect(api.lastPath, '/household-invites/inv1/accept');
  });

  test('denyInvite POSTs deny', () async {
    final api = _FakeApi();
    final ha = HouseholdApi(api);
    await ha.denyInvite('inv1');
    expect(api.lastPath, '/household-invites/inv1/deny');
  });

  test('dashboard() forwards range query and parses', () async {
    final api = _FakeApi();
    final ha = HouseholdApi(api);
    final d = await ha.dashboard('hh1', from: '2026-01-01', to: '2026-01-31');
    expect(d.totals.fuel, 1.0);
    expect(d.totals.tco, 6.0);
    expect(api.lastPath, '/households/hh1/dashboard');
    expect(api.lastQuery, {'from': '2026-01-01', 'to': '2026-01-31'});
  });

  test('export() returns bytes', () async {
    final api = _FakeApi();
    final ha = HouseholdApi(api);
    final bytes = await ha.export('hh1');
    expect(bytes, [1, 2, 3]);
    expect(api.lastPath, '/households/hh1/export');
  });
}
