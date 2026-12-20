import 'dart:async';
import 'dart:convert';

import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:shared_preferences/shared_preferences.dart';

import 'package:autobrain/screens/obd/obd_live_screen.dart';
import 'package:autobrain/services/obd/obd_live.dart';
import 'package:autobrain/services/obd/obd_live_controller.dart';

void main() {
  final t0 = DateTime.utc(2026, 12, 20, 10, 0, 0);

  Future<void> setLargeSurface(WidgetTester tester) async {
    tester.view.physicalSize = const Size(1000, 1800);
    tester.view.devicePixelRatio = 1.0;
    addTearDown(tester.view.resetPhysicalSize);
    addTearDown(tester.view.resetDevicePixelRatio);
  }

  Future<ObdLiveController> pumpScreen(
    WidgetTester tester, {
    ObdLiveController? controller,
    StreamController<String>? stream,
    Future<ObdDiagnosticsSnapshot> Function(String)? diagnostics,
  }) async {
    await setLargeSurface(tester);
    SharedPreferences.setMockInitialValues({});
    final c = controller ??
        ObdLiveController(
          vehicleId: 'v1',
          bleId: 'dev',
          streamFactory: (_) => stream!.stream,
          diagnosticsLoader: diagnostics ??
              (_) async => ObdDiagnosticsSnapshot.parse(
                    readinessJson: '{"mil":false,"dtc_count":0,"ready":true}',
                    mode6Json: '[]',
                  ),
          locationProvider: () async => null,
          exportSaver: (_, __) async {},
          now: () => t0,
        );
    await tester.pumpWidget(
        MaterialApp(home: ObdLiveScreen(vehicleId: 'v1', controller: c)));
    await tester.pumpAndSettle();
    return c;
  }

  testWidgets('live dashboard streams gauges, records and exports',
      (tester) async {
    final stream = StreamController<String>();
    final saved = <String, List<int>>{};
    final c = ObdLiveController(
      vehicleId: 'v1',
      bleId: 'dev',
      streamFactory: (_) => stream.stream,
      diagnosticsLoader: (_) async => const ObdDiagnosticsSnapshot(),
      locationProvider: () async => null,
      exportSaver: (name, bytes) async => saved[name] = bytes,
      now: () => t0,
    );
    await pumpScreen(tester, controller: c);

    expect(find.text('Live data'), findsOneWidget);
    expect(find.text('Live stream connected'), findsOneWidget);
    expect(find.byKey(const Key('gauge-rpm')), findsOneWidget);
    expect(find.byKey(const Key('gauge-speed')), findsOneWidget);
    expect(find.text('Waiting for live samples…'), findsOneWidget);
    expect(find.byKey(const Key('export-csv')), findsOneWidget);

    stream.add('{"rpm":826,"speed":75,"coolant":44,"load":50,"maf":12.34,'
        '"throttle":50,"iat":25}');
    await tester.pump();
    await tester.pump();
    expect(find.text('826'), findsWidgets);
    expect(find.byKey(const Key('live-graph')), findsOneWidget);
    expect(find.text('Last sample: 1 sample'), findsOneWidget);

    await tester.tap(find.byKey(const Key('record-toggle')));
    await tester.pump();
    expect(find.textContaining('Recording'), findsOneWidget);
    stream.add('{"rpm":2000,"speed":80,"coolant":45,"load":40,"maf":10.5,'
        '"throttle":30,"iat":26}');
    await tester.pump();
    await tester.pump();
    expect(find.byKey(const Key('live-graph')), findsOneWidget);

    expect(c.recorder.sampleCount, 1);
    expect(c.recording, isTrue);
    await tester.tap(find.byKey(const Key('record-toggle')));
    await tester.pump();
    expect(c.recording, isFalse);
    expect(find.textContaining('Recorded 1 sample'), findsOneWidget);

    await tester.tap(find.byKey(const Key('export-csv')));
    await tester.pump();
    expect(saved.keys.single, startsWith('obd-session-'));
    expect(saved.keys.single, endsWith('.csv'));
    expect(utf8.decode(saved.values.single), contains('timestamp_utc'));
    expect(find.textContaining('Exported'), findsOneWidget);

    await tester.tap(find.byKey(const Key('export-kml')));
    await tester.pump();
    expect(saved.keys.length, 2);
    expect(saved.keys.last, endsWith('.kml'));
    expect(utf8.decode(saved.values.last), contains('<kml'));

    await tester.tap(find.byKey(const Key('live-toggle')));
    await tester.pump();
    expect(find.text('Live stream stopped'), findsOneWidget);
    unawaited(stream.close());
    c.dispose();
  });

  testWidgets('GPS opt-in defaults off, shows indicator, redacts exports',
      (tester) async {
    final stream = StreamController<String>();
    var locCalls = 0;
    final saved = <String, List<int>>{};
    final c = ObdLiveController(
      vehicleId: 'v1',
      bleId: 'dev',
      streamFactory: (_) => stream.stream,
      diagnosticsLoader: (_) async => const ObdDiagnosticsSnapshot(),
      locationProvider: () async {
        locCalls++;
        return {'latitude': -33.8, 'longitude': 151.2};
      },
      exportSaver: (name, bytes) async => saved[name] = bytes,
      now: () => t0,
    );
    await pumpScreen(tester, controller: c);
    expect(find.text('Record GPS location'), findsOneWidget);
    expect(find.textContaining('Off by default'), findsOneWidget);
    expect(c.recordLocation, isFalse);

    await tester.tap(find.byKey(const Key('record-toggle')));
    await tester.pump();
    expect(find.byKey(const Key('gps-recording-indicator')), findsNothing);
    expect(locCalls, 0);

    await tester.tap(find.byKey(const Key('gps-opt-in')));
    await tester.pump();
    await tester.pump();
    expect(c.recordLocation, isTrue);
    expect(c.latitude, -33.8);
    expect(find.byKey(const Key('gps-recording-indicator')), findsOneWidget);
    expect(find.text('GPS recording active'), findsOneWidget);

    stream.add('{"rpm":900,"speed":10}');
    await tester.pump();
    await tester.pump();
    expect(c.recorder.samples.single.hasGps, isTrue);

    await tester.tap(find.byKey(const Key('record-toggle')));
    await tester.pump();
    expect(find.byKey(const Key('gps-recording-indicator')), findsNothing);

    await tester.tap(find.byKey(const Key('export-csv')));
    await tester.pump();
    final csv = utf8.decode(saved.values.single);
    expect(csv, isNot(contains('latitude')));
    expect(csv, isNot(contains('-33.8')));
    expect(csv, isNot(contains('151.2')));

    await tester.ensureVisible(find.byKey(const Key('export-location-toggle')));
    await tester.tap(find.byKey(const Key('export-location-toggle')));
    await tester.pump();
    expect(c.exportLocation, isTrue);
    await tester.tap(find.byKey(const Key('export-kml')));
    await tester.pump();
    expect(utf8.decode(saved.values.last), contains('<LineString>'));

    unawaited(stream.close());
    c.dispose();
  });

  testWidgets('customize sheet toggles dashboard gauges and persists',
      (tester) async {
    final stream = StreamController<String>();
    final c = ObdLiveController(
      vehicleId: 'v1',
      bleId: 'dev',
      streamFactory: (_) => stream.stream,
      diagnosticsLoader: (_) async => const ObdDiagnosticsSnapshot(),
      locationProvider: () async => null,
      now: () => t0,
    );
    await pumpScreen(tester, controller: c);
    expect(find.byKey(const Key('gauge-iat')), findsNothing);

    await tester.tap(find.text('Customize').first);
    await tester.pumpAndSettle();
    expect(find.text('Dashboard widgets'), findsOneWidget);
    await tester.tap(find.byKey(const Key('metric-iat')));
    await tester.pumpAndSettle();
    expect(c.config.contains(ObdPid.iat), isTrue);
    await tester.tap(find.text('Done'));
    await tester.pumpAndSettle();
    expect(find.byKey(const Key('gauge-iat')), findsOneWidget);

    final prefs = await SharedPreferences.getInstance();
    expect(prefs.getString(c.configKey), contains('iat'));
    unawaited(stream.close());
    c.dispose();
  });

  testWidgets('freeze, readiness and Mode 6 tabs render diagnostics',
      (tester) async {
    final stream = StreamController<String>();
    await pumpScreen(tester, stream: stream, diagnostics: (_) async {
      return ObdDiagnosticsSnapshot.parse(
        freezeJson: '{"valid":true,"dtc":"P0301","rpm":1500,"speed":60,'
            '"coolant":90,"load":40,"maf":8.5,"throttle":20,"iat":30}',
        readinessJson: '{"mil":false,"dtc_count":0,"ready":true,'
            '"continuous":{"misfire":"complete","fuel_system":"complete",'
            '"components":"incomplete"},'
            '"non_continuous":{"egr":"complete","evap":"unsupported"}}',
        mode6Json: '[{"mid":1,"tid":10,"value":1234,"raw":"04D2"}]',
      );
    });
    // Controller owned by screen; stream is unused but close below.

    await tester.tap(find.text('Freeze'));
    await tester.pumpAndSettle();
    expect(find.text('P0301'), findsOneWidget);
    expect(find.text('1500 rpm'), findsOneWidget);

    await tester.tap(find.text('Readiness'));
    await tester.pumpAndSettle();
    expect(find.text('Not smog ready'), findsOneWidget);
    expect(find.text('MIL OFF'), findsOneWidget);
    expect(find.text('Stored codes: 0'), findsOneWidget);
    expect(find.text('Monitors incomplete: 1'), findsOneWidget);
    expect(find.text('Complete'), findsWidgets);
    expect(find.text('Incomplete'), findsOneWidget);
    expect(find.text('Unsupported'), findsOneWidget);

    await tester.tap(find.text('Mode 6'));
    await tester.pumpAndSettle();
    expect(find.text('MID 01 · TID 0A'), findsOneWidget);
    expect(find.text('Value 1234 · Raw 04D2'), findsOneWidget);
    unawaited(stream.close());
  });

  testWidgets('empty diagnostics show empty states', (tester) async {
    final stream = StreamController<String>();
    await pumpScreen(tester,
        stream: stream,
        diagnostics: (_) async => const ObdDiagnosticsSnapshot());
    await tester.tap(find.text('Freeze'));
    await tester.pumpAndSettle();
    expect(find.text('No freeze frame stored'), findsOneWidget);
    await tester.tap(find.text('Readiness'));
    await tester.pumpAndSettle();
    expect(find.text('No readiness data'), findsOneWidget);
    await tester.tap(find.text('Mode 6'));
    await tester.pumpAndSettle();
    expect(find.text('No Mode 6 test results'), findsOneWidget);
    unawaited(stream.close());
  });

  testWidgets('diagnostics error shows banner and retry recovers',
      (tester) async {
    final stream = StreamController<String>();
    var fail = true;
    final c = ObdLiveController(
      vehicleId: 'v1',
      bleId: 'dev',
      streamFactory: (_) => stream.stream,
      diagnosticsLoader: (_) async {
        if (fail) throw Exception('bluetooth off');
        return ObdDiagnosticsSnapshot.parse(
            readinessJson: '{"mil":false,"dtc_count":0,"ready":true}');
      },
      now: () => t0,
    );
    await pumpScreen(tester, controller: c);
    await tester.tap(find.text('Readiness'));
    await tester.pumpAndSettle();
    expect(find.textContaining('bluetooth off'), findsOneWidget);
    fail = false;
    await tester.tap(find.text('Retry'));
    await tester.pumpAndSettle();
    expect(find.text('Smog ready'), findsOneWidget);
    unawaited(stream.close());
    c.dispose();
  });

  testWidgets('no paired adaptor shows pairing hint and error', (tester) async {
    await setLargeSurface(tester);
    SharedPreferences.setMockInitialValues({});
    await tester.pumpWidget(
      const MaterialApp(home: ObdLiveScreen(vehicleId: 'v1')),
    );
    await tester.pumpAndSettle();
    expect(find.textContaining('No adaptor paired'), findsOneWidget);
    expect(find.textContaining('Pair an adaptor'), findsOneWidget);

    await tester.tap(find.byKey(const Key('live-toggle')));
    await tester.pump();
    expect(find.textContaining('Pair an adaptor'), findsOneWidget);
  });

  testWidgets('gauge and graph widgets handle empty, single and multi samples',
      (tester) async {
    await tester.pumpWidget(const MaterialApp(
      home: Scaffold(
        body: Column(
          children: [
            ObdGaugeCard(metric: ObdPid.rpm, value: null),
            ObdGaugeCard(metric: ObdPid.maf, value: 12.34),
            SizedBox(
                height: 180,
                child: ObdLiveGraph(metric: ObdPid.rpm, samples: [])),
          ],
        ),
      ),
    ));
    expect(find.text('--'), findsOneWidget);
    expect(find.text('12.34'), findsOneWidget);
    expect(find.byType(ObdLiveGraph), findsOneWidget);

    final one = LivePidSample(
      timestamp: t0,
      rpm: 1000,
      speed: 0,
      coolant: 0,
      load: 0,
      maf: 0,
      throttle: 0,
      iat: 0,
    );
    final two = LivePidSample(
      timestamp: t0.add(const Duration(seconds: 2)),
      rpm: 2000,
      speed: 0,
      coolant: 0,
      load: 0,
      maf: 0,
      throttle: 0,
      iat: 0,
    );
    await tester.pumpWidget(MaterialApp(
      home: Scaffold(
        body: Column(
          children: [
            SizedBox(
                height: 180,
                child: ObdLiveGraph(metric: ObdPid.rpm, samples: [one])),
            SizedBox(
                height: 180,
                child: ObdLiveGraph(metric: ObdPid.rpm, samples: [one, two])),
          ],
        ),
      ),
    ));
    expect(tester.takeException(), isNull);
  });
}
