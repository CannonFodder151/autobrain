import 'package:flutter/material.dart';

import '../../services/dongle/dongle_firmware_api.dart';

class DongleFirmwareCard extends StatelessWidget {
  const DongleFirmwareCard({
    required this.enabled,
    required this.busy,
    required this.linked,
    required this.installed,
    required this.latest,
    required this.firmwareStatus,
    required this.onReadAndRefresh,
    required this.onApplyOta,
    super.key,
  });

  final bool enabled;
  final bool busy;
  final DongleDevice? linked;
  final DongleInstalledFirmware? installed;
  final DongleFirmwareVersion? latest;
  final String? firmwareStatus;
  final VoidCallback onReadAndRefresh;
  final VoidCallback onApplyOta;

  @override
  Widget build(BuildContext context) {
    if (!enabled || linked == null) return const SizedBox.shrink();

    return Card(
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text('Firmware',
                style: Theme.of(context).textTheme.titleSmall),
            const SizedBox(height: 8),
            if (installed == null)
              const Text('Connect the dongle to read its firmware '
                  'version, model and serial number.')
            else ...[
              _FwRow(label: 'Model', value: installed!.model),
              _FwRow(label: 'Firmware', value: installed!.firmwareVersion),
              _FwRow(label: 'Serial', value: installed!.serialNumber),
              const SizedBox(height: 8),
              if (latest != null) ...[
                if (latest!.version != installed!.firmwareVersion)
                  Text('Update available: ${latest!.version}',
                      style: TextStyle(
                          color: Theme.of(context).colorScheme.primary,
                          fontWeight: FontWeight.bold)),
                if (latest!.version == installed!.firmwareVersion)
                  const Text('Up to date'),
              ] else
                const Text('No firmware release published yet.'),
            ],
            const SizedBox(height: 12),
            Wrap(
              spacing: 8,
              children: [
                FilledButton.tonalIcon(
                  onPressed: busy ? null : onReadAndRefresh,
                  icon: const Icon(Icons.bluetooth_searching),
                  label: const Text('Read firmware info'),
                ),
                if (installed != null &&
                    latest != null &&
                    latest!.version != installed!.firmwareVersion)
                  FilledButton.icon(
                    onPressed: busy ? null : onApplyOta,
                    icon: const Icon(Icons.system_update),
                    label: const Text('Update firmware'),
                  ),
              ],
            ),
          ],
        ),
      ),
    );
  }
}

class _FwRow extends StatelessWidget {
  const _FwRow({required this.label, required this.value});
  final String label;
  final String value;

  @override
  Widget build(BuildContext context) {
    final empty = value.isEmpty;
    return Padding(
      padding: const EdgeInsets.only(bottom: 4),
      child: Row(
        children: [
          Text('$label: ',
              style: TextStyle(
                  fontWeight: FontWeight.w500,
                  color: Theme.of(context).colorScheme.onSurfaceVariant)),
          Expanded(
            child: Text(
              empty ? '— not reported' : value,
              overflow: TextOverflow.ellipsis,
              style: empty
                  ? TextStyle(
                      fontStyle: FontStyle.italic,
                      color: Theme.of(context)
                          .colorScheme
                          .onSurfaceVariant
                          .withOpacity(0.5))
                  : null,
            ),
          ),
        ],
      ),
    );
  }
}