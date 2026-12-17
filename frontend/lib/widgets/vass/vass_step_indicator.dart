import 'package:flutter/material.dart';

class VassStepIndicator extends StatelessWidget {
  const VassStepIndicator({required this.currentStep, required this.totalSteps, super.key});
  final int currentStep;
  final int totalSteps;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    final labels = ['Vehicle', 'Details', 'Mods', 'Results'];
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 12),
      child: Row(
        children: List.generate(totalSteps, (i) {
          final isActive = i <= currentStep;
          final isCurrent = i == currentStep;
          return Expanded(
            child: Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                Row(
                  children: [
                    Container(
                      width: 28,
                      height: 28,
                      decoration: BoxDecoration(
                        color: isActive
                            ? scheme.primary
                            : scheme.surfaceContainerHighest,
                        shape: BoxShape.circle,
                        border: isCurrent
                            ? Border.all(color: scheme.primary, width: 2)
                            : null,
                      ),
                      child: Center(
                        child: i < currentStep
                            ? Icon(Icons.check, size: 16, color: scheme.onPrimary)
                            : Text(
                                '${i + 1}',
                                style: TextStyle(
                                  color: isActive
                                      ? scheme.onPrimary
                                      : scheme.onSurfaceVariant,
                                  fontSize: 12,
                                  fontWeight: FontWeight.w700,
                                ),
                              ),
                      ),
                    ),
                    if (i < totalSteps - 1)
                      Expanded(
                        child: Container(
                          height: 2,
                          color: i < currentStep
                              ? scheme.primary
                              : scheme.surfaceContainerHighest,
                        ),
                      ),
                  ],
                ),
                const SizedBox(height: 4),
                Text(
                  labels[i],
                  style: TextStyle(
                    fontSize: 11,
                    fontWeight: isCurrent ? FontWeight.w700 : FontWeight.w500,
                    color: isActive
                        ? scheme.onSurface
                        : scheme.onSurfaceVariant,
                  ),
                ),
              ],
            ),
          );
        }),
      ),
    );
  }
}