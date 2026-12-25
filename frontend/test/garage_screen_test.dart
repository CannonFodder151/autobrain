import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:provider/provider.dart';

import 'package:autobrain/core/active_vehicle_provider.dart';
import 'package:autobrain/core/api_client.dart';
import 'package:autobrain/core/auth_state.dart';
import 'package:autobrain/screens/garage/garage_screen.dart';

class _FakeApi extends ApiClient {
  _FakeApi() : super(null);

  @override
  Future<dynamic> get(String path, {Map<String, String>? query}) async {
    if (path == '/vehicles') {
      return <dynamic>[
        {
          'id': 'v-1',
          'nickname': 'My Car',
          'make': 'Toyota',
          'model': 'Camry',
          'year': 2020,
          'odometerKm': 45000,
          'rego': 'ABC123',
          'vehicleType': 'car',
          'condition': 'good',
          'isPrimary': true,
          'isShared': false,
          'clubReg': false,
        },
      ];
    }
    return <dynamic>[];
  }
}

class _FakeAuth extends AuthState {
  @override
  ApiClient get api => _FakeApi();
}

void main() {
  testWidgets('GarageScreen renders active vehicle card', (WidgetTester tester) async {
    final auth = _FakeAuth();
    final provider = ActiveVehicleProvider(auth: auth);
    await provider.load();

    await tester.pumpWidget(
      MultiProvider(
        providers: [
          ChangeNotifierProvider<AuthState>.value(value: auth),
          ChangeNotifierProvider<ActiveVehicleProvider>.value(value: provider),
        ],
        child: const MaterialApp(home: GarageScreen()),
      ),
    );
    await tester.pumpAndSettle();

    expect(find.text('My Garage'), findsOneWidget);
    expect(find.textContaining('My Car'), findsWidgets);
  });
}
