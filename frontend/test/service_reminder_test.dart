import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:shared_preferences/shared_preferences.dart';
import 'package:provider/provider.dart';

import 'package:autobrain/core/api_client.dart';
import 'package:autobrain/core/auth_state.dart';
import 'package:autobrain/screens/notifications/notifications_screen.dart';

class _FakeApi extends ApiClient {
  _FakeApi() : super(null);
  @override
  Future<dynamic> get(String path, {Map<String, String>? query}) async {
    return {
      'push_enabled': true, 'email_enabled': true, 'discord_enabled': false,
      'service_due_days': 7, 'service_due_km': 500,
      'service_reminder_repeat_days': 0, 'fuel_gap_km': 0,
      'rego_expiry_days': 0, 'discord_webhook_url': null,
    };
  }
  @override
  Future<dynamic> put(String path, [Object? body, Map<String, String>? headers]) async => null;
  @override
  Future<dynamic> post(String path, [Object? body, Map<String, String>? headers]) async => null;
}

void main() {
  SharedPreferences.setMockInitialValues({});
  testWidgets('loads defaults and shows service-due cards', (tester) async {
    await tester.pumpWidget(ChangeNotifierProvider<AuthState>(
      create: (_) => AuthState.test(api: _FakeApi()),
      child: MaterialApp(home: NotificationsScreen(vehicleId: 'v1')),
    ));
    await tester.pumpAndSettle();
    expect(find.text('Service due alerts'), findsOneWidget);
    expect(find.textContaining('Notify when a scheduled service'), findsOneWidget);
    expect(find.byKey(Key('repeat-days')), findsOneWidget);
  });

  testWidgets('shows loading then content', (tester) async {
    await tester.pumpWidget(ChangeNotifierProvider<AuthState>(
      create: (_) => AuthState.test(api: _FakeApi()),
      child: MaterialApp(home: NotificationsScreen(vehicleId: 'v1')),
    ));
    expect(find.byType(CircularProgressIndicator), findsOneWidget);
    await tester.pumpAndSettle();
    expect(find.byType(CircularProgressIndicator), findsNothing);
    expect(find.text('Channels'), findsOneWidget);
  });
}
