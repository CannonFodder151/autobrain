library;

import 'dart:async';

import '../../core/api_client.dart';

const String supportPlaybookUrl =
    'https://docs.autobrain.app/support/adapter-setup';

const Set<String> knownGoodOuis = <String>{};

const Set<String> knownBadOuis = <String>{
  '00:1D:A5',
  '00:0E:0E',
  'A4:CF:12',
};

class AdapterDiagnosticInput {
  const AdapterDiagnosticInput({
    required this.atResponded,
    required this.serviceUuid,
    required this.firmwareVersion,
    required this.macAddress,
  });
  final bool atResponded;
  final String serviceUuid;
  final String firmwareVersion;
  final String macAddress;
}

class AdapterDiagnosticResult {
  const AdapterDiagnosticResult({
    required this.atOk,
    required this.serviceUuidOk,
    required this.firmwareParsed,
    required this.ouiStatus,
    required this.warnings,
  });
  final bool atOk;
  final bool serviceUuidOk;
  final bool firmwareParsed;
  final String ouiStatus;
  final List<String> warnings;

  bool get hasWarnings => warnings.isNotEmpty;
  bool get isKnownBad => ouiStatus == 'bad';
}

const String _expectedServiceUuid = '6E400001-B5A3-F393-E0A9-E50E24DCCA9E';

String _ouiOf(String mac) {
  final parts = mac.split(RegExp(r'[:\-]'));
  if (parts.length < 3) return '';
  return parts.take(3).map((p) => p.toUpperCase().padLeft(2, '0')).join(':');
}

bool _parseFirmware(String v) {
  final m = RegExp(r'^\d+(\.\d+){0,2}$').firstMatch(v.trim());
  return m != null;
}

AdapterDiagnosticResult runAdapterDiagnostics(AdapterDiagnosticInput input) {
  final warnings = <String>[];
  final atOk = input.atResponded;
  if (!atOk) warnings.add('Adapter did not respond to AT commands.');

  final uuidOk = input.serviceUuid.toUpperCase() == _expectedServiceUuid;
  if (!uuidOk) warnings.add('Unexpected service UUID: ${input.serviceUuid}.');

  final fwOk = _parseFirmware(input.firmwareVersion);
  if (!fwOk) warnings.add('Could not parse firmware version: ${input.firmwareVersion}.');

  final oui = _ouiOf(input.macAddress);
  String ouiStatus = 'unknown';
  if (knownBadOuis.contains(oui)) {
    ouiStatus = 'bad';
    warnings.add('Known-bad adapter clone detected (OUI $oui).');
  } else if (knownGoodOuis.contains(oui)) {
    ouiStatus = 'good';
  } else if (oui.isNotEmpty) {
    warnings.add('Unknown adapter OUI $oui — not on tested list.');
  }

  return AdapterDiagnosticResult(
    atOk: atOk,
    serviceUuidOk: uuidOk,
    firmwareParsed: fwOk,
    ouiStatus: ouiStatus,
    warnings: warnings,
  );
}

AdapterDiagnosticResult diagnoseAndReport(
  AdapterDiagnosticInput input, {
  required DongleDiagnosticsTelemetry? telemetry,
}) {
  final result = runAdapterDiagnostics(input);
  unawaited(telemetry?.report(result));
  return result;
}

Map<String, dynamic> anonymizedTelemetry(AdapterDiagnosticResult r) => {
      'at_ok': r.atOk,
      'service_uuid_ok': r.serviceUuidOk,
      'firmware_parsed': r.firmwareParsed,
      'oui_status': r.ouiStatus,
      'warning_count': r.warnings.length,
    };

class DongleDiagnosticsTelemetry {
  DongleDiagnosticsTelemetry(this.api);
  final ApiClient api;

  Future<void> report(AdapterDiagnosticResult r) async {
    try {
      await api.post('/telemetry/diagnostics', anonymizedTelemetry(r))
          .timeout(const Duration(seconds: 5));
    } catch (_) {
      // Telemetry never blocks the user flow.
    }
  }
}