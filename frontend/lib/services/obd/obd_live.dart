/// Mobile OBD-II live data, diagnostics snapshots and session export (AUT-422).
///
/// Wire formats are fixed by the ESP32 firmware (AUT-441):
///  - 6E40000B live PID JSON: {rpm,speed,coolant,load,maf,throttle,iat}
///  - 6E40000C freeze frame JSON: {valid,dtc,rpm,speed,coolant,load,maf,...}
///  - 6E40000D readiness JSON: {mil,dtc_count,ready,continuous,non_continuous}
///  - 6E40000E Mode 6 JSON array: [{mid,tid,value,raw}]
///
/// Pure Dart (no Flutter/BLE imports) so parsing, recording and CSV/KML export
/// are unit-testable without hardware.
library;

import 'dart:convert';

double _num(dynamic v, [double fallback = 0]) =>
    v is num ? v.toDouble() : fallback;

/// One live PID sample from char 6E40000B.
class LivePidSample {
  const LivePidSample({
    required this.timestamp,
    required this.rpm,
    required this.speed,
    required this.coolant,
    required this.load,
    required this.maf,
    required this.throttle,
    required this.iat,
  });

  final DateTime timestamp;
  final double rpm;
  final double speed;
  final double coolant;
  final double load;
  final double maf;
  final double throttle;
  final double iat;

  /// Wide sanity bounds per PID; rejects non-finite or absurd BLE values.
  static const _bounds = <String, (double, double)>{
    'rpm': (0, 20000),
    'speed': (0, 500),
    'coolant': (-60, 150),
    'load': (0, 100),
    'maf': (0, 1000),
    'throttle': (0, 100),
    'iat': (-60, 150),
  };

  /// Missing keys default to zero; present keys must be finite numbers within
  /// the PID's sanity bounds, otherwise the whole sample is malformed.
  static double? _pid(Map<String, dynamic> j, String key) {
    if (!j.containsKey(key)) return 0;
    final v = j[key];
    if (v is! num) return null;
    final d = v.toDouble();
    if (!d.isFinite) return null;
    final (lo, hi) = _bounds[key]!;
    if (d < lo || d > hi) return null;
    return d;
  }

  /// Parses one BLE notification. Returns null for malformed JSON, non-finite
  /// or out-of-range PID values, or a JSON object with none of the PID keys.
  static LivePidSample? tryParse(String raw, {DateTime? timestamp}) {
    try {
      final decoded = jsonDecode(raw.trim());
      if (decoded is! Map) return null;
      final j = Map<String, dynamic>.from(decoded);
      const keys = [
        'rpm',
        'speed',
        'coolant',
        'load',
        'maf',
        'throttle',
        'iat'
      ];
      if (!keys.any(j.containsKey)) return null;
      final values = <String, double>{};
      for (final key in keys) {
        final v = _pid(j, key);
        if (v == null) return null;
        values[key] = v;
      }
      return LivePidSample(
        timestamp: (timestamp ?? DateTime.now()).toUtc(),
        rpm: values['rpm']!,
        speed: values['speed']!,
        coolant: values['coolant']!,
        load: values['load']!,
        maf: values['maf']!,
        throttle: values['throttle']!,
        iat: values['iat']!,
      );
    } catch (_) {
      return null;
    }
  }

  Map<String, dynamic> toJson() => {
        'rpm': rpm,
        'speed': speed,
        'coolant': coolant,
        'load': load,
        'maf': maf,
        'throttle': throttle,
        'iat': iat,
      };
}

/// One configurable dashboard gauge/graph metric.
enum ObdPid {
  rpm('RPM', 'rpm', 0, 8000),
  speed('Speed', 'km/h', 0, 200),
  coolant('Coolant', '°C', -40, 130),
  load('Engine load', '%', 0, 100),
  maf('MAF', 'g/s', 0, 100),
  throttle('Throttle', '%', 0, 100),
  iat('Intake air', '°C', -40, 100);

  const ObdPid(this.label, this.unit, this.min, this.max);
  final String label;
  final String unit;
  final double min;
  final double max;

  String get key => name;

  double valueOf(LivePidSample s) => switch (this) {
        ObdPid.rpm => s.rpm,
        ObdPid.speed => s.speed,
        ObdPid.coolant => s.coolant,
        ObdPid.load => s.load,
        ObdPid.maf => s.maf,
        ObdPid.throttle => s.throttle,
        ObdPid.iat => s.iat,
      };

  double fraction(double value) =>
      ((value - min) / (max - min)).clamp(0.0, 1.0).toDouble();

  String display(double value) => switch (this) {
        ObdPid.rpm => value.toStringAsFixed(0),
        ObdPid.maf => value.toStringAsFixed(2),
        ObdPid.coolant || ObdPid.iat => value.toStringAsFixed(0),
        _ => value.toStringAsFixed(1),
      };

  static ObdPid? byKey(String key) {
    for (final p in ObdPid.values) {
      if (p.key == key) return p;
    }
    return null;
  }
}

/// Persisted dashboard selection (which gauges are shown).
class ObdDashboardConfig {
  const ObdDashboardConfig(this.metrics);

  final List<ObdPid> metrics;

  static const defaults = ObdDashboardConfig([
    ObdPid.rpm,
    ObdPid.speed,
    ObdPid.coolant,
    ObdPid.load,
  ]);

  bool contains(ObdPid pid) => metrics.contains(pid);

  /// Adds/removes [pid]. The last enabled gauge cannot be removed so the
  /// dashboard is never empty.
  ObdDashboardConfig toggle(ObdPid pid) {
    if (metrics.contains(pid)) {
      if (metrics.length == 1) return this;
      return ObdDashboardConfig([
        for (final p in metrics)
          if (p != pid) p
      ]);
    }
    return ObdDashboardConfig([...metrics, pid]);
  }

  List<String> toJson() => [for (final p in metrics) p.key];

  static ObdDashboardConfig fromJson(dynamic raw) {
    if (raw is! List) return defaults;
    final out = <ObdPid>[];
    for (final e in raw) {
      final p = ObdPid.byKey(e?.toString() ?? '');
      if (p != null && !out.contains(p)) out.add(p);
    }
    return out.isEmpty ? defaults : ObdDashboardConfig(out);
  }
}

/// Parsed Mode 02 freeze frame (char 6E40000C).
class FreezeFrame {
  const FreezeFrame({
    required this.valid,
    required this.dtc,
    required this.rpm,
    required this.speed,
    required this.coolant,
    required this.load,
    required this.maf,
    required this.throttle,
    required this.iat,
  });

  final bool valid;
  final String dtc;
  final double rpm;
  final double speed;
  final double coolant;
  final double load;
  final double maf;
  final double throttle;
  final double iat;

  static FreezeFrame? tryParse(String raw) {
    try {
      final decoded = jsonDecode(raw.trim());
      if (decoded is! Map) return null;
      final j = Map<String, dynamic>.from(decoded);
      final dtc = (j['dtc'] as String? ?? '').trim().toUpperCase();
      final hasPid = [
        'rpm',
        'speed',
        'coolant',
        'load',
        'maf',
        'throttle',
        'iat'
      ].any(j.containsKey);
      final valid =
          j['valid'] is bool ? j['valid'] as bool : (dtc.isNotEmpty || hasPid);
      return FreezeFrame(
        valid: valid,
        dtc: dtc,
        rpm: _num(j['rpm']),
        speed: _num(j['speed']),
        coolant: _num(j['coolant']),
        load: _num(j['load']),
        maf: _num(j['maf']),
        throttle: _num(j['throttle']),
        iat: _num(j['iat']),
      );
    } catch (_) {
      return null;
    }
  }

  double valueOf(ObdPid pid) => switch (pid) {
        ObdPid.rpm => rpm,
        ObdPid.speed => speed,
        ObdPid.coolant => coolant,
        ObdPid.load => load,
        ObdPid.maf => maf,
        ObdPid.throttle => throttle,
        ObdPid.iat => iat,
      };
}

/// Parsed Mode 01 PID 0x01 readiness monitors (char 6E40000D).
class ReadinessMonitors {
  const ReadinessMonitors({
    required this.mil,
    required this.dtcCount,
    required this.ready,
    required this.continuous,
    required this.nonContinuous,
  });

  final bool mil;
  final int dtcCount;

  /// All supported monitors complete this driving cycle.
  final bool ready;

  /// Monitor name -> complete/incomplete/unsupported.
  final Map<String, String> continuous;
  final Map<String, String> nonContinuous;

  /// Smog-ready means monitors complete, no MIL and no stored codes.
  bool get smogReady => ready && incompleteCount == 0 && !mil && dtcCount == 0;

  int get incompleteCount {
    var n = 0;
    for (final v in [...continuous.values, ...nonContinuous.values]) {
      if (v == 'incomplete') n++;
    }
    return n;
  }

  static ReadinessMonitors? tryParse(String raw) {
    try {
      final decoded = jsonDecode(raw.trim());
      if (decoded is! Map) return null;
      final j = Map<String, dynamic>.from(decoded);
      if (!j.containsKey('ready') &&
          !j.containsKey('continuous') &&
          !j.containsKey('non_continuous')) {
        return null;
      }
      Map<String, String> monitors(dynamic m) {
        if (m is! Map) return const {};
        return {
          for (final e in m.entries)
            e.key.toString(): e.value.toString().toLowerCase(),
        };
      }

      return ReadinessMonitors(
        mil: (j['mil'] as bool?) ?? false,
        dtcCount: (j['dtc_count'] as num?)?.toInt() ?? 0,
        ready: (j['ready'] as bool?) ?? false,
        continuous: monitors(j['continuous']),
        nonContinuous: monitors(j['non_continuous']),
      );
    } catch (_) {
      return null;
    }
  }

  static const continuousLabels = {
    'misfire': 'Misfire',
    'fuel_system': 'Fuel system',
    'components': 'Components',
  };

  static const nonContinuousLabels = {
    'egr': 'EGR / VVT',
    'o2_sensor': 'O2 sensor',
    'o2_heater': 'O2 heater',
    'ac': 'A/C refrigerant',
    'secondary_air': 'Secondary air',
    'evap': 'EVAP',
    'catalyst': 'Catalyst',
    'heated_catalyst': 'Heated catalyst',
  };
}

/// One Mode 06 on-board monitoring test record (char 6E40000E).
class Mode6Test {
  const Mode6Test({
    required this.mid,
    required this.tid,
    required this.value,
    required this.raw,
  });

  final int mid;
  final int tid;
  final int value;
  final String raw;

  /// Upper bound on rows accepted from one Mode 6 notification.
  static const maxItems = 256;

  String get midHex => mid.toRadixString(16).toUpperCase().padLeft(2, '0');
  String get tidHex => tid.toRadixString(16).toUpperCase().padLeft(2, '0');

  static List<Mode6Test> parseList(String raw) {
    try {
      final decoded = jsonDecode(raw.trim());
      if (decoded is! List) return const [];
      final out = <Mode6Test>[];
      for (final item in decoded) {
        if (out.length >= maxItems) break;
        if (item is! Map) continue;
        final j = Map<String, dynamic>.from(item);
        if (!j.containsKey('mid') && !j.containsKey('tid')) continue;
        out.add(Mode6Test(
          mid: (j['mid'] as num?)?.toInt() ?? 0,
          tid: (j['tid'] as num?)?.toInt() ?? 0,
          value: (j['value'] as num?)?.toInt() ?? 0,
          raw: (j['raw'] as String? ?? '').toUpperCase(),
        ));
      }
      return out;
    } catch (_) {
      return const [];
    }
  }
}

/// Combined snapshot read from chars 6E40000C/D/E.
class ObdDiagnosticsSnapshot {
  const ObdDiagnosticsSnapshot({
    this.freeze,
    this.readiness,
    this.mode6 = const [],
  });

  final FreezeFrame? freeze;
  final ReadinessMonitors? readiness;
  final List<Mode6Test> mode6;

  bool get hasAny => freeze != null || readiness != null || mode6.isNotEmpty;

  static ObdDiagnosticsSnapshot parse({
    String? freezeJson,
    String? readinessJson,
    String? mode6Json,
  }) =>
      ObdDiagnosticsSnapshot(
        freeze: (freezeJson == null || freezeJson.trim().isEmpty)
            ? null
            : FreezeFrame.tryParse(freezeJson),
        readiness: (readinessJson == null || readinessJson.trim().isEmpty)
            ? null
            : ReadinessMonitors.tryParse(readinessJson),
        mode6: (mode6Json == null || mode6Json.trim().isEmpty)
            ? const []
            : Mode6Test.parseList(mode6Json),
      );
}

/// One recorded PID sample plus optional GPS fix.
class ObdRecordedSample {
  const ObdRecordedSample({
    required this.sample,
    this.latitude,
    this.longitude,
  });

  final LivePidSample sample;
  final double? latitude;
  final double? longitude;

  bool get hasGps =>
      latitude != null &&
      longitude != null &&
      latitude!.abs() <= 90 &&
      longitude!.abs() <= 180;
}

/// Records a live PID session and exports it as CSV or KML.
class ObdSessionRecorder {
  ObdSessionRecorder({this.maxSamples = 36000});

  /// Cap in memory. At ~5-10 Hz this holds roughly 1-2 hours.
  // ponytail: in-memory cap; stream to SQLite/files if sessions must exceed it.
  final int maxSamples;

  final List<ObdRecordedSample> _samples = [];
  DateTime? _startedAt;
  DateTime? _endedAt;
  bool _recording = false;
  int _dropped = 0;

  List<ObdRecordedSample> get samples => List.unmodifiable(_samples);
  DateTime? get startedAt => _startedAt;
  DateTime? get endedAt => _endedAt;
  bool get recording => _recording;
  int get sampleCount => _samples.length;
  int get dropped => _dropped;
  bool get hasData => _samples.isNotEmpty;

  Duration? get duration {
    final s = _startedAt;
    if (s == null) return null;
    final e =
        _endedAt ?? (_samples.isEmpty ? null : _samples.last.sample.timestamp);
    return (e ?? s).difference(s);
  }

  void start({DateTime? at}) {
    _samples.clear();
    _dropped = 0;
    _startedAt = (at ?? DateTime.now()).toUtc();
    _endedAt = null;
    _recording = true;
  }

  void add(LivePidSample sample, {double? latitude, double? longitude}) {
    if (!_recording) return;
    if (_samples.length >= maxSamples) {
      _dropped++;
      return;
    }
    _samples.add(ObdRecordedSample(
        sample: sample, latitude: latitude, longitude: longitude));
  }

  void stop({DateTime? at}) {
    if (!_recording) return;
    _recording = false;
    _endedAt = (at ?? DateTime.now()).toUtc();
  }

  String toCsv() {
    final b = StringBuffer(
        'timestamp_utc,rpm,speed,coolant,load,maf,throttle,iat,latitude,longitude\n');
    for (final r in _samples) {
      final s = r.sample;
      final lat = r.hasGps ? r.latitude!.toStringAsFixed(7) : '';
      final lon = r.hasGps ? r.longitude!.toStringAsFixed(7) : '';
      b.writeln([
        s.timestamp.toUtc().toIso8601String(),
        s.rpm.toStringAsFixed(0),
        s.speed.toStringAsFixed(1),
        s.coolant.toStringAsFixed(1),
        s.load.toStringAsFixed(1),
        s.maf.toStringAsFixed(2),
        s.throttle.toStringAsFixed(1),
        s.iat.toStringAsFixed(1),
        lat,
        lon,
      ].join(','));
    }
    return b.toString();
  }

  String toKml() {
    final track = <String>[];
    for (final r in _samples) {
      if (!r.hasGps) continue;
      track.add('${r.longitude!.toStringAsFixed(7)},'
          '${r.latitude!.toStringAsFixed(7)},0');
    }
    final description = track.isEmpty
        ? 'No GPS fixes were recorded. ${_samples.length} PID samples.'
        : '${_samples.length} PID samples, ${track.length} GPS fixes.';
    final body = track.isEmpty
        ? ''
        : '<LineString><tessellate>1</tessellate>'
            '<coordinates>${track.join(' ')}</coordinates></LineString>';
    return '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<kml xmlns="http://www.opengis.net/kml/2.2">\n'
        '<Document><name>AutoBrain OBD session</name>\n'
        '<Placemark><name>OBD session</name>'
        '<description>${_xmlEscape(description)}</description>'
        '$body</Placemark>\n'
        '</Document></kml>\n';
  }

  static String _xmlEscape(String s) => s
      .replaceAll('&', '&amp;')
      .replaceAll('<', '&lt;')
      .replaceAll('>', '&gt;')
      .replaceAll('"', '&quot;')
      .replaceAll("'", '&apos;');
}

String _stamp(DateTime? at) {
  final t = (at ?? DateTime.now()).toUtc();
  String two(int n) => n.toString().padLeft(2, '0');
  return '${t.year}${two(t.month)}${two(t.day)}-'
      '${two(t.hour)}${two(t.minute)}${two(t.second)}';
}

String obdSessionFilename(String ext, {DateTime? at}) =>
    'obd-session-${_stamp(at)}.$ext';

/// Deterministic local DTC descriptions used when the backend has not yet
/// enriched a code (AUT-1568 fills these in server-side).
const Map<String, String> localDtcDescriptions = {
  'P0100': 'Mass or volume air flow circuit malfunction',
  'P0101': 'Mass air flow sensor range/performance',
  'P0102': 'Mass air flow sensor low input',
  'P0103': 'Mass air flow sensor high input',
  'P0110': 'Intake air temperature sensor circuit malfunction',
  'P0115': 'Engine coolant temperature sensor circuit malfunction',
  'P0117': 'Engine coolant temperature sensor low input',
  'P0118': 'Engine coolant temperature sensor high input',
  'P0120': 'Throttle position sensor circuit malfunction',
  'P0128': 'Coolant thermostat below regulating temperature',
  'P0171': 'System too lean (bank 1)',
  'P0172': 'System too rich (bank 1)',
  'P0174': 'System too lean (bank 2)',
  'P0300': 'Random/multiple cylinder misfire detected',
  'P0301': 'Cylinder 1 misfire detected',
  'P0302': 'Cylinder 2 misfire detected',
  'P0303': 'Cylinder 3 misfire detected',
  'P0304': 'Cylinder 4 misfire detected',
  'P0305': 'Cylinder 5 misfire detected',
  'P0306': 'Cylinder 6 misfire detected',
  'P0420': 'Catalyst system efficiency below threshold (bank 1)',
  'P0430': 'Catalyst system efficiency below threshold (bank 2)',
  'P0440': 'Evaporative emission system malfunction',
  'P0441': 'Evaporative emission system incorrect purge flow',
  'P0442': 'Evaporative emission system small leak detected',
  'P0446': 'Evaporative emission system vent control circuit',
  'P0455': 'Evaporative emission system large leak detected',
  'P0500': 'Vehicle speed sensor malfunction',
  'P0505': 'Idle air control system malfunction',
  'P0700': 'Transmission control system malfunction',
  'U0100': 'Lost communication with ECM/PCM',
  'U0101': 'Lost communication with transmission control module',
  'B0001': 'Driver frontal stage 1 deployment control',
  'C0035': 'Left front wheel speed sensor circuit',
};

String? localDtcDescription(String code) =>
    localDtcDescriptions[code.trim().toUpperCase()];

/// Uses the backend description when present, otherwise the local fallback.
String obdCodeDescription(String code, String? backendDescription) {
  final d = backendDescription?.trim();
  if (d != null && d.isNotEmpty) return d;
  return localDtcDescription(code) ?? 'No description available yet';
}

String obdCodeCategory(String code) {
  final c = code.trim().toUpperCase();
  if (c.isEmpty) return 'Fault code';
  return switch (c[0]) {
    'P' => 'Powertrain',
    'C' => 'Chassis',
    'B' => 'Body',
    'U' => 'Network',
    _ => 'Fault code',
  };
}

/// Formats a data-row count without math import warnings in callers.
String formatSampleCount(int n) {
  final label = n == 1 ? 'sample' : 'samples';
  return '$n $label';
}
