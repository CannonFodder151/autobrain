import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:shared_preferences/shared_preferences.dart';

import 'package:autobrain/core/api_client.dart';
import 'package:autobrain/core/models.dart';
import 'package:autobrain/services/fuel_prices_api.dart';

class _FakeApi extends ApiClient {
  _FakeApi() : super(null);
  Map<String, dynamic>? lastBody;
  String? deletedPath;
  @override
  Future<dynamic> get(String path, {Map<String, String>? query}) async => [];
  @override
  Future<dynamic> post(String path, [Object? body, Map<String, String>? headers]) async {
    lastBody = body as Map<String, dynamic>?;
    return {
      'id': 'w1',
      'state': lastBody!['state'],
      'station_code': lastBody!['station_code'],
      'fuel_type': lastBody!['fuel_type'],
      'direction': lastBody!['direction'],
      'threshold_pct': lastBody!['threshold_pct'],
    };
  }
  @override
  Future<dynamic> delete(String path) async {
    deletedPath = path;
    return null;
  }
}

void main() {
  SharedPreferences.setMockInitialValues({});
  test('watchlist add persists direction + threshold', () async {
    final fake = _FakeApi();
    final api = FuelPricesApi(fake);
    final w = await api.addWatch(
        state: 'NSW', stationCode: 'STN1', fuelType: 'E10',
        direction: 'down', thresholdPct: 3.0);
    expect(w.direction, 'down');
    expect(w.thresholdPct, 3.0);
    expect(fake.lastBody!['direction'], 'down');
  });

  test('removeWatch hits watchlist path', () async {
    final fake = _FakeApi();
    final api = FuelPricesApi(fake);
    await api.removeWatch('w42');
    expect(fake.deletedPath, '/fuel-prices/watchlist/w42');
  });

  test('FuelPriceWatchlist json roundtrip', () {
    final w = FuelPriceWatchlist.fromJson({
      'id': 'x', 'state': 'VIC', 'station_code': 'S2', 'fuel_type': 'U91',
      'direction': 'both', 'threshold_pct': 5.0,
    });
    expect(w.state, 'VIC');
    expect(w.fuelType, 'U91');
  });
}
