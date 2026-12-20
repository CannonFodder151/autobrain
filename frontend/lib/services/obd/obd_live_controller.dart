/// State controller for the AUT-422 live OBD dashboard.
///
/// Wires the BLE live PID stream (6E40000B), diagnostic snapshots
/// (6E40000C/D/E), dashboard config persistence, local session recording and
/// CSV/KML export/share. BLE, storage, location and export are injectable so
/// widget/unit tests never touch hardware or the share sheet.
library;

import 'dart:async';
import 'dart:convert';

import 'package:flutter/foundation.dart';
import 'package:shared_preferences/shared_preferences.dart';

import '../../core/download.dart' as download;
import '../../core/geoloc.dart';
import '../dongle/dongle_ble.dart';
import 'obd_live.dart';

typedef ObdLiveStreamFactory = Stream<String> Function(String deviceId);
typedef ObdDiagnosticsLoader = Future<ObdDiagnosticsSnapshot> Function(
    String deviceId);
typedef ObdExportSaver = Future<void> Function(
    String filename, List<int> bytes);
typedef ObdLocationProvider = Future<Map<String, double>?> Function();

class ObdLiveController extends ChangeNotifier {
  ObdLiveController({
    required this.vehicleId,
    this.bleId,
    ObdLiveStreamFactory? streamFactory,
    ObdDiagnosticsLoader? diagnosticsLoader,
    ObdExportSaver? exportSaver,
    ObdLocationProvider? locationProvider,
    DateTime Function()? now,
    this.historyLimit = 180,
  })  : _streamFactory = streamFactory ?? DongleBle.livePidStream,
        _diagnosticsLoader = diagnosticsLoader ?? DongleBle.readDiagnostics,
        _exportSaver = exportSaver ?? download.downloadBytes,
        _locationProvider = locationProvider ?? getCurrentPosition,
        _now = now ?? DateTime.now;

  final String vehicleId;
  final String? bleId;
  final ObdLiveStreamFactory _streamFactory;
  final ObdDiagnosticsLoader _diagnosticsLoader;
  final ObdExportSaver _exportSaver;
  final ObdLocationProvider _locationProvider;
  final DateTime Function() _now;
  final int historyLimit;

  final ObdSessionRecorder recorder = ObdSessionRecorder();
  final List<LivePidSample> history = [];
  ObdDashboardConfig config = ObdDashboardConfig.defaults;
  LivePidSample? latest;
  ObdDiagnosticsSnapshot? diagnostics;

  bool streaming = false;
  bool loadingDiagnostics = false;
  int malformedCount = 0;
  String? error;
  String? diagnosticsError;
  String? exportStatus;

  StreamSubscription<String>? _sub;
  double? _latitude;
  double? _longitude;
  DateTime? _lastLocationAttempt;
  bool _disposed = false;
  bool _recordLocation = false;
  bool _exportLocation = false;

  String get configKey => 'obd_dashboard_config_$vehicleId';
  bool get recording => recorder.recording;
  bool get hasRecording => recorder.hasData;
  Duration? get duration => recorder.duration;
  double? get latitude => _latitude;
  double? get longitude => _longitude;

  /// Explicit opt-in: GPS is never requested unless the user enables this.
  bool get recordLocation => _recordLocation;

  /// Whether exports include recorded GPS coordinates (default: redacted).
  bool get exportLocation => _exportLocation;

  void setRecordLocation(bool enabled) {
    if (_recordLocation == enabled) return;
    _recordLocation = enabled;
    if (!enabled) {
      _latitude = null;
      _longitude = null;
    } else if (recorder.recording) {
      _lastLocationAttempt = _now().toUtc();
      unawaited(_refreshLocation());
    }
    _notify();
  }

  void setExportLocation(bool enabled) {
    if (_exportLocation == enabled) return;
    _exportLocation = enabled;
    exportStatus = null;
    _notify();
  }

  Future<void> loadConfig() async {
    try {
      final prefs = await SharedPreferences.getInstance();
      final raw = prefs.getString(configKey);
      if (raw != null) config = ObdDashboardConfig.fromJson(jsonDecode(raw));
    } catch (_) {
      // Corrupt or unavailable prefs fall back to defaults.
    }
    _notify();
  }

  Future<void> setMetrics(ObdDashboardConfig next) async {
    config = next;
    exportStatus = null;
    _notify();
    try {
      final prefs = await SharedPreferences.getInstance();
      await prefs.setString(configKey, jsonEncode(next.toJson()));
    } catch (_) {
      // Preferences are a convenience; the in-memory config still applies.
    }
  }

  Future<void> toggleMetric(ObdPid pid) => setMetrics(config.toggle(pid));

  void startLive() {
    if (streaming) return;
    final id = bleId;
    if (id == null || id.isEmpty) {
      error = 'Pair an adaptor in the OBD tab first.';
      _notify();
      return;
    }
    error = null;
    malformedCount = 0;
    streaming = true;
    _notify();
    try {
      _sub = _streamFactory(id).listen(
        _onRaw,
        onError: (Object e) {
          error = _message(e);
          streaming = false;
          _sub = null;
          _notify();
        },
        onDone: () {
          if (!streaming) return;
          streaming = false;
          _sub = null;
          _notify();
        },
        cancelOnError: true,
      );
    } catch (e) {
      error = _message(e);
      streaming = false;
      _sub = null;
      _notify();
    }
  }

  void _onRaw(String raw) {
    final sample = LivePidSample.tryParse(raw, timestamp: _now());
    if (sample == null) {
      malformedCount++;
      return;
    }
    latest = sample;
    history.add(sample);
    if (history.length > historyLimit) {
      history.removeRange(0, history.length - historyLimit);
    }
    if (recorder.recording) {
      recorder.add(
        sample,
        latitude: _recordLocation ? _latitude : null,
        longitude: _recordLocation ? _longitude : null,
      );
      _maybeRefreshLocation();
    }
    _notify();
  }

  void _maybeRefreshLocation() {
    if (!_recordLocation) return;
    final now = _now().toUtc();
    if (_lastLocationAttempt != null &&
        now.difference(_lastLocationAttempt!) < const Duration(seconds: 5)) {
      return;
    }
    _lastLocationAttempt = now;
    unawaited(_refreshLocation());
  }

  Future<void> _refreshLocation() async {
    if (!_recordLocation) return;
    try {
      final pos = await _locationProvider();
      if (!_recordLocation || pos == null) return;
      final lat = pos['latitude'];
      final lon = pos['longitude'];
      if (lat == null || lon == null) return;
      _latitude = lat;
      _longitude = lon;
    } catch (_) {
      // GPS is optional for sessions; PID recording continues without it.
    }
  }

  void startRecording() {
    recorder.start(at: _now().toUtc());
    _latitude = null;
    _longitude = null;
    exportStatus = null;
    if (_recordLocation) {
      _lastLocationAttempt = _now().toUtc();
      unawaited(_refreshLocation());
    }
    _notify();
  }

  void stopRecording() {
    recorder.stop(at: _now().toUtc());
    _notify();
  }

  Future<void> refreshDiagnostics() async {
    if (loadingDiagnostics) return;
    final id = bleId;
    if (id == null || id.isEmpty) {
      diagnosticsError = 'Pair an adaptor in the OBD tab first.';
      _notify();
      return;
    }
    loadingDiagnostics = true;
    diagnosticsError = null;
    _notify();
    try {
      diagnostics = await _diagnosticsLoader(id);
    } catch (e) {
      diagnosticsError = _message(e);
    } finally {
      loadingDiagnostics = false;
      _notify();
    }
  }

  /// Builds the recording as CSV or KML and hands it to the share/download
  /// sheet. [format] is `csv` or `kml`. GPS coordinates are redacted unless
  /// [includeLocation] (or [exportLocation]) is explicitly true.
  Future<void> shareRecording(String format, {bool? includeLocation}) async {
    final ext = format.toLowerCase() == 'kml' ? 'kml' : 'csv';
    final withLocation = includeLocation ?? _exportLocation;
    final content = ext == 'kml'
        ? recorder.toKml(includeLocation: withLocation)
        : recorder.toCsv(includeLocation: withLocation);
    final filename = obdSessionFilename(ext, at: _now());
    try {
      await _exportSaver(filename, utf8.encode(content));
      exportStatus = 'Exported $filename';
    } catch (e) {
      exportStatus = 'Export failed: ${_message(e)}';
    }
    _notify();
  }

  Future<void> stopLive() async {
    final sub = _sub;
    _sub = null;
    if (streaming) {
      streaming = false;
      _notify();
    }
    await sub?.cancel();
  }

  String _message(Object e) =>
      e is DongleBleException ? e.message : e.toString().trim();

  void _notify() {
    if (!_disposed) notifyListeners();
  }

  @override
  void dispose() {
    _disposed = true;
    final sub = _sub;
    _sub = null;
    if (sub != null) unawaited(sub.cancel());
    super.dispose();
  }
}
