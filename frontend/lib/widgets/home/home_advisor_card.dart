import 'package:flutter/material.dart';

import '../../core/auth_state.dart';
import '../../screens/advisor/overview_screen.dart';

class HomeOwnershipAdvisorLaunchCard extends StatelessWidget {
  const HomeOwnershipAdvisorLaunchCard({required this.vehicle, super.key});
  final Vehicle vehicle;

  static const _modules = <_ModuleChipData>[
    _ModuleChipData('Value', Icons.sell, Color(0xFF059669)),
    _ModuleChipData('Replace', Icons.swap_horiz, Color(0xFF2563EB)),
    _ModuleChipData('Upgrade', Icons.upgrade, Color(0xFF7C3AED)),
    _ModuleChipData('Finance', Icons.calculate, Color(0xFF0B6B6A)),
    _ModuleChipData('Dream', Icons.star, Color(0xFFDB2777)),
    _ModuleChipData('AI', Icons.psychology, Color(0xFF0891B2)),
  ];

  @override
  Widget build(BuildContext context) {
    return Material(
      color: const Color(0xFF6366F1),
      borderRadius: BorderRadius.circular(20),
      child: InkWell(
        borderRadius: BorderRadius.circular(20),
        onTap: () => Navigator.of(context).push(
          MaterialPageRoute(
            builder: (_) => AdvisorOverviewScreen(vehicleId: vehicle.id),
          ),
        ),
        child: Padding(
          padding: const EdgeInsets.all(18),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Row(
                children: [
                  Container(
                    width: 44,
                    height: 44,
                    decoration: const BoxDecoration(
                      color: Color(0x2FFFFFFF),
                      shape: BoxShape.circle,
                    ),
                    child: const Icon(Icons.insights,
                        color: Colors.white, size: 24),
                  ),
                  const SizedBox(width: 12),
                  const Expanded(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(
                          'Ownership Advisor',
                          style: TextStyle(
                            color: Colors.white,
                            fontSize: 20,
                            fontWeight: FontWeight.w800,
                          ),
                        ),
                        Text(
                          'Live now',
                          style: TextStyle(
                            color: Color(0xFFE0E7FF),
                            fontSize: 12,
                            fontWeight: FontWeight.w600,
                            letterSpacing: 0.4,
                          ),
                        ),
                      ],
                    ),
                  ),
                  const Icon(Icons.arrow_forward,
                      color: Colors.white, size: 20),
                ],
              ),
              const SizedBox(height: 12),
              const Text(
                'What should you do with your car? Value, replace, upgrade, '
                'finance, dream — six answers, one screen. Deterministic '
                'where possible, AI only for the final call.',
                style: TextStyle(color: Colors.white, fontSize: 13, height: 1.35),
              ),
              const SizedBox(height: 14),
              Wrap(
                spacing: 8,
                runSpacing: 8,
                children: [
                  for (final m in _modules) _ModuleChip(data: m),
                ],
              ),
            ],
          ),
        ),
      ),
    );
  }
}

class _ModuleChipData {
  const _ModuleChipData(this.label, this.icon, this.color);
  final String label;
  final IconData icon;
  final Color color;
}

class _ModuleChip extends StatelessWidget {
  const _ModuleChip({required this.data, super.key});
  final _ModuleChipData data;

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 6),
      decoration: BoxDecoration(
        color: Colors.white.withOpacity(0.18),
        borderRadius: BorderRadius.circular(999),
      ),
      child: Row(
        mainAxisSize: MainAxisSize.min,
        children: [
          Icon(data.icon, color: Colors.white, size: 14),
          const SizedBox(width: 6),
          Text(
            data.label,
            style: const TextStyle(
              color: Colors.white,
              fontSize: 12,
              fontWeight: FontWeight.w700,
            ),
          ),
        ],
      ),
    );
  }
}