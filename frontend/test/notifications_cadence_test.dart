import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:provider/provider.dart';

import 'package:autobrain/core/api_client.dart';
import 'package:autobrain/core/auth_state.dart';
import 'package:autobrain/screens/notifications/notifications_screen.dart';

class _FakeApi extends ApiClient {
  _FakeApi(this._pref) : super('test-token');
  final Map<String, dynamic> _pref;
  String? lastPath;
  Map<String, dynamic>? lastBody;

  @override
  Future<dynamic> get(String path, {Map<String, String>? query}) async {
    if (path.endsWith('/notifications')) return _pref;
    return <String, dynamic>{};
  }

  @override
  Future<dynamic> put(String path, [Object? body]) async {
    lastPath = path;
    lastBody = (body is Map) ? body.cast<String, dynamic>() : <String, dynamic>{};
    return <String, dynamic>{};
  }
}

class _FakeAuth extends AuthState {
  _FakeAuth(this.apiOverride);
  final ApiClient apiOverride;

  @override
  ApiClient get api => apiOverride;
}

Widget _host({required ApiClient api, required String vehicleId}) {
  return ChangeNotifierProvider<AuthState>(
    create: (_) => _FakeAuth(api),
    child: MaterialApp(home: NotificationsScreen(vehicleId: vehicleId)),
  );
}

Finder _repeatDays(WidgetTester tester, String text) =>
    find.byWidgetPredicate((w) =>
        w is TextField && w.controller?.text == text);

void main() {
  testWidgets('loads repeat days from API into field', (t) async {
    final api = _FakeApi(<String, dynamic>{
      'push_enabled': true,
      'email_enabled': true,
      'discord_enabled': false,
      'service_due_days': 7,
      'service_due_km': 500,
      'service_reminder_repeat_days': 30,
      'fuel_gap_km': 0,
      'rego_expiry_days': 0,
    });
    await t.pumpWidget(_host(api: api, vehicleId: 'v1'));
    await t.pumpAndSettle();
    expect(_repeatDays(t, '30'), findsOneWidget);
  });

  testWidgets('defaults to 0 when field absent (older API)', (t) async {
    final api = _FakeApi(<String, dynamic>{
      'push_enabled': true,
      'email_enabled': true,
      'discord_enabled': false,
      'service_due_days': 7,
      'service_due_km': 500,
      // no service_reminder_repeat_days
      'fuel_gap_km': 0,
      'rego_expiry_days': 0,
    });
    await t.pumpWidget(_host(api: api, vehicleId: 'v1'));
    await t.pumpAndSettle();
    expect(_repeatDays(t, '0'), findsOneWidget);
  });

  testWidgets('persists repeat days on save', (t) async {
    final api = _FakeApi(<String, dynamic>{
      'push_enabled': true,
      'email_enabled': true,
      'discord_enabled': false,
      'service_due_days': 7,
      'service_due_km': 500,
      'service_reminder_repeat_days': 0,
      'fuel_gap_km': 0,
      'rego_expiry_days': 0,
    });
    await t.pumpWidget(_host(api: api, vehicleId: 'v1'));
    await t.pumpAndSettle();
    await t.enterText(_repeatDays(t, '0'), '45');
    await t.tap(find.text('Save notification settings'));
    await t.pumpAndSettle();
    expect(api.lastPath, '/vehicles/v1/notifications');
    expect(api.lastBody?['service_reminder_repeat_days'], 45);
    expect(find.text('Settings saved'), findsOneWidget);
  });

  testWidgets('rejects out-of-range repeat days and does not save', (t) async {
    final api = _FakeApi(<String, dynamic>{
      'push_enabled': true,
      'email_enabled': true,
      'discord_enabled': false,
      'service_due_days': 7,
      'service_due_km': 500,
      'service_reminder_repeat_days': 0,
      'fuel_gap_km': 0,
      'rego_expiry_days': 0,
    });
    await t.pumpWidget(_host(api: api, vehicleId: 'v1'));
    await t.pumpAndSettle();
    await t.enterText(_repeatDays(t, '0'), '99');
    await t.tap(find.text('Save notification settings'));
    await t.pumpAndSettle();
    expect(api.lastPath, isNull);
    expect(find.textContaining('between 0 and 90'), findsOneWidget);
  });
}
