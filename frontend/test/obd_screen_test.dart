import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:shared_preferences/shared_preferences.dart';
import 'package:provider/provider.dart';

import 'package:autobrain/core/api_client.dart';
import 'package:autobrain/core/auth_state.dart';
import 'package:autobrain/screens/obd/obd_screen.dart';

class _FakeApi extends ApiClient {
  _FakeApi() : super(null);
  @override
  Future<dynamic> get(String path, {Map<String, String>? query}) async {
    if (path.endsWith('/obd/settings')) return {'enabled': false, 'auto_connect': false};
    if (path.endsWith('/obd/codes')) return {'codes': []};
    if (path.endsWith('/vehicles/v1')) return {'id': 'v1', 'name': 'Car'};
    return null;
  }
  @override
  Future<dynamic> post(String path, [Object? body, Map<String, String>? headers]) async => null;
}

void main() {
  SharedPreferences.setMockInitialValues({});
  testWidgets('shows loading then OBD screen content', (tester) async {
    await tester.pumpWidget(ChangeNotifierProvider<AuthState>(
      create: (_) => AuthState.test(api: _FakeApi()),
      child: MaterialApp(home: ObdScreen(vehicleId: 'v1')),
    ));
    await tester.pump();
    expect(find.byType(CircularProgressIndicator), findsOneWidget);
    for (var i = 0; i < 5 && find.byType(CircularProgressIndicator).evaluate().isNotEmpty; i++) {
      await tester.pump();
    }
    expect(find.text('OBD'), findsOneWidget);
  });

  testWidgets('renders disabled state when OBD not enabled', (tester) async {
    await tester.pumpWidget(ChangeNotifierProvider<AuthState>(
      create: (_) => AuthState.test(api: _FakeApi()),
      child: MaterialApp(home: ObdScreen(vehicleId: 'v1')),
    ));
    for (var i = 0; i < 8; i++) {
      await tester.pump();
    }
    expect(find.byType(AppBar), findsOneWidget);
    expect(find.byType(FilledButton), findsNothing);
  });
}
