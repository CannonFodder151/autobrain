import 'dart:async';
import 'dart:convert';

import 'package:flutter_test/flutter_test.dart';
import 'package:shared_preferences/shared_preferences.dart';

import 'package:autobrain/services/dongle/dongle_ble.dart';
import 'package:autobrain/services/obd/obd_live.dart';
import 'package:autobrain/services/obd/obd_live_controller.dart';

void main() {
  final t0 = DateTime.utc(2026, 12, 20, 10, 0, 0);

  LivePidSample sample({
    DateTime? ts,
    double rpm = 826,
    double speed = 75,
    double coolant = 44,
    double load = 50,
    double maf = 12.34,
    double throttle = 50,
    double iat = 25,
  }) =>
      LivePidSample(
        timestamp: ts ?? t0,
        rpm: rpm,
        speed: speed,
        coolant: coolant,
        load: load,
        maf: maf,
        throttle: throttle,
        iat: iat,
      );

  group('LivePidSample.tryParse', () {
    test('parses firmware JSON exactly', () {
      final s = LivePidSample.tryParse(
        '{"rpm":826,"speed":75,"coolant":44,"load":50,"maf":12.34,'
        '"throttle":50,"iat":25}',
        timestamp: t0,
      )!;
      expect(s.rpm, 826);
      expect(s.speed, 75);
      expect(s.coolant, 44);
      expect(s.load, 50);
      expect(s.maf, 12.34);
      expect(s.throttle, 50);
      expect(s.iat, 25);
      expect(s.timestamp, t0);
      expect(s.toJson()['maf'], 12.34);
    });

    test('coerces numeric strings? no, missing fields default to zero', () {
      final s =
          LivePidSample.tryParse('{"rpm":1000,"extra":1}', timestamp: t0)!;
      expect(s.rpm, 1000);
      expect(s.speed, 0);
      expect(s.maf, 0);
    });

    test('rejects malformed, non-object and unknown-key payloads', () {
      expect(LivePidSample.tryParse('not json'), isNull);
      expect(LivePidSample.tryParse('[1,2]'), isNull);
      expect(LivePidSample.tryParse('{}'), isNull);
      expect(LivePidSample.tryParse('{"foo":1}'), isNull);
    });

    test('trims surrounding whitespace/newlines', () {
      final s = LivePidSample.tryParse('  {"rpm":900}\n', timestamp: t0);
      expect(s!.rpm, 900);
    });
  });

  group('ObdPid metrics', () {
    test('valueOf reads each field', () {
      final s = sample();
      expect(ObdPid.rpm.valueOf(s), 826);
      expect(ObdPid.speed.valueOf(s), 75);
      expect(ObdPid.coolant.valueOf(s), 44);
      expect(ObdPid.load.valueOf(s), 50);
      expect(ObdPid.maf.valueOf(s), 12.34);
      expect(ObdPid.throttle.valueOf(s), 50);
      expect(ObdPid.iat.valueOf(s), 25);
    });

    test('fraction clamps to 0..1', () {
      expect(ObdPid.rpm.fraction(-10), 0);
      expect(ObdPid.rpm.fraction(4000), 0.5);
      expect(ObdPid.rpm.fraction(99999), 1);
      expect(ObdPid.coolant.fraction(-40), 0);
      expect(ObdPid.coolant.fraction(130), 1);
    });

    test('display formats units sensibly', () {
      expect(ObdPid.rpm.display(826.4), '826');
      expect(ObdPid.speed.display(75), '75.0');
      expect(ObdPid.maf.display(12.345), '12.35');
      expect(ObdPid.coolant.display(44.6), '45');
      expect(ObdPid.iat.display(25.2), '25');
      expect(ObdPid.load.display(50), '50.0');
      expect(ObdPid.throttle.display(50), '50.0');
    });

    test('byKey resolves known keys and ignores unknown', () {
      expect(ObdPid.byKey('rpm'), ObdPid.rpm);
      expect(ObdPid.byKey('iat'), ObdPid.iat);
      expect(ObdPid.byKey('nope'), isNull);
      expect(ObdPid.byKey(''), isNull);
    });
  });

  group('ObdDashboardConfig', () {
    test('defaults contain four gauges', () {
      expect(ObdDashboardConfig.defaults.metrics, [
        ObdPid.rpm,
        ObdPid.speed,
        ObdPid.coolant,
        ObdPid.load,
      ]);
      expect(ObdDashboardConfig.defaults.contains(ObdPid.rpm), isTrue);
      expect(ObdDashboardConfig.defaults.contains(ObdPid.iat), isFalse);
    });

    test('toggle adds and removes, never empties', () {
      var c = ObdDashboardConfig.defaults.toggle(ObdPid.iat);
      expect(c.contains(ObdPid.iat), isTrue);
      c = c.toggle(ObdPid.iat);
      expect(c.contains(ObdPid.iat), isFalse);
      const only = ObdDashboardConfig([ObdPid.rpm]);
      expect(only.toggle(ObdPid.rpm).metrics, [ObdPid.rpm]);
    });

    test('JSON round trip, dedupe, unknown and bad input fallback', () {
      const c = ObdDashboardConfig([ObdPid.maf, ObdPid.throttle]);
      expect(c.toJson(), ['maf', 'throttle']);
      expect(ObdDashboardConfig.fromJson(c.toJson()).metrics, c.metrics);
      expect(
        ObdDashboardConfig.fromJson(['rpm', 'rpm', 'bogus', 'speed']).metrics,
        [ObdPid.rpm, ObdPid.speed],
      );
      expect(ObdDashboardConfig.fromJson('nope').metrics,
          ObdDashboardConfig.defaults.metrics);
      expect(ObdDashboardConfig.fromJson([]).metrics,
          ObdDashboardConfig.defaults.metrics);
      expect(ObdDashboardConfig.fromJson(null).metrics,
          ObdDashboardConfig.defaults.metrics);
    });
  });

  group('FreezeFrame.tryParse', () {
    test('parses valid freeze JSON and reads every PID', () {
      final f = FreezeFrame.tryParse(
        '{"valid":true,"dtc":"p0301","rpm":1500,"speed":60,"coolant":90,'
        '"load":40,"maf":8.5,"throttle":20,"iat":30}',
      )!;
      expect(f.valid, isTrue);
      expect(f.dtc, 'P0301');
      expect(f.rpm, 1500);
      expect(f.speed, 60);
      expect(f.coolant, 90);
      expect(f.load, 40);
      expect(f.maf, 8.5);
      expect(f.throttle, 20);
      expect(f.iat, 30);
      expect(f.valueOf(ObdPid.rpm), 1500);
      expect(f.valueOf(ObdPid.speed), 60);
      expect(f.valueOf(ObdPid.coolant), 90);
      expect(f.valueOf(ObdPid.load), 40);
      expect(f.valueOf(ObdPid.maf), 8.5);
      expect(f.valueOf(ObdPid.throttle), 20);
      expect(f.valueOf(ObdPid.iat), 30);
    });

    test('infers validity when valid flag absent; respects false', () {
      expect(FreezeFrame.tryParse('{"dtc":"P0420"}')!.valid, isTrue);
      expect(FreezeFrame.tryParse('{"rpm":1}')!.valid, isTrue);
      expect(FreezeFrame.tryParse('{}')!.valid, isFalse);
      expect(FreezeFrame.tryParse('{"valid":false}')!.valid, isFalse);
    });

    test('rejects malformed JSON and non-objects', () {
      expect(FreezeFrame.tryParse(''), isNull);
      expect(FreezeFrame.tryParse('oops'), isNull);
      expect(FreezeFrame.tryParse('[]'), isNull);
    });
  });

  group('ReadinessMonitors.tryParse', () {
    const json = '{"mil":false,"dtc_count":0,"ready":true,'
        '"continuous":{"misfire":"complete","fuel_system":"complete",'
        '"components":"complete"},'
        '"non_continuous":{"egr":"complete","o2_sensor":"incomplete",'
        '"evap":"unsupported"}}';

    test('parses monitors, computes smogReady', () {
      final r = ReadinessMonitors.tryParse(json)!;
      expect(r.mil, isFalse);
      expect(r.dtcCount, 0);
      expect(r.ready, isTrue);
      expect(r.continuous['misfire'], 'complete');
      expect(r.nonContinuous['evap'], 'unsupported');
      expect(r.incompleteCount, 1);
      expect(r.smogReady, isFalse);
    });

    test('MIL, stored codes or incomplete monitors block smogReady', () {
      final mil = ReadinessMonitors.tryParse(
          '{"mil":true,"dtc_count":0,"ready":true}')!;
      expect(mil.smogReady, isFalse);
      final codes = ReadinessMonitors.tryParse(
          '{"mil":false,"dtc_count":2,"ready":true}')!;
      expect(codes.smogReady, isFalse);
      final notReady = ReadinessMonitors.tryParse(
          '{"mil":false,"dtc_count":0,"ready":false}')!;
      expect(notReady.smogReady, isFalse);
    });

    test('tolerates missing maps, lowercases statuses, defaults bools', () {
      final r = ReadinessMonitors.tryParse(
          '{"continuous":{"misfire":"COMPLETE"},"non_continuous":"bad"}')!;
      expect(r.mil, isFalse);
      expect(r.dtcCount, 0);
      expect(r.ready, isFalse);
      expect(r.continuous, {'misfire': 'complete'});
      expect(r.nonContinuous, isEmpty);
    });

    test('rejects unrelated/malformed JSON', () {
      expect(ReadinessMonitors.tryParse('{"foo":1}'), isNull);
      expect(ReadinessMonitors.tryParse('not-json'), isNull);
      expect(ReadinessMonitors.tryParse('[]'), isNull);
    });
  });

  group('Mode6Test', () {
    test('parses list with hex helpers', () {
      final list = Mode6Test.parseList(
        '[{"mid":1,"tid":10,"value":1234,"raw":"04d2"},'
        '{"mid":33,"tid":2,"value":5,"raw":""}]',
      );
      expect(list, hasLength(2));
      expect(list[0].mid, 1);
      expect(list[0].tid, 10);
      expect(list[0].value, 1234);
      expect(list[0].raw, '04D2');
      expect(list[0].midHex, '01');
      expect(list[0].tidHex, '0A');
      expect(list[1].midHex, '21');
    });

    test('skips non-map/non-test rows and handles malformed', () {
      expect(
        Mode6Test.parseList('[1,"x",{"foo":1},{"mid":2,"tid":3}]'),
        hasLength(1),
      );
      expect(Mode6Test.parseList('bad'), isEmpty);
      expect(Mode6Test.parseList('{}'), isEmpty);
    });
  });

  group('ObdDiagnosticsSnapshot.parse', () {
    test('parses all three characteristics', () {
      final s = ObdDiagnosticsSnapshot.parse(
        freezeJson: '{"valid":true,"dtc":"P0171","rpm":900}',
        readinessJson: '{"mil":false,"dtc_count":0,"ready":true}',
        mode6Json: '[{"mid":1,"tid":2,"value":3,"raw":"00"}]',
      );
      expect(s.freeze!.dtc, 'P0171');
      expect(s.readiness!.ready, isTrue);
      expect(s.mode6, hasLength(1));
      expect(s.hasAny, isTrue);
    });

    test('empty/invalid payloads give empty snapshot', () {
      final s = ObdDiagnosticsSnapshot.parse(
        freezeJson: '',
        readinessJson: 'bad',
        mode6Json: 'bad',
      );
      expect(s.freeze, isNull);
      expect(s.readiness, isNull);
      expect(s.mode6, isEmpty);
      expect(s.hasAny, isFalse);
      expect(const ObdDiagnosticsSnapshot().hasAny, isFalse);
    });
  });

  group('ObdSessionRecorder', () {
    test('ignores samples before start and resets on start', () {
      final r = ObdSessionRecorder();
      r.add(sample());
      expect(r.sampleCount, 0);
      expect(r.hasData, isFalse);
      expect(r.recording, isFalse);
      r.start(at: t0);
      r.add(sample());
      expect(r.sampleCount, 1);
      r.start(at: t0.add(const Duration(minutes: 1)));
      expect(r.sampleCount, 0);
      expect(r.recording, isTrue);
    });

    test('records samples with GPS, caps memory and tracks dropped', () {
      final r = ObdSessionRecorder(maxSamples: 2);
      r.start(at: t0);
      r.add(sample(ts: t0), latitude: -33.8, longitude: 151.2);
      r.add(sample(ts: t0.add(const Duration(seconds: 1))),
          latitude: 200, longitude: 0);
      r.add(sample(ts: t0.add(const Duration(seconds: 2))));
      expect(r.sampleCount, 2);
      expect(r.dropped, 1);
      expect(r.samples.first.hasGps, isTrue);
      expect(r.samples[1].hasGps, isFalse);
      expect(r.duration, const Duration(seconds: 1));
    });

    test('stop records endedAt and is idempotent; duration fallbacks', () {
      final r = ObdSessionRecorder();
      expect(r.duration, isNull);
      r.start(at: t0);
      expect(r.duration, Duration.zero);
      r.add(sample(ts: t0.add(const Duration(seconds: 3))));
      expect(r.duration, const Duration(seconds: 3));
      r.stop(at: t0.add(const Duration(seconds: 5)));
      expect(r.recording, isFalse);
      expect(r.duration, const Duration(seconds: 5));
      r.stop(at: t0.add(const Duration(seconds: 99)));
      expect(r.duration, const Duration(seconds: 5));
    });

    test('CSV has header and formatted rows with optional GPS', () {
      final r = ObdSessionRecorder();
      expect(r.toCsv().trim(),
          'timestamp_utc,rpm,speed,coolant,load,maf,throttle,iat,latitude,longitude');
      r.start(at: t0);
      r.add(sample(ts: t0), latitude: -33.8688, longitude: 151.2093);
      r.add(sample(ts: t0.add(const Duration(seconds: 1)), rpm: 2500));
      final lines = r.toCsv().trim().split('\n');
      expect(lines, hasLength(3));
      expect(lines[1],
          '2026-12-20T10:00:00.000Z,826,75.0,44.0,50.0,12.34,50.0,25.0,-33.8688000,151.2093000');
      expect(lines[2],
          '2026-12-20T10:00:01.000Z,2500,75.0,44.0,50.0,12.34,50.0,25.0,,');
    });

    test('KML includes LineString when GPS present', () {
      final r = ObdSessionRecorder();
      r.start(at: t0);
      r.add(sample(ts: t0), latitude: -33.8688, longitude: 151.2093);
      r.add(sample(ts: t0.add(const Duration(seconds: 1))),
          latitude: -33.87, longitude: 151.21);
      final kml = r.toKml();
      expect(kml, contains('<kml xmlns="http://www.opengis.net/kml/2.2">'));
      expect(kml, contains('<LineString>'));
      expect(kml, contains('151.2093000,-33.8688000,0'));
      expect(kml, contains('2 PID samples, 2 GPS fixes.'));
    });

    test('CSV and KML redact GPS when includeLocation is false', () {
      final r = ObdSessionRecorder();
      r.start(at: t0);
      r.add(sample(ts: t0), latitude: -33.8688, longitude: 151.2093);
      final csv = r.toCsv(includeLocation: false);
      expect(csv.split('\n').first,
          'timestamp_utc,rpm,speed,coolant,load,maf,throttle,iat');
      expect(csv, isNot(contains('latitude')));
      expect(csv, isNot(contains('-33.8688')));
      expect(csv, isNot(contains('151.2093')));
      final kml = r.toKml(includeLocation: false);
      expect(kml, isNot(contains('<LineString>')));
      expect(kml, isNot(contains('151.2093')));
      expect(kml, isNot(contains('-33.8688')));
      expect(kml, contains('Location excluded. 1 PID samples.'));
    });

    test('KML stays valid without GPS and excludes out-of-range fixes', () {
      final r = ObdSessionRecorder();
      r.start(at: t0);
      r.add(sample(ts: t0), latitude: 123, longitude: 0);
      final kml = r.toKml();
      expect(kml, isNot(contains('<LineString>')));
      expect(kml, contains('No GPS fixes were recorded. 1 PID samples.'));
    });

    test('filename helper uses UTC timestamp and extension', () {
      expect(
          obdSessionFilename('csv', at: t0), 'obd-session-20261220-100000.csv');
      expect(
          obdSessionFilename('kml', at: t0), 'obd-session-20261220-100000.kml');
    });
  });

  group('DTC descriptions', () {
    test('local lookup normalises code case and trims', () {
      expect(localDtcDescription(' p0301 '), 'Cylinder 1 misfire detected');
      expect(localDtcDescription('P9999'), isNull);
    });

    test('backend description wins over local fallback', () {
      expect(obdCodeDescription('P0301', 'Backend text'), 'Backend text');
      expect(obdCodeDescription('P0301', null), 'Cylinder 1 misfire detected');
      expect(obdCodeDescription('P0301', '  '), 'Cylinder 1 misfire detected');
      expect(obdCodeDescription('P9999', null), 'No description available yet');
    });

    test('category maps code prefix', () {
      expect(obdCodeCategory('P0301'), 'Powertrain');
      expect(obdCodeCategory('C0035'), 'Chassis');
      expect(obdCodeCategory('B0001'), 'Body');
      expect(obdCodeCategory('U0100'), 'Network');
      expect(obdCodeCategory('X1'), 'Fault code');
      expect(obdCodeCategory(''), 'Fault code');
    });

    test('sample count label singular/plural', () {
      expect(formatSampleCount(0), '0 samples');
      expect(formatSampleCount(1), '1 sample');
      expect(formatSampleCount(3), '3 samples');
    });
  });

  group('DongleBle live/diagnostics facade', () {
    tearDown(() {
      DongleBle.livePidStreamOverride = null;
      DongleBle.readDiagnosticsOverride = null;
    });

    test('routes through overrides and keeps exact UUID payload', () async {
      DongleBle.livePidStreamOverride = (deviceId) {
        expect(deviceId, 'dev-1');
        return Stream<String>.value('{"rpm":1234}');
      };
      final raw = await DongleBle.livePidStream('dev-1').first;
      expect(LivePidSample.tryParse(raw)!.rpm, 1234);

      DongleBle.readDiagnosticsOverride = (deviceId) async {
        expect(deviceId, 'dev-1');
        return ObdDiagnosticsSnapshot.parse(
            readinessJson: '{"mil":false,"dtc_count":0,"ready":true}');
      };
      final snap = await DongleBle.readDiagnostics('dev-1');
      expect(snap.readiness!.ready, isTrue);
    });
  });

  group('ObdLiveController', () {
    setUp(() {
      SharedPreferences.setMockInitialValues({});
    });

    test('startLive without paired adaptor reports error', () {
      final c = ObdLiveController(vehicleId: 'v1');
      c.startLive();
      expect(c.streaming, isFalse);
      expect(c.error, contains('Pair an adaptor'));
      c.dispose();
    });

    test('startLive parses samples, caps history, tracks malformed', () async {
      final stream = StreamController<String>();
      final c = ObdLiveController(
        vehicleId: 'v1',
        bleId: 'dev',
        streamFactory: (_) => stream.stream,
        historyLimit: 2,
        now: () => t0,
      );
      c.startLive();
      expect(c.streaming, isTrue);
      stream.add('bad');
      stream.add('{"rpm":1000,"speed":10}');
      stream.add('{"rpm":2000,"speed":20}');
      stream.add('{"rpm":3000,"speed":30}');
      await Future<void>.delayed(Duration.zero);
      expect(c.latest!.rpm, 3000);
      expect(c.history, hasLength(2));
      expect(c.history.first.rpm, 2000);
      expect(c.malformedCount, 1);
      expect(c.error, isNull);
      await c.stopLive();
      expect(c.streaming, isFalse);
      await stream.close();
      c.dispose();
    });

    test('stream error sets message and stops; done stops too', () async {
      final stream = StreamController<String>();
      final c = ObdLiveController(
        vehicleId: 'v1',
        bleId: 'dev',
        streamFactory: (_) => stream.stream,
      );
      c.startLive();
      stream.addError(DongleBleException('dongle exploded'));
      await Future<void>.delayed(Duration.zero);
      expect(c.streaming, isFalse);
      expect(c.error, 'dongle exploded');

      final stream2 = StreamController<String>();
      final c2 = ObdLiveController(
        vehicleId: 'v1',
        bleId: 'dev',
        streamFactory: (_) => stream2.stream,
      );
      c2.startLive();
      await stream2.close();
      await Future<void>.delayed(Duration.zero);
      expect(c2.streaming, isFalse);
      await stream.close();
      c.dispose();
      c2.dispose();
    });

    test('sync stream factory throw and generic error via stream', () async {
      final c = ObdLiveController(
        vehicleId: 'v1',
        bleId: 'dev',
        streamFactory: (_) => throw StateError('sync fail'),
      );
      c.startLive();
      expect(c.streaming, isFalse);
      expect(c.error, contains('sync fail'));

      final c2 = ObdLiveController(
        vehicleId: 'v1',
        bleId: 'dev',
        streamFactory: (_) => Stream<String>.error(StateError('async fail')),
      );
      c2.startLive();
      await Future<void>.delayed(Duration.zero);
      expect(c2.streaming, isFalse);
      expect(c2.error, contains('async fail'));
      c.dispose();
      c2.dispose();
    });

    test('loads, toggles and persists dashboard config', () async {
      SharedPreferences.setMockInitialValues({
        'obd_dashboard_config_v1': '["rpm","maf"]',
      });
      final c = ObdLiveController(vehicleId: 'v1');
      await c.loadConfig();
      expect(c.config.metrics, [ObdPid.rpm, ObdPid.maf]);
      await c.toggleMetric(ObdPid.speed);
      expect(c.config.metrics, [ObdPid.rpm, ObdPid.maf, ObdPid.speed]);
      final prefs = await SharedPreferences.getInstance();
      expect(
          prefs.getString('obd_dashboard_config_v1'), '["rpm","maf","speed"]');
      c.dispose();
    });

    test('corrupt persisted config falls back to defaults', () async {
      SharedPreferences.setMockInitialValues({
        'obd_dashboard_config_v1': '{bad-json',
      });
      final c = ObdLiveController(vehicleId: 'v1');
      await c.loadConfig();
      expect(c.config.metrics, ObdDashboardConfig.defaults.metrics);
      c.dispose();
    });

    test('refreshDiagnostics success, error, loading guard and no adaptor',
        () async {
      final completer = Completer<ObdDiagnosticsSnapshot>();
      var calls = 0;
      final c = ObdLiveController(
        vehicleId: 'v1',
        bleId: 'dev',
        diagnosticsLoader: (_) {
          calls++;
          return completer.future;
        },
      );
      final first = c.refreshDiagnostics();
      expect(c.loadingDiagnostics, isTrue);
      await c.refreshDiagnostics(); // ignored while loading
      expect(calls, 1);
      completer.complete(ObdDiagnosticsSnapshot.parse(
        readinessJson: '{"mil":false,"dtc_count":0,"ready":true}',
        mode6Json: '[]',
      ));
      await first;
      expect(c.loadingDiagnostics, isFalse);
      expect(c.diagnostics!.readiness!.smogReady, isTrue);

      final failing = ObdLiveController(
        vehicleId: 'v1',
        bleId: 'dev',
        diagnosticsLoader: (_) async => throw DongleBleException('no diag'),
      );
      await failing.refreshDiagnostics();
      expect(failing.diagnosticsError, 'no diag');

      final unpaired = ObdLiveController(vehicleId: 'v1');
      await unpaired.refreshDiagnostics();
      expect(unpaired.diagnosticsError, contains('Pair an adaptor'));
      c.dispose();
      failing.dispose();
      unpaired.dispose();
    });

    test('recording attaches GPS, handles location updates and failures',
        () async {
      final stream = StreamController<String>();
      var locCalls = 0;
      final c = ObdLiveController(
        vehicleId: 'v1',
        bleId: 'dev',
        streamFactory: (_) => stream.stream,
        locationProvider: () async {
          locCalls++;
          if (locCalls == 2) throw StateError('gps off');
          return {'latitude': -33.8, 'longitude': 151.2};
        },
        now: () => t0.add(Duration(seconds: locCalls)),
      );
      expect(c.recordLocation, isFalse);
      c.setRecordLocation(true);
      c.startRecording();
      await Future<void>.delayed(Duration.zero);
      expect(c.recording, isTrue);
      expect(c.latitude, -33.8);
      c.startLive();
      stream.add('{"rpm":900}');
      await Future<void>.delayed(Duration.zero);
      expect(c.recorder.sampleCount, 1);
      expect(c.recorder.samples.first.latitude, -33.8);
      // Advance time by mutating now source via adding another sample.
      c.stopRecording();
      expect(c.recording, isFalse);
      await c.stopLive();
      await stream.close();
      c.dispose();
    });

    test('location failure does not block PID recording', () async {
      final c = ObdLiveController(
        vehicleId: 'v1',
        bleId: 'dev',
        locationProvider: () async => throw StateError('gps denied'),
        now: () => t0,
      );
      c.setRecordLocation(true);
      c.startRecording();
      await Future<void>.delayed(Duration.zero);
      expect(c.latitude, isNull);
      c.recorder.add(sample(ts: t0));
      expect(c.recorder.sampleCount, 1);
      expect(c.recorder.samples.single.hasGps, isFalse);
      c.dispose();
    });

    test('GPS recording is off by default (no location call or coords)',
        () async {
      final stream = StreamController<String>();
      var locCalls = 0;
      final c = ObdLiveController(
        vehicleId: 'v1',
        bleId: 'dev',
        streamFactory: (_) => stream.stream,
        locationProvider: () async {
          locCalls++;
          return {'latitude': -33.8, 'longitude': 151.2};
        },
        now: () => t0,
      );
      expect(c.recordLocation, isFalse);
      c.startRecording();
      await Future<void>.delayed(Duration.zero);
      c.startLive();
      stream.add('{"rpm":900}');
      await Future<void>.delayed(Duration.zero);
      expect(locCalls, 0);
      expect(c.latitude, isNull);
      expect(c.longitude, isNull);
      expect(c.recorder.samples.single.hasGps, isFalse);
      c.stopRecording();
      final saved = <String, List<int>>{};
      final exp = ObdLiveController(
        vehicleId: 'v1',
        exportSaver: (name, bytes) async => saved[name] = bytes,
        now: () => t0,
      );
      exp.startRecording();
      exp.recorder.add(sample(ts: t0), latitude: -33.8, longitude: 151.2);
      exp.stopRecording();
      await exp.shareRecording('csv');
      expect(utf8.decode(saved.values.single), isNot(contains('-33.8')));
      await exp.shareRecording('kml');
      expect(utf8.decode(saved.values.last), isNot(contains('<LineString>')));
      exp.setExportLocation(true);
      await exp.shareRecording('kml');
      expect(utf8.decode(saved.values.last), contains('<LineString>'));
      await c.stopLive();
      await stream.close();
      c.dispose();
      exp.dispose();
    });

    test('disabling GPS mid-recording clears coords and stops provider calls',
        () async {
      final stream = StreamController<String>();
      var locCalls = 0;
      var clock = t0;
      final c = ObdLiveController(
        vehicleId: 'v1',
        bleId: 'dev',
        streamFactory: (_) => stream.stream,
        locationProvider: () async {
          locCalls++;
          return {'latitude': -33.8, 'longitude': 151.2};
        },
        now: () => clock,
      );
      c.setRecordLocation(true);
      c.startRecording();
      await Future<void>.delayed(Duration.zero);
      expect(c.latitude, -33.8);
      c.startLive();
      stream.add('{"rpm":900}');
      await Future<void>.delayed(Duration.zero);
      expect(c.recorder.samples.single.hasGps, isTrue);
      final callsBefore = locCalls;
      clock = t0.add(const Duration(seconds: 10));
      c.setRecordLocation(false);
      expect(c.latitude, isNull);
      expect(c.longitude, isNull);
      stream.add('{"rpm":1200}');
      await Future<void>.delayed(Duration.zero);
      expect(locCalls, callsBefore);
      expect(c.recorder.samples.last.hasGps, isFalse);
      await c.stopLive();
      await stream.close();
      c.dispose();
    });

    test('shareRecording exports CSV and KML and reports failures', () async {
      final saved = <String, List<int>>{};
      final c = ObdLiveController(
        vehicleId: 'v1',
        bleId: 'dev',
        exportSaver: (name, bytes) async => saved[name] = bytes,
        now: () => t0,
        locationProvider: () async => null,
      );
      c.startRecording();
      c.recorder.add(sample(ts: t0), latitude: -33.8, longitude: 151.2);
      c.stopRecording();
      await c.shareRecording('csv');
      expect(saved.keys.single, 'obd-session-20261220-100000.csv');
      expect(utf8.decode(saved.values.single), contains('timestamp_utc'));
      expect(c.exportStatus, contains('Exported'));

      await c.shareRecording('KML');
      expect(saved.keys.last, 'obd-session-20261220-100000.kml');
      expect(utf8.decode(saved.values.last), contains('<kml'));

      final failing = ObdLiveController(
        vehicleId: 'v1',
        bleId: 'dev',
        exportSaver: (_, __) async => throw StateError('disk full'),
        now: () => t0,
      );
      await failing.shareRecording('pdf'); // falls back to csv
      expect(failing.exportStatus, contains('Export failed'));
      c.dispose();
      failing.dispose();
    });
  });
}
