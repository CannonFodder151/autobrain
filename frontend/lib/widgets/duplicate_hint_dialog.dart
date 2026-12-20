/// Non-blocking duplicate hints before saving a manual service/fuel record.
library;

import 'package:flutter/material.dart';

import '../core/connectivity_service.dart';
import '../core/models.dart';
import '../services/ingestion_api.dart';

/// Returns true when the save may proceed (no duplicates, hint lookup failed,
/// or the user chose "Save anyway"). Returns false only when the user cancels.
Future<bool> showDuplicateWarningIfAny({
  required BuildContext context,
  required IngestionApi api,
  required String vehicleId,
  required String kind,
  String? date,
  double? total,
  int? odometerKm,
}) async {
  if (!ConnectivityService.instance.isOnline) return true;
  List<DuplicateCandidate> candidates;
  try {
    candidates = await api.duplicateHints(
      vehicleId,
      kind: kind,
      date: date,
      total: total,
      odometerKm: odometerKm,
    );
  } catch (_) {
    return true;
  }
  if (candidates.isEmpty || !context.mounted) return true;
  final proceed = await showDialog<bool>(
    context: context,
    builder: (ctx) => AlertDialog(
      title: const Text('Possible duplicate'),
      content: SizedBox(
        width: double.maxFinite,
        child: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(candidates.length == 1
                ? 'This looks similar to an existing record:'
                : 'This looks similar to ${candidates.length} existing records:'),
            const SizedBox(height: 8),
            ConstrainedBox(
              constraints: const BoxConstraints(maxHeight: 260),
              child: ListView.separated(
                shrinkWrap: true,
                itemCount: candidates.length,
                separatorBuilder: (_, __) => const Divider(height: 1),
                itemBuilder: (_, i) {
                  final c = candidates[i];
                  final title =
                      c.summary.isEmpty ? 'Existing record' : c.summary;
                  final detail = c.detailLine;
                  return ListTile(
                    dense: true,
                    contentPadding: EdgeInsets.zero,
                    leading: const Icon(Icons.warning_amber_rounded,
                        color: Colors.orange),
                    title: Text(title),
                    subtitle: detail.isEmpty ? null : Text(detail),
                  );
                },
              ),
            ),
            const SizedBox(height: 8),
            const Text(
              'You can go back to review the existing record, or save this one anyway.',
              style: TextStyle(fontSize: 12),
            ),
          ],
        ),
      ),
      actions: [
        TextButton(
          onPressed: () => Navigator.pop(ctx, false),
          child: const Text('Cancel'),
        ),
        FilledButton(
          onPressed: () => Navigator.pop(ctx, true),
          child: const Text('Save anyway'),
        ),
      ],
    ),
  );
  return proceed == true;
}
