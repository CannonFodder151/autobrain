import 'package:flutter/material.dart';
import 'package:flutter_secure_storage/test/test_flutter_secure_storage_platform.dart';
import 'package:flutter_secure_storage_platform_interface/flutter_secure_storage_platform_interface.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:provider/provider.dart';
import 'package:shared_preferences/shared_preferences.dart';

import 'package:autobrain/core/api_client.dart';
import 'package:autobrain/core/auth_state.dart';
import 'package:autobrain/screens/fleet/fleet_dashboard_screen.dart';

class _FakeApi extends ApiClient {
  _FakeApi() : super(null);

  @override
  Future<dynamic> get(String path, {Map<String, String>? query}) async {
    if (path == '/fleet/vehicles') {
      return [
        {'id': 'v1', 'name': 'Truck 1', 'status': 'moving', 'lat': -37.8, 'lng': 144.9, 'speed_kph': 42.0, 'last_seen': '2026-09-03T00:00:00'},
      ];
    }
    if (path == '/fleet/alerts') {
      return [
        {'id': 'a1', 'vehicle_id': 'v1', 'vehicle_name': 'Truck 1', 'severity': 'warn', 'message': 'Speeding', 'created_at': '2026-09-03T00:00:00', 'acked': false},
      ];
    }
    return [];
  }

  @override
  Future<dynamic> post(String path, [Object? body, Map<String, String>? headers]) async {
    return null;
  }
}

class _FakeAuth extends AuthState {
  @override
  ApiClient get api => _FakeApi();
}

Widget _app() => ChangeNotifierProvider<AuthState>(
      create: (_) => _FakeAuth(),
      child: const MaterialApp(home: FleetDashboardScreen()),
    );

void main() {
  setUp(() {
    SharedPreferences.setMockInitialValues({});
    FlutterSecureStoragePlatform.instance = TestFlutterSecureStoragePlatform({});
  });

  testWidgets('renders fleet dashboard vehicles and alerts', (tester) async {
    await tester.pumpWidget(_app());
    await tester.pumpAndSettle();
    expect(find.text('Fleet Dashboard'), findsOneWidget);
    expect(find.text('Truck 1'), findsWidgets);
    expect(find.text('Speeding'), findsOneWidget);
  });
}
