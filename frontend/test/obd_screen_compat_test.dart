// AUT-1586 / AUT-1585: OBD compatibility UX.
// - supported-adapter + supported-vehicle guidance near the adaptor card
// - explicit empty state when no AutoBrain dongle is found
// - clear no-OBD-data status for unsupported vehicles (no ghost DTC)

import 'package:flutter/material.dart';
import 'package:flutter_secure_storage/test/test_flutter_secure_storage_platform.dart';
import 'package:flutter_secure_storage_platform_interface/flutter_secure_storage_platform_interface.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:provider/provider.dart';
import 'package:shared_preferences/shared_preferences.dart';

import 'package:autobrain/core/api_client.dart';
import 'package:autobrain/core/auth_state.dart';
import 'package:autobrain/screens/obd/obd_screen.dart';
import 'package:autobrain/services/dongle/dongle_ble.dart';

class _FakeApi extends ApiClient {
  _FakeApi() : super(null);

  final List<String> posts = [];

  @override
  Future<dynamic> get(String path, {Map<String, String>? query}) async {
    if (path.endsWith('/obd/settings')) {
      return {'enabled': true, 'auto_connect': false};
    }
    if (path.endsWith('/obd/codes')) return const [];
    if (path == '/devices' || path == '/vehicles') return const [];
    if (path.startsWith('/vehicles/')) return {'id': 'v1', 'vin': null};
    return null;
  }

  @override
  Future<dynamic> post(String path,
      [Object? body, Map<String, String>? headers]) async {
    posts.add(path);
    return null;
  }

  @override
  Future<dynamic> patch(String path, [Object? body]) async => null;

  @override
  Future<dynamic> delete(String path) async => null;
}

class _FakeAuthState extends AuthState {
  _FakeAuthState(this._api);
  final ApiClient _api;
  @override
  ApiClient get api => _api;
}

Future<_FakeApi> _pump(WidgetTester tester, {String? bleId}) async {
  final api = _FakeApi();
  SharedPreferences.setMockInitialValues({
    if (bleId != null) 'dongle_ble_id': bleId,
  });
  FlutterSecureStoragePlatform.instance = TestFlutterSecureStoragePlatform({});
  tester.view.physicalSize = const Size(800, 2400);
  tester.view.devicePixelRatio = 1.0;
  addTearDown(tester.view.resetPhysicalSize);
  addTearDown(tester.view.resetDevicePixelRatio);
  await tester.pumpWidget(
    ChangeNotifierProvider<AuthState>(
      create: (_) => _FakeAuthState(api),
      child: const MaterialApp(home: ObdScreen(vehicleId: 'v1')),
    ),
  );
  await tester.pumpAndSettle();
  return api;
}

void main() {
  setUp(() => TestWidgetsFlutterBinding.ensureInitialized());

  tearDown(() {
    DongleBle.scanOverride = null;
    DongleBle.syncOverride = null;
  });

  testWidgets('shows supported-adapter and supported-vehicle guidance',
      (tester) async {
    await _pump(tester);

    expect(find.text('Only the AutoBrain OBD2 ESP32 adaptor is supported'),
        findsOneWidget);
    expect(find.textContaining('ELM327, OBDLink and KiWi BLE adapters'),
        findsWidgets);
    expect(
        find.textContaining('ELM327, OBDLink and KiWi BLE adapters cannot '
            'be paired.'),
        findsOneWidget);
    expect(find.textContaining('2008+ CAN 11-bit'), findsOneWidget);
    expect(
        find.textContaining('Pre-2008 non-CAN and 29-bit CAN'), findsOneWidget);
  });

  testWidgets('empty scan shows clear no-supported-adaptor dialog',
      (tester) async {
    DongleBle.scanOverride = () async => const [];
    await _pump(tester);

    await tester.tap(find.text('Pair & sync'));
    await tester.pumpAndSettle();

    expect(find.text('No supported adaptor found'), findsOneWidget);
    expect(find.textContaining('No AutoBrain OBD2 ESP32 adaptor was found'),
        findsOneWidget);
    expect(find.textContaining('powered on (ignition on)'), findsWidgets);
    expect(find.textContaining('within range'), findsWidgets);
    expect(find.textContaining('ELM327, OBDLink and KiWi BLE adapters'),
        findsWidgets);

    await tester.tap(find.text('OK'));
    await tester.pumpAndSettle();
    expect(
        find.textContaining('No supported AutoBrain adaptor found',
            skipOffstage: false),
        findsOneWidget);
  });

  testWidgets('not-found exception from scan also shows the empty state',
      (tester) async {
    DongleBle.scanOverride = () async =>
        throw DongleBleNotFoundException('No AutoBrain-Tripper dongle found.');
    await _pump(tester);

    await tester.tap(find.text('Pair & sync'));
    await tester.pumpAndSettle();

    expect(find.text('No supported adaptor found'), findsOneWidget);
    expect(find.textContaining('No AutoBrain OBD2 ESP32 adaptor was found'),
        findsOneWidget);
  });

  testWidgets(
      'synced dongle with no OBD data shows unsupported-vehicle status, '
      'no ghost DTC, manual VIN + fault codes still usable', (tester) async {
    DongleBle.syncOverride = (_) async => DongleSyncResult();
    final api = await _pump(tester, bleId: 'AA:BB:CC:DD:EE:FF');

    await tester.tap(find.text('Connect & sync now'));
    await tester.pumpAndSettle();

    final noData = find.textContaining(
        'No OBD data — this vehicle may use an unsupported protocol '
        '(pre-2008 non-CAN or 29-bit CAN)',
        skipOffstage: false);
    expect(noData, findsOneWidget);
    expect(api.posts, isEmpty);
    expect(find.text('Set VIN', skipOffstage: false), findsOneWidget);
    expect(find.text('Add code', skipOffstage: false), findsOneWidget);
  });
}
