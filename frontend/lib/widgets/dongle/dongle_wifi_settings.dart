import 'package:flutter/material.dart';

import '../../services/dongle/dongle_settings.dart';

class DongleWifiSettings extends StatelessWidget {
  const DongleWifiSettings({
    required this.enabled,
    required this.busy,
    required this.config,
    required this.ssidController,
    required this.passController,
    required this.onEnabledChanged,
    required this.onSaved,
    super.key,
  });

  final bool enabled;
  final bool busy;
  final DongleConfig config;
  final TextEditingController ssidController;
  final TextEditingController passController;
  final ValueChanged<bool> onEnabledChanged;
  final VoidCallback onSaved;

  @override
  Widget build(BuildContext context) {
    if (!enabled) return const SizedBox.shrink();

    return Card(
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text('Home WiFi network',
                style: Theme.of(context).textTheme.titleSmall),
            const SizedBox(height: 12),
            TextField(
              controller: ssidController,
              enabled: !busy,
              // Firmware buffers ssid[33] and truncates silently
              // (AUT-968 F3); cap at the 802.11 limit here.
              maxLength: 32,
              decoration: const InputDecoration(
                labelText: 'WiFi name (SSID)',
                prefixIcon: Icon(Icons.wifi),
              ),
            ),
            const SizedBox(height: 8),
            TextField(
              controller: passController,
              enabled: !busy,
              obscureText: true,
              // WPA2 passphrase cap (firmware pass[64]).
              maxLength: 63,
              decoration: const InputDecoration(
                labelText: 'WiFi password',
                prefixIcon: Icon(Icons.password),
              ),
            ),
            const SizedBox(height: 8),
            Align(
              alignment: AlignmentDirectional.centerEnd,
              child: FilledButton(
                onPressed: busy ? null : onSaved,
                child: const Text('Save WiFi'),
              ),
            ),
          ],
        ),
      ),
    );
  }
}