/// A subtle chip shown when the screen is rendering cached/stale data.
library;

import 'package:flutter/material.dart';

import '../design_system/design_system.dart';

class StaleHint extends StatelessWidget {
  const StaleHint({super.key, required this.isStale, required this.isOffline});
  final bool isStale;
  final bool isOffline;

  @override
  Widget build(BuildContext context) {
    if (!isStale && !isOffline) return const SizedBox.shrink();
    final label = isOffline ? 'Offline — showing cached data' : 'Showing cached data';
    final icon = isOffline ? Icons.wifi_off_outlined : Icons.refresh_outlined;
    final color = isOffline ? AppColors.warning : AppColors.primary;

    return Padding(
      padding: const EdgeInsets.symmetric(horizontal: AppSpacing.md, vertical: AppSpacing.xs),
      child: AppChip(
        label: Text(label),
        variant: AppChipVariant.filter,
        backgroundColor: color.withOpacity(0.16),
        labelStyle: AppTypography.labelSmall.copyWith(
          color: color,
          fontSize: 11,
        ),
        avatar: Icon(icon, size: 14, color: color),
        padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 2),
        shape: RoundedRectangleBorder(
          borderRadius: BorderRadius.circular(AppBorderRadius.pill),
        ),
      ),
    );
  }
}