import 'package:flutter/material.dart';
import 'package:intl/intl.dart';
import 'package:provider/provider.dart';

import '../../core/api_client.dart';
import '../../core/auth_state.dart';
import '../../core/config.dart';
import '../../core/models.dart';
import '../../services/dongle/dongle_api.dart';
import '../../services/dongle/dongle_settings.dart';

class DongleAccountLink extends StatelessWidget {
  const DongleAccountLink({
    required this.enabled,
    required this.busy,
    required this.config,
    required this.linked,
    required this.loadError,
    required this.vehicles,
    required this.ssidController,
    required this.onCreateDevice,
    required this.onPush,
    required this.onReLink,
    super.key,
  });

  final bool enabled;
  final bool busy;
  final DongleConfig config;
  final DongleDevice? linked;
  final String? loadError;
  final List<Vehicle> vehicles;
  final TextEditingController ssidController;
  final VoidCallback onCreateDevice;
  final VoidCallback onPush;
  final VoidCallback onReLink;

  String? get _lastSeenLabel {
    final lastSeen = linked?.lastSeenAt;
    if (lastSeen == null) return null;
    return DateFormat('d MMM yyyy, h:mm a').format(lastSeen.toLocal());
  }

  String? _apiUrlForSelfHosted() =>
      AppConfig.apiBase == AppConfig.hostedApi ? null : AppConfig.apiBase;

  @override
  Widget build(BuildContext context) {
    if (!enabled) return const SizedBox.shrink();

    return Card(
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text('Dongle account link',
                style: Theme.of(context).textTheme.titleSmall),
            const SizedBox(height: 8),
            if (linked == null)
              Text(loadError ??
                  'No dongle linked yet. Create one to '
                      'receive its one-time API key.')
            else ...[
              ListTile(
                contentPadding: EdgeInsets.zero,
                leading: const Icon(Icons.settings_input_antenna),
                title: Text(linked!.name),
                subtitle: Text('Last upload: '
                    '${_lastSeenLabel ?? 'never'}'),
                trailing: const Icon(Icons.chevron_right),
              ),
            ],
            const SizedBox(height: 8),
            Row(
              children: [
                FilledButton.tonalIcon(
                  onPressed: busy ? null : onCreateDevice,
                  icon: const Icon(Icons.add_link),
                  label: Text(linked == null
                      ? 'Link dongle'
                      : 'Add another dongle'),
                ),
                if (linked != null) ...[
                  const SizedBox(width: 8),
                  FilledButton.tonalIcon(
                    onPressed: busy ? null : onPush,
                    icon: const Icon(Icons.bluetooth),
                    label: Text(config.provisionable &&
                            ssidController.text.trim().isNotEmpty
                        ? 'Sync now'
                        : 'Push credentials'),
                  ),
                ],
              ],
            ),
            const SizedBox(height: 8),
            const Text(
                'Trips queue on the dongle and upload over WiFi — '
                'no phone needed on the road.',
                style: TextStyle(fontSize: 12)),
          ],
        ),
      ),
    );
  }
}