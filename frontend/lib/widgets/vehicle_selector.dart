import 'package:flutter/material.dart';

import '../design_system/design_system.dart';
import '../core/models.dart';

class VehicleSelector extends StatelessWidget {
  const VehicleSelector({
    super.key,
    required this.vehicles,
    required this.selected,
    required this.onChanged,
    required this.onManage,
  });

  final List<Vehicle> vehicles;
  final Vehicle? selected;
  final ValueChanged<Vehicle> onChanged;
  final VoidCallback onManage;

  @override
  Widget build(BuildContext context) {
    return Row(
      children: [
        Expanded(
          child: vehicles.isEmpty
              ? AppCard(
                  variant: AppCardVariant.outlined,
                  padding: const EdgeInsets.all(AppSpacing.md),
                  child: Row(
                    children: [
                      Icon(
                        Icons.directions_car,
                        color: Theme.of(context).colorScheme.onSurfaceVariant,
                      ),
                      const SizedBox(width: AppSpacing.sm),
                      Text(
                        'No vehicles yet',
                        style: AppTypography.bodyMedium.copyWith(
                          color: Theme.of(context).colorScheme.onSurfaceVariant,
                        ),
                      ),
                    ],
                  ),
                )
              : AppSelectField<Vehicle>(
                  items: [
                    for (final v in vehicles)
                      DropdownMenuItem(
                        value: v,
                        child: Text(v.dropdownLabel),
                      ),
                  ],
                  value: selected,
                  label: const Text('Vehicle'),
                  variant: AppInputVariant.outlined,
                  onChanged: (v) {
                    if (v != null) onChanged(v);
                  },
                ),
        ),
        const SizedBox(width: AppSpacing.sm),
        AppIconButton(
          onPressed: onManage,
          icon: const Icon(Icons.add),
          variant: AppButtonVariant.tonal,
          semanticLabel: 'Manage vehicles',
          tooltip: 'Manage vehicles',
        ),
      ],
    );
  }
}