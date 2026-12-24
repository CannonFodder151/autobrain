import 'package:flutter/material.dart';
import 'package:url_launcher/url_launcher.dart';

import '../services/dongle/adapter_diagnostics.dart';

class AdapterDiagnosticsBanner extends StatelessWidget {
  const AdapterDiagnosticsBanner({
    super.key,
    required this.result,
    this.onOpenPlaybook,
  });

  final AdapterDiagnosticResult result;
  final VoidCallback? onOpenPlaybook;

  @override
  Widget build(BuildContext context) {
    if (!result.hasWarnings) return const SizedBox.shrink();
    final scheme = Theme.of(context).colorScheme;
    final color = result.isKnownBad ? scheme.error : scheme.tertiary;
    return Container(
      padding: const EdgeInsets.all(12),
      decoration: BoxDecoration(
        color: color.withValues(alpha: 0.1),
        borderRadius: BorderRadius.circular(12),
        border: Border.all(color: color.withValues(alpha: 0.4)),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              Icon(Icons.warning_amber_rounded, color: color, size: 20),
              const SizedBox(width: 8),
              Expanded(
                child: Text(
                  result.isKnownBad
                      ? 'Known-bad adapter clone detected.'
                      : 'Adapter diagnostic warnings.',
                  style: TextStyle(fontWeight: FontWeight.w700, color: color),
                ),
              ),
            ],
          ),
          const SizedBox(height: 6),
          for (final w in result.warnings)
            Padding(
              padding: const EdgeInsets.only(left: 28, bottom: 2),
              child: Text(w, style: const TextStyle(fontSize: 12)),
            ),
          const SizedBox(height: 8),
          TextButton.icon(
            onPressed: onOpenPlaybook ?? _openPlaybook,
            icon: const Icon(Icons.open_in_new, size: 16),
            label: const Text('Open support playbook'),
          ),
        ],
      ),
    );
  }

  Future<void> _openPlaybook() async {
    final uri = Uri.parse(supportPlaybookUrl);
    if (await canLaunchUrl(uri)) {
      await launchUrl(uri, mode: LaunchMode.externalApplication);
    }
  }
}

Future<void> showDiagnosticsDialog(
  BuildContext context,
  AdapterDiagnosticResult result,
) async {
  if (!result.hasWarnings) return;
  await showDialog<void>(
    context: context,
    builder: (ctx) => AlertDialog(
      title: Text(result.isKnownBad
          ? 'Known-bad adapter clone'
          : 'Adapter diagnostics'),
      content: Column(
        mainAxisSize: MainAxisSize.min,
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          for (final w in result.warnings)
            Padding(
              padding: const EdgeInsets.only(bottom: 4),
              child: Text(w),
            ),
          const SizedBox(height: 8),
          Text('See the support playbook for troubleshooting.',
              style: Theme.of(ctx).textTheme.bodySmall),
        ],
      ),
      actions: [
        TextButton(
          onPressed: () => Navigator.of(ctx).pop(),
          child: const Text('Dismiss'),
        ),
        FilledButton(
          onPressed: () async {
            final uri = Uri.parse(supportPlaybookUrl);
            if (await canLaunchUrl(uri)) {
              await launchUrl(uri, mode: LaunchMode.externalApplication);
            }
            if (ctx.mounted) Navigator.of(ctx).pop();
          },
          child: const Text('Support playbook'),
        ),
      ],
    ),
  );
}