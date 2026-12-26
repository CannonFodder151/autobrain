// Widget tests for the Service Plan view (AUT-400 Phase 0).
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:provider/provider.dart';

import 'package:autobrain/core/api_client.dart';
import 'package:autobrain/core/auth_state.dart';
import 'package:autobrain/core/models.dart';
import 'package:autobrain/screens/services/service_plan_screen.dart';

class _FakeApi extends ApiClient {
  _FakeApi() : super('fake-test-token');

  @override
  Future<Map<String, dynamic>> servicePlan(String vehicleId) async => {
        'vehicle_id': vehicleId,
        'generated_at': '2026-12-26T00:00:00Z',
        'odometer_km': 50000,
        'plan_version': 1,
        'suggestions': [
          {
            'service_type': 'brakes',
            'priority': 'safety',
            'next_due_km': 55000,
            'next_due_date': '2027-01-01',
            'due_in_km': 5000,
            'due_in_days': 30,
            'confidence': 0.6,
            'confidence_basis': 'heuristic',
            'source': 'rule_fallback',
            'rationale': 'brakes overdue',
            'basis': [
              {'signal': 'mileage', 'explanation': '5000 km since last', 'value': '50000'},
            ],
            'diagnostic_refs': [
              {'id': 'd1', 'severity': 'high'},
            ],
          },
        ],
      };
}

class _NotFoundApi extends ApiClient {
  _NotFoundApi() : super('fake-test-token');

  @override
  Future<Map<String, dynamic>> servicePlan(String vehicleId) async {
    throw ApiException(404, 'Not found');
  }
}

class _TrackingApi extends ApiClient {
  _TrackingApi() : super('fake-test-token');
  String? lastPostPath;
  Map<String, dynamic>? lastPostBody;

  @override
  Future<Map<String, dynamic>> servicePlan(String vehicleId) async => {
        'vehicle_id': vehicleId,
        'generated_at': '2026-12-26T00:00:00Z',
        'odometer_km': 50000,
        'plan_version': 1,
        'suggestions': [
          {
            'service_type': 'brakes',
            'priority': 'normal',
            'next_due_km': 55000,
            'next_due_date': '2027-01-01',
            'due_in_km': 5000,
            'due_in_days': 30,
            'confidence': 0.6,
            'confidence_basis': 'heuristic',
            'source': 'rule_fallback',
            'rationale': 'brakes overdue',
            'basis': [
              {'signal': 'mileage', 'explanation': '5000 km since last', 'value': '50000'},
            ],
          },
        ],
      };

  @override
  Future<dynamic> post(String path, Map<String, dynamic>? body) async {
    lastPostPath = path;
    lastPostBody = body;
    return {};
  }
}

void main() {
  testWidgets('ServicePlanScreen renders suggestion + disclaimer', (tester) async {
    final api = _FakeApi();
    await tester.pumpWidget(
      ChangeNotifierProvider(
        create: (_) => AuthState.test(api: api),
        child: MaterialApp(home: ServicePlanScreen(vehicleId: 'v-1')),
      ),
    );
    await tester.pumpAndSettle();

    expect(find.text('Service plan'), findsOneWidget);
    expect(find.text('brakes'), findsOneWidget);
    expect(find.text('safety'), findsOneWidget);
    expect(find.textContaining('Due in 5000 km / 30 days'), findsOneWidget);
    expect(find.textContaining('Confidence: estimate (heuristic)'), findsOneWidget);
    expect(find.textContaining('Rationale: brakes overdue'), findsOneWidget);
    expect(find.textContaining('mileage'), findsOneWidget);
    expect(find.textContaining('professional inspection'), findsOneWidget);
    expect(find.text('Add to schedule'), findsOneWidget);
  });

  testWidgets('ServicePlanScreen hides gracefully on 404', (tester) async {
    final api = _NotFoundApi();
    await tester.pumpWidget(
      ChangeNotifierProvider(
        create: (_) => AuthState.test(api: api),
        child: MaterialApp(home: ServicePlanScreen(vehicleId: 'v-1')),
      ),
    );
    await tester.pumpAndSettle();

    expect(find.textContaining('not available'), findsOneWidget);
    expect(find.text('Add to schedule'), findsNothing);
  });

  testWidgets('ServicePlanScreen add-to-schedule posts create path', (tester) async {
    final api = _TrackingApi();
    await tester.pumpWidget(
      ChangeNotifierProvider(
        create: (_) => AuthState.test(api: api),
        child: MaterialApp(home: ServicePlanScreen(vehicleId: 'v-1')),
      ),
    );
    await tester.pumpAndSettle();

    await tester.tap(find.text('Add to schedule'));
    await tester.pumpAndSettle();

    expect(api.lastPostPath, '/vehicles/v-1/services');
    expect(api.lastPostBody?['service_type'], 'brakes');
    expect(api.lastPostBody?['status'], 'scheduled');
  });
}
