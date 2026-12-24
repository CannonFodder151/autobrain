import 'package:flutter_test/flutter_test.dart';
import 'package:autobrain/services/dongle/adapter_diagnostics.dart';

void main() {
  test('known-bad clone detected by OUI', () {
    final r = runAdapterDiagnostics(const AdapterDiagnosticInput(
      atResponded: true,
      serviceUuid: '6E400001-B5A3-F393-E0A9-E50E24DCCA9E',
      firmwareVersion: '1.2.3',
      macAddress: '00:1D:A5:12:34:56',
    ));
    expect(r.isKnownBad, isTrue);
    expect(r.atOk, isTrue);
    expect(r.serviceUuidOk, isTrue);
    expect(r.firmwareParsed, isTrue);
    expect(r.warnings, isNotEmpty);
  });

  test('anonymized telemetry has no PII', () {
    final r = runAdapterDiagnostics(const AdapterDiagnosticInput(
      atResponded: false,
      serviceUuid: '00000000-0000-0000-0000-000000000000',
      firmwareVersion: 'junk',
      macAddress: 'AA:BB:CC:DD:EE:FF',
    ));
    final t = anonymizedTelemetry(r);
    expect(t.containsKey('mac_address'), isFalse);
    expect(t['at_ok'], isFalse);
    expect(t['firmware_parsed'], isFalse);
    expect(t['oui_status'], 'unknown');
  });
}