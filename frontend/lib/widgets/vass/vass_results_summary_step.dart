import 'package:flutter/material.dart';

import '../../core/models.dart';
import '../pdf_viewer_screen.dart';
import '../../services/vass/vass_api.dart';

class VassResultsSummaryStep extends StatelessWidget {
  const VassResultsSummaryStep({
    required this.precheck,
    required this.results,
    required this.jurisdiction,
    required this.onGeneratePack,
    super.key,
  });

  final VassPrecheck? precheck;
  final List<VassComplianceResult> results;
  final VassJurisdiction jurisdiction;
  final VoidCallback? onGeneratePack;

  @override
  Widget build(BuildContext context) {
    if (results.isEmpty) {
      return const Center(
        child: Text('No results yet. Run the compliance check first.'),
      );
    }

    final passed = results.where((r) => r.status == VassComplianceStatus.pass).length;
    final failed = results.where((r) => r.status == VassComplianceStatus.fail).length;
    final conditional = results.where((r) => r.status == VassComplianceStatus.conditional).length;
    final total = results.length;
    final score = total > 0 ? (passed / total * 100).round() : 0;

    final scoreColor = score >= 80
        ? Colors.green
        : score >= 50
            ? Colors.orange
            : Colors.red;

    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        // Score card
        Container(
          padding: const EdgeInsets.all(20),
          decoration: BoxDecoration(
            color: scoreColor.withValues(alpha: 0.1),
            borderRadius: BorderRadius.circular(16),
            border: Border.all(color: scoreColor.withValues(alpha: 0.3)),
          ),
          child: Row(
            children: [
              SizedBox(
                width: 80,
                height: 80,
                child: Stack(
                  alignment: Alignment.center,
                  children: [
                    SizedBox(
                      width: 80,
                      height: 80,
                      child: CircularProgressIndicator(
                        value: score / 100,
                        strokeWidth: 8,
                        backgroundColor: scoreColor.withValues(alpha: 0.15),
                        valueColor: AlwaysStoppedAnimation(scoreColor),
                      ),
                    ),
                    Text(
                      '$score%',
                      style: TextStyle(
                        fontSize: 20,
                        fontWeight: FontWeight.w800,
                        color: scoreColor,
                      ),
                    ),
                  ],
                ),
              ),
              const SizedBox(width: 16),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      'Compliance Score',
                      style: Theme.of(context).textTheme.titleMedium?.copyWith(
                        fontWeight: FontWeight.w700,
                      ),
                    ),
                    const SizedBox(height: 4),
                    Text(
                      '$total modification(s) checked in ${jurisdiction.name}',
                      style: TextStyle(
                        color: Theme.of(context).colorScheme.onSurfaceVariant,
                        fontSize: 13,
                      ),
                    ),
                  ],
                ),
              ),
            ],
          ),
        ),
        const SizedBox(height: 16),
        // Summary chips
        Row(
          children: [
            _ResultChip(label: 'Pass', count: passed, color: Colors.green),
            const SizedBox(width: 8),
            _ResultChip(label: 'Conditional', count: conditional, color: Colors.orange),
            const SizedBox(width: 8),
            _ResultChip(label: 'Fail', count: failed, color: Colors.red),
          ],
        ),
        const SizedBox(height: 20),
        Text(
          'Results',
          style: Theme.of(context).textTheme.titleMedium?.copyWith(
            fontWeight: FontWeight.w700,
          ),
        ),
        const SizedBox(height: 8),
        ...results.map((r) => _ComplianceResultCard(result: r)),
        const SizedBox(height: 16),
        // Generate PDF pack
        if (onGeneratePack != null)
          SizedBox(
            width: double.infinity,
            child: FilledButton.tonalIcon(
              onPressed: onGeneratePack,
              icon: const Icon(Icons.picture_as_pdf, size: 20),
              label: const Text('Generate Compliance Pack (PDF)'),
            ),
          ),
      ],
    );
  }
}

class _ResultChip extends StatelessWidget {
  const _ResultChip({required this.label, required this.count, required this.color});
  final String label;
  final int count;
  final Color color;

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 8),
      decoration: BoxDecoration(
        color: color.withValues(alpha: 0.1),
        borderRadius: BorderRadius.circular(20),
        border: Border.all(color: color.withValues(alpha: 0.3)),
      ),
      child: Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          Container(
            width: 8,
            height: 8,
            decoration: BoxDecoration(color: color, shape: BoxShape.circle),
          ),
          const SizedBox(width: 6),
          Text(
            '$count $label',
            style: TextStyle(
              fontSize: 13,
              fontWeight: FontWeight.w600,
              color: color,
            ),
          ),
        ],
      ),
    );
  }
}

class _ComplianceResultCard extends StatelessWidget {
  const _ComplianceResultCard({required this.result});
  final VassComplianceResult result;

  Color _statusColor(VassComplianceStatus status) {
    switch (status) {
      case VassComplianceStatus.pass: return Colors.green;
      case VassComplianceStatus.fail: return Colors.red;
      case VassComplianceStatus.conditional: return Colors.orange;
      case VassComplianceStatus.pending: return Colors.grey;
      case VassComplianceStatus.na: return Colors.grey;
    }
  }

  IconData _statusIcon(VassComplianceStatus status) {
    switch (status) {
      case VassComplianceStatus.pass: return Icons.check_circle;
      case VassComplianceStatus.fail: return Icons.cancel;
      case VassComplianceStatus.conditional: return Icons.warning_amber;
      case VassComplianceStatus.pending: return Icons.hourglass_empty;
      case VassComplianceStatus.na: return Icons.remove_circle_outline;
    }
  }

  @override
  Widget build(BuildContext context) {
    final color = _statusColor(result.status);
    final refs = [
      ...result.adrReferences,
      ...result.vsbReferences,
      ...result.vsb6References,
    ];

    return Card(
      margin: const EdgeInsets.only(bottom: 8),
      child: Padding(
        padding: const EdgeInsets.all(12),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(
              children: [
                Icon(_statusIcon(result.status), color: color, size: 20),
                const SizedBox(width: 8),
                Expanded(
                  child: Text(
                    result.modificationName,
                    style: const TextStyle(fontWeight: FontWeight.w700),
                  ),
                ),
                Container(
                  padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 4),
                  decoration: BoxDecoration(
                    color: color.withValues(alpha: 0.1),
                    borderRadius: BorderRadius.circular(8),
                  ),
                  child: Text(
                    result.status.displayName,
                    style: TextStyle(
                      fontSize: 11,
                      fontWeight: FontWeight.w700,
                      color: color,
                    ),
                  ),
                ),
              ],
            ),
            if (refs.isNotEmpty) ...[
              const SizedBox(height: 8),
              Wrap(
                spacing: 6,
                runSpacing: 4,
                children: refs.map((ref) => Container(
                  padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 3),
                  decoration: BoxDecoration(
                    color: Theme.of(context).colorScheme.surfaceContainerHighest,
                    borderRadius: BorderRadius.circular(6),
                  ),
                  child: Text(
                    ref,
                    style: const TextStyle(fontSize: 11, fontWeight: FontWeight.w600),
                  ),
                )).toList(),
              ),
            ],
            if (result.notes != null && result.notes!.isNotEmpty) ...[
              const SizedBox(height: 8),
              Text(
                result.notes!,
                style: TextStyle(
                  fontSize: 13,
                  color: Theme.of(context).colorScheme.onSurfaceVariant,
                  height: 1.4,
                ),
              ),
            ],
          ],
        ),
      ),
    );
  }
}