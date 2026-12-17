/// Dongle WiFi settings panel, embedded in the OBD tab (AUT-1573).
///
/// Extracted from the old standalone DongleWifiScreen (AUT-936) so the OBD
/// tab can host it inline. [DongleWifiScreen] is now just a thin Scaffold
/// wrapper around this panel.
///
/// Screen sections:
/// 1. Toggle the WiFi auto-upload feature (persisted locally).
/// 2. SSID + password entry for the dongle's home WiFi.
/// 3. Link the dongle to this account: reuse an existing device or create a
///    new one (the create response carries a ONE-TIME api_key — shown once
///    with a copy button, never recoverable afterwards).
/// 4. Push the provisioning payload over BLE to the AutoBrain-Tripper and
///    read the firmware ack.
/// 5. Status: last successful upload time (from GET /devices) + a local
///    queue hint.

library;

import 'dart:typed_data';

import 'package:crypto/crypto.dart';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:http/http.dart' as http;
import 'package:intl/intl.dart';
import 'package:provider/provider.dart';

import '../../core/auth_state.dart';
import '../../core/config.dart';
import '../../core/models.dart';
import '../../services/dongle/dongle_api.dart';
import '../../services/dongle/dongle_ble.dart';
import '../../services/dongle/dongle_firmware_api.dart';
import '../../services/dongle/dongle_provisioning.dart';
import '../../services/dongle/dongle_settings.dart';
import '../../widgets/dongle/dongle.dart';

class DongleWifiPanel extends StatefulWidget {
  const DongleWifiPanel({super.key});

  @override
  State<DongleWifiPanel> createState() => _DongleWifiPanelState();
}

class _DongleWifiPanelState extends State<DongleWifiPanel> {
  DongleConfig _config = const DongleConfig(enabled: false, ssid: '', pass: '');
  final _ssid = TextEditingController();
  final _pass = TextEditingController();
  List<DongleDevice> _devices = const [];
  List<Vehicle> _vehicles = const [];
  DongleDevice? _linked;
  bool _loading = true;
  bool _busy = false;
  String? _status;
  String? _loadError;
  String? _confirmedDeviceId;
  // AUT-1673: firmware telemetry cached from GET /dongle/firmware/installed.
  DongleInstalledFirmware? _installed;
  DongleFirmwareVersion? _latest;
  String? _firmwareStatus;

  bool get _enabled => _config.enabled;

  @override
  void initState() {
    super.initState();
    _load();
  }

  @override
  void dispose() {
    _ssid.dispose();
    _pass.dispose();
    super.dispose();
  }

  Future<void> _load() async {
    final api = context.read<AuthState>().api;
    final cfg = await DongleSettings.load();
    setState(() {
      _config = cfg;
      _ssid.text = cfg.ssid;
      _pass.text = cfg.pass;
    });
    try {
      final devices = await DongleApi(api).list();
      List<Vehicle> vehicles = const [];
      try {
        final data = await api.get('/vehicles') as List;
        vehicles = data
            .map((e) => Vehicle.fromJson(e as Map<String, dynamic>))
            .toList();
      } catch (_) {}
      if (!mounted) return;
      setState(() {
        _devices = devices;
        _vehicles = vehicles;
        _linked = _resolveLinked(devices, cfg);
        _loadError = null;
      });
      // AUT-1673: refresh firmware telemetry once linkage is resolved.
      if (_linked != null) {
        await _refreshFirmware();
      }
    } catch (_) {
      // Distinct from "no dongle linked": the list/vehicle fetch itself failed
      // (offline, auth, server) and we cannot say anything about linkage yet
      // (AUT-968 F4).
      if (mounted) setState(() => _loadError = 'Could not reach the server.');
    }
    if (mounted) setState(() => _loading = false);
  }

  /// AUT-1673: fetch this device's installed firmware + the latest published
  /// manifest so we can render "Update available". Cached; re-reads on demand.
  ///
  /// [deviceId] is ``DongleDevice.id`` — the ``Device.id`` UUID the server
  /// returns from ``GET /devices`` — which is exactly the primary key the
  /// backend's `installed` endpoint does ``db.get(Device, ...)`` on. It is NOT
  /// the hardware serial (that is read over BLE in [_readAndRefresh] and only
  /// sent as the report body, not as the lookup key).
  Future<void> _refreshFirmware() async {
    final api = context.read<AuthState>().api;
    final deviceId = _linked?.id;
    if (deviceId == null) return;
    final fw = DongleFirmwareApi(api);
    DongleInstalledFirmware? installed;
    DongleFirmwareVersion? latest;
    try {
      installed = await fw.installed(deviceId);
    } catch (_) {
      installed = null;
    }
    if (installed != null && installed.model.isNotEmpty) {
      try {
        latest = await fw.latest(installed.model);
      } catch (_) {
        latest = null;
      }
    }
    if (!mounted) return;
    setState(() {
      _installed = installed;
      _latest = latest;
    });
  }

  /// AUT-1673: read live device info over BLE, persist the report server-side,
  /// then re-fetch the latest manifest to detect an upgrade.
  Future<Uint8List> _downloadFirmware(String url) async {
    final resp = await http.Client().get(Uri.parse(url)).timeout(
      const Duration(seconds: 30),
    );
    if (resp.statusCode != 200) {
      throw Exception('Firmware download failed (HTTP ${resp.statusCode})');
    }
    return Uint8List.fromList(resp.bodyBytes);
  }

  Future<void> _readAndRefresh() async {
    final cfg = _config;
    final link = _linked;
    if (cfg.deviceId == null || link == null) return;
    if (_busy) return;
    setState(() {
      _busy = true;
      _firmwareStatus = 'Reading firmware info over BLE…';
    });
    try {
      final info = await DongleBle.readDeviceInfo(cfg.deviceId!);
      final api = context.read<AuthState>().api;
      // Don't POST empty fields: the backend schema rejects min_length=1, and a
      // partial read (older firmware without the info characteristics) would
      // 422 instead of surfacing a clear "not reported yet" state. The backend
      // schema also whitelists the charset, so we only validate presence here.
      if (info.model.isEmpty ||
          info.firmwareVersion.isEmpty ||
          info.serialNumber.isEmpty) {
        if (!mounted) return;
        setState(() => _firmwareStatus =
            'Dongle did not report full firmware info (older firmware?).');
        return;
      }
      await api.post(
        '/dongle/firmware/report',
        {
          'model': info.model,
          'firmware_version': info.firmwareVersion,
          'serial_number': info.serialNumber,
        },
      );
      await _refreshFirmware();
      if (!mounted) return;
      setState(() {
        _firmwareStatus = info.firmwareVersion.isNotEmpty
            ? 'Read firmware: ${info.firmwareVersion} on ${info.model}'
            : 'Dongle does not report firmware info yet.';
      });
    } catch (e) {
      if (mounted)
        setState(() => _firmwareStatus = 'Could not read device: $e');
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  /// AUT-1673: triggers an OTA firmware update over BLE.
  /// Downloads the blob from the signed manifest URL, verifies SHA-256,
  /// then writes it chunked to the dongle. Currently a no-op until the
  /// firmware exposes its OTA characteristic — [DongleBle.isOtaAvailable]
  /// gates the button, so this only runs when the flow is wired.
  Future<void> _applyOta() async {
    final latest = _latest;
    final installed = _installed;
    final cfg = _config;
    if (latest == null || installed == null || cfg.deviceId == null) return;
    if (!DongleBle.isOtaAvailable) {
      if (!mounted) return;
      setState(() => _firmwareStatus =
          'OTA update is not available yet — update your dongle firmware.');
      return;
    }
    setState(() {
      _busy = true;
      _firmwareStatus = 'Downloading firmware update…';
    });
    try {
      final blob = await _downloadFirmware(latest.blobUrl);
      final shaHex = sha256.convert(blob).toString();
      if (shaHex != latest.sha256.toLowerCase()) {
        if (!mounted) return;
        setState(() => _firmwareStatus =
            'SHA-256 mismatch — refusing to flash corrupted firmware.');
        return;
      }
      setState(() => _firmwareStatus = 'Flashing over BLE…');
      await DongleBle.applyOta(cfg.deviceId!, blob);
      if (!mounted) return;
      setState(() {
        _firmwareStatus = 'Firmware updated to ${latest.version}.';
        _latest = null;
      });
      await _readAndRefresh();
    } catch (e) {
      if (mounted) setState(() => _firmwareStatus = 'Update failed: $e');
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  /// Reuses the saved device only when it still exists in the current
  /// account's list; otherwise returns null so the user re-links. Never falls
  /// back to a different device — that would push the previous account's key
  /// into a device the user never chose (AUT-963 F1).
  DongleDevice? _resolveLinked(List<DongleDevice> devices, DongleConfig cfg) {
    if (devices.isEmpty) return null;
    for (final d in devices) {
      if (d.id == cfg.deviceId) return d;
    }
    return null;
  }

  String? _apiUrlForSelfHosted() =>
      AppConfig.apiBase == AppConfig.hostedApi ? null : AppConfig.apiBase;

  Future<void> _setEnabled(bool value) async {
    await DongleSettings.save(
      enabled: value,
      ssid: _ssid.text.trim(),
      pass: _pass.text,
      deviceId: _config.deviceId,
      deviceName: _config.deviceName,
      vehicleId: _config.vehicleId,
      apiKey: _config.apiKey,
    );
    setState(() {
      _config = DongleConfig(
        enabled: value,
        ssid: _ssid.text.trim(),
        pass: _pass.text,
        deviceId: _config.deviceId,
        deviceName: _config.deviceName,
        vehicleId: _config.vehicleId,
        apiKey: _config.apiKey,
      );
    });
  }

  Future<void> _createDevice() async {
    if (_busy) return;
    final api = context.read<AuthState>().api;
    final name = TextEditingController(text: 'AutoBrain-Tripper');
    String? vehicleId;
    setState(() => _busy = true);
    final choice = await showDialog<({String name, String? vehicleId})>(
      context: context,
      builder: (ctx) => StatefulBuilder(
        builder: (ctx, setDialog) => AlertDialog(
          title: const Text('Link dongle to account'),
          content: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              TextField(
                controller: name,
                autofocus: true,
                decoration: const InputDecoration(
                  labelText: 'Dongle name',
                  hintText: 'AutoBrain-Tripper',
                ),
              ),
              const SizedBox(height: 12),
              DropdownButtonFormField<String?>(
                initialValue: vehicleId,
                decoration:
                    const InputDecoration(labelText: 'Vehicle (optional)'),
                items: [
                  const DropdownMenuItem<String?>(
                    value: null,
                    child: Text('No vehicle'),
                  ),
                  for (final v in _vehicles)
                    DropdownMenuItem<String?>(
                      value: v.id,
                      child: Text(v.dropdownLabel,
                          overflow: TextOverflow.ellipsis),
                    ),
                ],
                onChanged: (v) => setDialog(() => vehicleId = v),
              ),
            ],
          ),
          actions: [
            TextButton(
              onPressed: () => Navigator.of(ctx).pop(),
              child: const Text('Cancel'),
            ),
            FilledButton(
              onPressed: () => Navigator.of(ctx)
                  .pop((name: name.text.trim(), vehicleId: vehicleId)),
              child: const Text('Create'),
            ),
          ],
        ),
      ),
    );
    setState(() => _busy = false);
    if (choice == null) return;
    try {
      final device = await DongleApi(api).create(
        name: choice.name.isEmpty ? 'AutoBrain-Tripper' : choice.name,
        vehicleId: choice.vehicleId,
      );
      if (!mounted) return;
      await _showOneTimeKey(device);
      setState(() {
        _devices = [device, ..._devices];
        _linked = device;
      });
      await DongleSettings.save(
        enabled: _enabled,
        ssid: _ssid.text.trim(),
        pass: _pass.text,
        deviceId: device.id,
        deviceName: device.name,
        vehicleId: device.vehicleId,
        apiKey: device.oneTimeApiKey,
      );
      _config = await DongleSettings.load();
    } catch (e) {
      if (mounted) {
        setState(() => _status = 'Could not create dongle: $e');
      }
    }
  }

  Future<void> _showOneTimeKey(DongleDevice device) async {
    final key = device.oneTimeApiKey;
    if (key == null) return;
    await showDialog<void>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: const Text('Your dongle API key'),
        content: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            const Text('This key is shown ONCE and stored only as a hash on '
                'the server — it cannot be recovered later.'),
            const SizedBox(height: 12),
            Container(
              width: double.infinity,
              padding: const EdgeInsets.all(12),
              decoration: BoxDecoration(
                color: Theme.of(ctx).colorScheme.surfaceContainerHighest,
                borderRadius: BorderRadius.circular(8),
              ),
              child: SelectableText(key,
                  style: const TextStyle(fontFamily: 'monospace')),
            ),
            const SizedBox(height: 8),
            Align(
              alignment: Alignment.centerRight,
              child: TextButton.icon(
                onPressed: () async {
                  await Clipboard.setData(ClipboardData(text: key));
                  if (ctx.mounted) {
                    ScaffoldMessenger.of(ctx).showSnackBar(
                      const SnackBar(content: Text('API key copied')),
                    );
                  }
                },
                icon: const Icon(Icons.copy),
                label: const Text('Copy'),
              ),
            ),
          ],
        ),
        actions: [
          FilledButton(
            onPressed: () => Navigator.of(ctx).pop(),
            child: const Text('I saved it'),
          ),
        ],
      ),
    );
  }

  Future<void> _push() async {
    final cfg = _config;
    final ssid = _ssid.text.trim();
    final pass = _pass.text;
    final inputError = validateWifiInput(ssid: ssid, pass: pass);
    if (inputError != null) {
      setState(() => _status = inputError);
      return;
    }
    if (cfg.deviceId == null || cfg.apiKey == null) {
      setState(() => _status = 'Link the dongle to your account first.');
      return;
    }
    if (_linked == null || _linked!.id != cfg.deviceId) {
      setState(() => _status = 'Re-link the dongle to your account first.');
      return;
    }
    final payload = buildProvisioningPayload(
      ssid: ssid,
      pass: pass,
      deviceId: cfg.deviceId!,
      apiKey: cfg.apiKey!,
      apiUrl: _apiUrlForSelfHosted(),
    );
    await DongleSettings.save(
      enabled: true,
      ssid: ssid,
      pass: pass,
      deviceId: cfg.deviceId,
      deviceName: cfg.deviceName,
      vehicleId: cfg.vehicleId,
      apiKey: cfg.apiKey,
    );
    setState(() {
      _config = DongleConfig(
        enabled: true,
        ssid: ssid,
        pass: pass,
        deviceId: cfg.deviceId,
        deviceName: cfg.deviceName,
        vehicleId: cfg.vehicleId,
        apiKey: cfg.apiKey,
      );
      _busy = true;
      _status = 'Looking for the dongle…';
    });
    try {
      final candidates = await DongleBle.scan();
      if (!mounted) return;
      final choice = await _confirmDongle(candidates);
      if (choice == null) {
        if (!mounted) return;
        setState(() => _status = 'Provisioning cancelled.');
        return;
      }
      setState(() {
        _confirmedDeviceId = choice.deviceId;
        _status = 'Provisioning ${choice.name}…';
      });
      final ack =
          await DongleBle.provision(payload, deviceId: _confirmedDeviceId!);
      if (!mounted) return;
      if (ack.trim() == 'ok') {
        // Remember the physical dongle so OBD-tab auto-connect can target it
        // without re-asking (AUT-1573).
        await DongleSettings.saveBleId(_confirmedDeviceId);
      }
      setState(() {
        _status = ack.trim() == 'ok'
            ? 'Dongle provisioned — it will upload trips over WiFi automatically.'
            : 'Dongle reply: $ack';
      });
    } catch (e) {
      if (mounted) setState(() => _status = '$e');
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  /// Security gate (AUT-966): never write provisioning credentials until the
  /// user picks the exact dongle from every discovered match. Returns the
  /// confirmed peripheral, or null when the user cancels. Each option shows
  /// the advertised name + MAC/remoteId.
  Future<DonglePeripheral?> _confirmDongle(List<DonglePeripheral> candidates) {
    return showDialog<DonglePeripheral>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: const Text('Confirm dongle'),
        content: SingleChildScrollView(
          child: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              const Text('Pick the dongle to receive your WiFi credentials '
                  'and API key. Only the device you pick is provisioned.'),
              const SizedBox(height: 12),
              for (final d in candidates)
                ListTile(
                  contentPadding: EdgeInsets.zero,
                  leading: const Icon(Icons.settings_input_antenna),
                  title: Text(d.name),
                  subtitle: Text(d.deviceId),
                  onTap: () => Navigator.of(ctx).pop(d),
                ),
            ],
          ),
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.of(ctx).pop(),
            child: const Text('Cancel'),
          ),
        ],
      ),
    );
  }

  void _onWifiSaved() async {
    await DongleSettings.save(
      enabled: _enabled,
      ssid: _ssid.text.trim(),
      pass: _pass.text,
      deviceId: _config.deviceId,
      deviceName: _config.deviceName,
      vehicleId: _config.vehicleId,
      apiKey: _config.apiKey,
    );
    setState(() {
      _config = DongleConfig(
        enabled: _enabled,
        ssid: _ssid.text.trim(),
        pass: _pass.text,
        deviceId: _config.deviceId,
        deviceName: _config.deviceName,
        vehicleId: _config.vehicleId,
        apiKey: _config.apiKey,
      );
    });
  }

  @override
  Widget build(BuildContext context) {
    if (_loading) {
      return const Center(child: CircularProgressIndicator());
    }
    return ListView(
      padding: const EdgeInsets.all(16),
      children: [
        Card(
          child: SwitchListTile(
            secondary: const Icon(Icons.wifi),
            title: const Text('WiFi auto-upload'),
            subtitle: const Text('The AutoBrain-Tripper dongle uploads '
                'completed trips to your logbook over WiFi automatically.'),
            value: _enabled,
            onChanged: _busy ? null : _setEnabled,
          ),
        ),
        DongleWifiSettings(
          enabled: _enabled,
          busy: _busy,
          config: _config,
          ssidController: _ssid,
          passController: _pass,
          onEnabledChanged: _setEnabled,
          onSaved: _onWifiSaved,
        ),
        DongleAccountLink(
          enabled: _enabled,
          busy: _busy,
          config: _config,
          linked: _linked,
          loadError: _loadError,
          vehicles: _vehicles,
          ssidController: _ssid,
          onCreateDevice: _createDevice,
          onPush: _push,
          onReLink: () {}, // TODO: implement re-link
        ),
        DongleFirmwareCard(
          enabled: _enabled,
          busy: _busy,
          linked: _linked,
          installed: _installed,
          latest: _latest,
          firmwareStatus: _firmwareStatus,
          onReadAndRefresh: _readAndRefresh,
          onApplyOta: _applyOta,
        ),
        DongleStatusMessages(
          busy: _busy,
          firmwareStatus: _firmwareStatus,
          status: _status,
        ),
      ],
    );
  }
}