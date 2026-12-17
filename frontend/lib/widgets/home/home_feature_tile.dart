import 'package:flutter/material.dart';

import '../../widgets/responsive.dart';

class HomeFeature {
  const HomeFeature(this.label, this.icon, this.color, this.screen);
  final String label;
  final IconData icon;
  final Color color;
  final Widget screen;
}

class HomeFeatureTile extends StatelessWidget {
  const HomeFeatureTile({required this.feature, super.key});
  final HomeFeature feature;

  @override
  Widget build(BuildContext context) {
    final isDesktop = context.isDesktop;
    final iconSize = isDesktop ? 22.0 : 24.0;
    final labelSize = isDesktop ? 12.0 : 13.0;
    return Material(
      color: Theme.of(context).colorScheme.surface,
      borderRadius: BorderRadius.circular(12),
      child: InkWell(
        borderRadius: BorderRadius.circular(12),
        onTap: () => Navigator.of(context).push(
          MaterialPageRoute(builder: (_) => feature.screen),
        ),
        child: Column(
          mainAxisAlignment: MainAxisAlignment.center,
          children: [
            Container(
              width: isDesktop ? 42 : 46,
              height: isDesktop ? 42 : 46,
              decoration: BoxDecoration(
                color: feature.color.withOpacity(0.14),
                shape: BoxShape.circle,
              ),
              child: Icon(feature.icon, color: feature.color, size: iconSize),
            ),
            SizedBox(height: isDesktop ? 4 : 6),
            Padding(
              padding: const EdgeInsets.symmetric(horizontal: 4),
              child: Text(feature.label,
                  maxLines: 1,
                  overflow: TextOverflow.ellipsis,
                  style: Theme.of(context).textTheme.bodySmall?.copyWith(
                      fontWeight: FontWeight.w600, fontSize: labelSize)),
            ),
          ],
        ),
      ),
    );
  }
}