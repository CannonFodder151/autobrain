import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:provider/provider.dart';

import 'package:autobrain/core/api_client.dart';
import 'package:autobrain/core/auth_state.dart';
import 'package:autobrain/core/models.dart';
import 'package:autobrain/screens/phev/phev_dashboard_screen.dart';

class _FakeApi extends ApiClient {
  _FakeApi({this.fail = false, this.empty = false}) : super(null);
  final bool fail, empty;

  @override
  Future<dynamic> get(String path, {Map<String, String>? query}) async {
    if (fail) throw ApiException(500, 'Server unavailable');
    if (path.endsWith('/phev/metrics')) {
      return {
        'vehicle_id': 'v-1',
        'powertrain': 'PHEV',
        'period_days': 365,
        'kwh_per_100km': 18.2,
        'l_per_100km': 5.4,
        'cost_per_100km': 12.5,
        'cost_per_km': 0.125,
        'ev_cost_per_100km': 6.0,
        'fuel_cost_per_100km': 18.0,
        'total_km': 1000.0,
        'ev_km': 600.0,
        'ice_km': 400.0,
        'ev_ratio': 0.6,
        'fuel_litres': 21.6,
        'charge_kwh': 109.2,
        'fuel_cost': 36.0,
        'electricity_cost': 18.0,
        'total_cost': 54.0,
        'electricity_price_per_kwh': 0.3,
        'fuel_price_per_litre': 1.8,
        'fuel_events': 2,
        'charge_events': 3,
      };
    }
    if (path.endsWith('/phev/timeline')) {
      return {
        'vehicle_id': 'v-1',
        'events': empty
            ? []
            : [
                {
                  'id': 'e-1',
                  'event_type': 'charge',
                  'title': 'Charge 30.0 kWh',
                  'occurred_on': '2026-12-01',
                  'kwh': 30.0,
                  'amount': 9.0,
                },
                {
                  'id': 'e-2',
                  'event_type': 'fuel',
                  'title': 'Fuel fill 40.0 L',
                  'occurred_on': '2026-12-02',
                  'litres': 40.0,
                  'amount': 72.0,
                },
              ],
      };
    }
    if (path.endsWith('/phev/recommendations')) {
      return {
        'vehicle_id': 'v-1',
        'source': 'ai',
        'metrics': {
          'vehicle_id': 'v-1',
          'powertrain': 'PHEV',
          'electricity_price_per_kwh': 0.3,
          'fuel_price_per_litre': 1.8,
          'fuel_events': 2,
          'charge_events': 3,
          'total_km': 1000.0,
        },
        'recommendations': [
          {
            'type': 'mode_switch',
            'title': 'Prefer EV mode for daily commuting',
            'detail': 'Electric running costs are lower per km.',
            'priority': 'high',
            'recommended_mode': 'EV',
            'estimated_savings_per_100km': 12.0,
          },
        ],
      };
    }
    return <String, dynamic>{};
  }
}

class _FakeAuth extends AuthState {
  _FakeAuth(this._api);
  final ApiClient _api;
  @override
  ApiClient get api => _api;
}

Widget _app(ApiClient api) => ChangeNotifierProvider<AuthState>(
      create: (_) => _FakeAuth(api),
      child: const MaterialApp(home: PhevDashboardScreen(vehicleId: 'v-1')),
    );

void main() {
  test('PHEV models parse contract payloads', () {
    final m = PhevMetrics.fromJson({
      'vehicle_id': 'v-1',
      'powertrain': 'PHEV',
      'kwh_per_100km': 18.2,
      'cost_per_100km': 12.5,
      'charge_events': 3,
    });
    expect(m.kwhPer100km, 18.2);
    expect(m.costPer100km, 12.5);
    expect(m.chargeEvents, 3);
    expect(m.hasActivity, isTrue);

    final r = PhevRecommendations.fromJson({
      'vehicle_id': 'v-1',
      'source': 'ai',
      'metrics': {'vehicle_id': 'v-1', 'powertrain': 'PHEV'},
      'recommendations': [
        {
          'title': 'Use EV',
          'detail': 'Cheaper',
          'estimated_savings_per_100km': 4,
        },
      ],
    });
    expect(r.source, 'ai');
    expect(r.recommendations.single.estimatedSavingsPer100km, 4.0);
  });

  testWidgets('renders combined cost, breakdown, recs and unified timeline',
      (tester) async {
    tester.view.physicalSize = const Size(1200, 4000);
    tester.view.devicePixelRatio = 1.0;
    addTearDown(tester.view.reset);
    await tester.pumpWidget(_app(_FakeApi()));
    await tester.pumpAndSettle();

    expect(find.text('Combined running cost'), findsOneWidget);
    expect(find.text(r'Unified $/100km'), findsOneWidget);
    expect(find.text(r'$12.50'), findsOneWidget);
    expect(find.text('Assumptions & inputs'), findsOneWidget);
    expect(find.text('Mode-switch recommendations'), findsOneWidget);
    expect(find.text('Prefer EV mode for daily commuting'), findsOneWidget);
    expect(find.text('Mode: EV'), findsOneWidget);
    expect(find.text('Charge 30.0 kWh'), findsOneWidget);
    expect(find.text('Fuel fill 40.0 L'), findsOneWidget);
  });

  testWidgets('renders error state with retry', (tester) async {
    await tester.pumpWidget(_app(_FakeApi(fail: true)));
    await tester.pumpAndSettle();

    expect(find.text('Server unavailable'), findsOneWidget);
    expect(find.text('Retry'), findsOneWidget);
  });

  testWidgets('renders empty timeline hint', (tester) async {
    tester.view.physicalSize = const Size(1200, 4000);
    tester.view.devicePixelRatio = 1.0;
    addTearDown(tester.view.reset);
    await tester.pumpWidget(_app(_FakeApi(empty: true)));
    await tester.pumpAndSettle();

    expect(
        find.textContaining('No charge sessions, fuel fills'), findsOneWidget);
  });
}
