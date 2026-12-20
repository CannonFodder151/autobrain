import 'package:flutter/material.dart';

import '../design_system/design_system.dart';
import '../core/models.dart';

/// AUT-2415 — Inline rego status badge + expiry line. Renders nothing when
/// the vehicle has no rego data (forward-compatible with AUT-2414 nightly
/// job). [premium] controls whether the badge renders for free accounts
/// (gated behind premium per acceptance criteria).
class RegoStatusBadge extends StatelessWidget {
  const RegoStatusBadge({
    super.key,
    required this.vehicle,
    required this.premium,
    this.dense = false,
  });

  final Vehicle vehicle;
  final bool premium;
  final bool dense;

  static const _validTokens = {'valid', 'registered', 'current', 'active'};

  bool _isValid(String status) =>
      _validTokens.contains(status.toLowerCase().trim());

  @override
  Widget build(BuildContext context) {
    if (!vehicle.hasRegoData || !premium) return const SizedBox.shrink();

    final valid = _isValid(vehicle.regoStatus!);
    final expiry = vehicle.formattedRegoExpiry;
    final scheme = Theme.of(context).colorScheme;

    final bgColor = valid ? AppColors.success : AppColors.error;
    final label = valid ? 'Rego valid' : 'Rego expired';
    final icon = valid ? Icons.verified : Icons.error_outline;

    if (dense) {
      return Wrap(
        spacing: AppSpacing.sm,
        runSpacing: AppSpacing.xs,
        crossAxisAlignment: WrapCrossAlignment.center,
        children: [
          AppChip(
            label: Text(label),
            variant: AppChipVariant.filter,
            backgroundColor: bgColor,
            labelStyle: AppTypography.labelSmall.copyWith(
              color: Colors.white,
              fontSize: 11,
            ),
            avatar: Icon(icon, size: 14, color: Colors.white),
            padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 4),
            shape: RoundedRectangleBorder(
              borderRadius: BorderRadius.circular(AppBorderRadius.pill),
            ),
          ),
          if (expiry != null)
            Text(
              'Expires: $expiry',
              style: AppTypography.bodySmall.copyWith(
                color: scheme.onSurfaceVariant,
                fontWeight: FontWeight.w500,
              ),
            ),
        ],
      );
    }

    return Padding(
      padding: const EdgeInsets.only(top: AppSpacing.xs),
      child: Wrap(
        spacing: AppSpacing.sm,
        runSpacing: AppSpacing.xs,
        crossAxisAlignment: WrapCrossAlignment.center,
        children: [
          AppChip(
            label: Text(label),
            variant: AppChipVariant.filter,
            backgroundColor: bgColor,
            labelStyle: AppTypography.labelMedium.copyWith(
              color: Colors.white,
            ),
            avatar: Icon(icon, size: 16, color: Colors.white),
            padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 5),
            shape: RoundedRectangleBorder(
              borderRadius: BorderRadius.circular(AppBorderRadius.pill),
            ),
          ),
          if (expiry != null)
            Text(
              'Expires: $expiry',
              style: AppTypography.bodyMedium.copyWith(
                color: scheme.onSurfaceVariant,
                fontWeight: FontWeight.w500,
              ),
            ),
        ],
      ),
    );
  }
}