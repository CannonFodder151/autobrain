// Widget tests for the Ownership Insights report (AUT-405 Phase 1).
//
// The screen fetches GET /vehicles/{id}/insights-pack and offers a PDF export
// via GET .../export?format=pdf. These tests inject a fake ApiClient so they
// never hit the network and assert the populated report, the
// insufficient-history state and the sample marker.

import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:provider/provider.dart';

import 'package:autobrain/core/api_client.dart';
import 'package:autobrain/core/auth_state.dart';
import 'package:autobrain/core/models.dart';
import 'package:autobrain/screens/insights/insights_pack_screen.dart';

class _FakeApi extends ApiClient {
  _FakeApi() : super('fake-test-token');

  @override
  Future<Map<String, dynamic>> insightsPack(String vehicleId) async {
    return {
      'vehicle_id': vehicleId,
      'sample': false,
      'disclaimer': 'Indicative estimate only, not financial advice.',
      'readiness': {
        'score': 72,
        'band': 'good',
        'confidence': 'recorded',
        'heuristic_label': 'Service records complete',
      },
      'factors': [
        {
          'label': 'Service records',
          'impact': 'positive',
          'explanation': 'Last service 1,200 km ago.',
        },
        {
          'label': 'Fuel logs',
          'impact': 'neutral',
          'explanation': 'Consistent fuel economy.',
        },
      ],
      'valuation': {
        'estimated_value': 18500,
        'low': 16000,
        'high': 21000,
        'label': 'Estimate',
        'drivers': ['service history', 'clean logbook'],
        'market_freshness': 'fresh',
      },
      'trend': {
        'enough_history': true,
        'snapshots': [
          {'date': '2026-01-01', 'value': 18000},
          {'date': '2026-02-01', 'value': 18500},
        ],
      },
      'tco': {
        'total': 24000,
        'monthly_spend': 850,
        'monthly': [
          {'month': '2026-01', 'total': 900},
        ],
        'forecast': {
          'next_12_months': 3600,
          'basis': 'last 12 months',
          'heuristic_label': 'estimate',
          'label': 'Forecast',
        },
        'insights': ['Insurance cost rising'],
        'label': 'Forecast',
      },
    };
  }
}

class _EmptyApi extends ApiClient {
  _EmptyApi() : super('fake-test-token');

  @override
  Future<Map<String, dynamic>> insightsPack(String vehicleId) async => {
        'vehicle_id': vehicleId,
        'sample': true,
        'insufficient_history': true,
        'disclaimer': 'Indicative estimate only, not financial advice.',
        'readiness': {'score': 0, 'band': '—', 'confidence': '—'},
        'factors': const [],
        'valuation': <String, dynamic>{},
        'trend': {'enough_history': false, 'snapshots': const []},
        'tco': {
          'forecast': {'label': 'Forecast'},
        },
      };

  @override
  Future<List<int>> export(String path) async => <int>[1, 2, 3];
}

void main() {
  testWidgets('InsightsPackScreen renders populated report + PDF button',
      (WidgetTester tester) async {
    final api = _FakeApi();
    await tester.pumpWidget(
      ChangeNotifierProvider(
        create: (_) => AuthState.test(api: api),
        child: MaterialApp(
          home: InsightsPackScreen(vehicleId: 'v-1'),
        ),
      ),
    );
    await tester.pumpAndSettle();

    expect(find.text('Ownership Insights'), findsOneWidget);
    expect(find.text('Readiness score'), findsOneWidget);
    expect(find.text('Service records (positive)'), findsOneWidget);
    expect(find.text('Fuel logs (neutral)'), findsOneWidget);
    expect(find.textContaining('\$16000'), findsOneWidget);
    expect(find.text('Estimate'), findsOneWidget);
    expect(find.textContaining('Valuation trend'), findsOneWidget);
    expect(find.textContaining('2026-02-01'), findsOneWidget);
    expect(find.textContaining('Total cost of ownership'), findsOneWidget);
    expect(find.textContaining('12-month forecast'), findsOneWidget);
    expect(find.textContaining('Insurance cost rising'), findsOneWidget);
    expect(find.text('Download PDF report'), findsOneWidget);
    expect(find.textContaining('Indicative estimate only'), findsOneWidget);
    expect(find.text('Sample data — not real records'), findsNothing);
  });

  testWidgets('InsightsPackScreen shows sample marker and insufficient history',
      (WidgetTester tester) async {
    final api = _EmptyApi();
    await tester.pumpWidget(
      ChangeNotifierProvider(
        create: (_) => AuthState.test(api: api),
        child: MaterialApp(
          home: InsightsPackScreen(vehicleId: 'v-1'),
        ),
      ),
    );
    await tester.pumpAndSettle();

    expect(find.text('Sample data — not real records'), findsOneWidget);
    expect(find.textContaining('Not enough history yet'), findsOneWidget);
    expect(find.text('Download PDF report'), findsOneWidget);
  });

  testWidgets('InsightsPackScreen renders valuation drivers', (tester) async {
    final api = _FakeApi();
    await tester.pumpWidget(
      ChangeNotifierProvider(
        create: (_) => AuthState.test(api: api),
        child: MaterialApp(home: InsightsPackScreen(vehicleId: 'v-1')),
      ),
    );
    await tester.pumpAndSettle();

    expect(find.text('service history'), findsOneWidget);
    expect(find.text('clean logbook'), findsOneWidget);
  });

  testWidgets('InsightsPackScreen PDF button hits the export endpoint',
      (tester) async {
    final api = _ExportTrackingApi();
    await tester.pumpWidget(
      ChangeNotifierProvider(
        create: (_) => AuthState.test(api: api),
        child: MaterialApp(home: InsightsPackScreen(vehicleId: 'v-1')),
      ),
    );
    await tester.pumpAndSettle();

    await tester.ensureVisible(find.text('Download PDF report'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Download PDF report'));
    await tester.pumpAndSettle();

    expect(api.lastExportPath,
        '/vehicles/v-1/insights-pack/export?format=pdf');
  });

  testWidgets('InsightsPackScreen hides gracefully on 404', (tester) async {
    final api = _NotFoundApi();
    await tester.pumpWidget(
      ChangeNotifierProvider(
        create: (_) => AuthState.test(api: api),
        child: MaterialApp(home: InsightsPackScreen(vehicleId: 'v-1')),
      ),
    );
    await tester.pumpAndSettle();

    expect(find.textContaining('Insights are not available'), findsOneWidget);
    expect(find.text('Download PDF report'), findsNothing);
    expect(find.byType(SnackBar), findsNothing);
  });

  testWidgets('InsightsPackScreen hides gracefully on 403', (tester) async {
    final api = _ForbiddenApi();
    await tester.pumpWidget(
      ChangeNotifierProvider(
        create: (_) => AuthState.test(api: api),
        child: MaterialApp(home: InsightsPackScreen(vehicleId: 'v-1')),
      ),
    );
    await tester.pumpAndSettle();

    expect(find.textContaining('Insights are not available'), findsOneWidget);
    expect(find.text('Download PDF report'), findsNothing);
  });
}

class _ExportTrackingApi extends ApiClient {
  _ExportTrackingApi() : super('fake-test-token');
  String? lastExportPath;

  @override
  Future<Map<String, dynamic>> insightsPack(String vehicleId) async => {
        'vehicle_id': vehicleId,
        'sample': false,
        'disclaimer': 'Indicative estimate only, not financial advice.',
        'readiness': {'score': 72, 'band': 'good', 'confidence': 'recorded'},
        'factors': const [],
        'valuation': <String, dynamic>{},
        'trend': {'enough_history': false, 'snapshots': const []},
        'tco': {'forecast': {'label': 'Forecast'}},
      };

  @override
  Future<List<int>> export(String path) async {
    lastExportPath = path;
    return <int>[1, 2, 3];
  }
}

class _NotFoundApi extends ApiClient {
  _NotFoundApi() : super('fake-test-token');

  @override
  Future<Map<String, dynamic>> insightsPack(String vehicleId) async {
    throw ApiException(404, 'Not found');
  }
}

class _ForbiddenApi extends ApiClient {
  _ForbiddenApi() : super('fake-test-token');

  @override
  Future<Map<String, dynamic>> insightsPack(String vehicleId) async {
    throw ApiException(403, 'Forbidden');
  }
}