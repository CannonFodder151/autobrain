import 'package:flutter/material.dart';
import 'package:in_app_purchase/in_app_purchase.dart';

class LicensePlanCard extends StatelessWidget {
  const LicensePlanCard({
    required this.plan,
    required this.iapMode,
    required this.yearly,
    required this.saleActive,
    required this.saleMonthly,
    required this.currency,
    required this.trialAvailable,
    required this.trialDays,
    required this.busy,
    required this.onCheckout,
    super.key,
  });

  final Map<String, dynamic> plan;
  final bool iapMode;
  final bool yearly;
  final bool saleActive;
  final int? saleMonthly;
  final String currency;
  final bool trialAvailable;
  final int trialDays;
  final bool busy;
  final Future<void> Function(String key, Map<String, dynamic> plan) onCheckout;

  String _fmt(int cents) {
    final whole = cents ~/ 100;
    final frac = (cents % 100).toString().padLeft(2, '0');
    final symbol = currency == 'aud' ? 'A\$' : '\$';
    return '$symbol$whole.$frac';
  }

  List<String> _featuresFor(String key) {
    return key == 'garage'
        ? const [
            '5 vehicles',
            'All AI features included',
            'Rego lookup',
            'Priority support',
          ]
        : const [
            '1 vehicle',
            'All AI features included',
            'Rego lookup',
          ];
  }

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    String key, name;
    int monthly, yearly;
    final isGarage;

    if (iapMode) {
      key = plan['plan'] as String? ?? 'enthusiast';
      name = key == 'garage' ? 'Garage' : 'Enthusiast';
      isGarage = key == 'garage';
      monthly = 1190;
      yearly = 11900;
    } else {
      key = plan['key'] as String;
      name = plan['name'] as String;
      monthly = plan['monthly'] as int? ?? 590;
      yearly = plan['yearly'] as int? ?? 5900;
      isGarage = key == 'garage';
    }
    final vehicles = isGarage ? 5 : 1;
    final showTrial = trialAvailable && !yearly;

    final String price;
    final String period;
    if (yearly) {
      price = _fmt(yearly);
      period = '/year';
    } else if (saleActive && saleMonthly != null) {
      price = _fmt(saleMonthly);
      period = '/month';
    } else {
      price = _fmt(monthly);
      period = '/month';
    }

    return Card(
      shape: isGarage
          ? RoundedRectangleBorder(
              borderRadius: BorderRadius.circular(16),
              side: BorderSide(color: scheme.primary, width: 2),
            )
          : null,
      child: Padding(
        padding: const EdgeInsets.all(18),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(
              children: [
                Expanded(
                  child: Text(name,
                      style: Theme.of(context)
                          .textTheme
                          .titleMedium
                          ?.copyWith(fontWeight: FontWeight.w800)),
                ),
                if (isGarage)
                  Chip(
                    label: const Text('Most popular'),
                    labelStyle: TextStyle(color: scheme.primary, fontSize: 12),
                    side: BorderSide(color: scheme.primary),
                    backgroundColor: scheme.primary.withOpacity(0.1),
                  ),
              ],
            ),
            const SizedBox(height: 8),
            Row(
              crossAxisAlignment: CrossAxisAlignment.baseline,
              textBaseline: TextBaseline.alphabetic,
              children: [
                Text(price,
                    style: TextStyle(
                        fontSize: 32,
                        fontWeight: FontWeight.w800,
                        color: scheme.primary)),
                const SizedBox(width: 4),
                Text(period,
                    style: TextStyle(color: scheme.onSurfaceVariant)),
                if (showTrial) ...[
                  const SizedBox(width: 8),
                  Chip(
                    label: Text('$_trialDays days free'),
                    labelStyle: TextStyle(color: Colors.green.shade800),
                    visualDensity: VisualDensity.compact,
                    side: BorderSide(color: Colors.green.shade400),
                    backgroundColor: Colors.green.withOpacity(0.08),
                  ),
                ],
                if (saleActive && saleMonthly != null && !yearly) ...[
                  const SizedBox(width: 8),
                  Text(_fmt(monthly),
                      style: TextStyle(
                        color: scheme.onSurfaceVariant,
                        decoration: TextDecoration.lineThrough,
                      )),
                  const SizedBox(width: 6),
                  Chip(
                    label: const Text('40% off'),
                    labelStyle: TextStyle(color: Colors.green.shade800),
                    visualDensity: VisualDensity.compact,
                    side: BorderSide(color: Colors.green.shade400),
                    backgroundColor: Colors.green.withOpacity(0.08),
                  ),
                ],
              ],
            ),
            const SizedBox(height: 4),
            Text('$vehicles vehicle${vehicles == 1 ? '' : 's'}',
                style: Theme.of(context).textTheme.bodySmall),
            if (showTrial)
              Text(
                'Free for $_trialDays days, then billed monthly. '
                'Cancel any time during the trial.',
                style: Theme.of(context).textTheme.bodySmall,
              ),
            const SizedBox(height: 12),
            ..._featuresFor(key).map(
              (f) => Padding(
                padding: const EdgeInsets.symmetric(vertical: 3),
                child: Row(
                  children: [
                    Icon(Icons.check_circle,
                        size: 18, color: scheme.primary),
                    const SizedBox(width: 8),
                    Expanded(child: Text(f)),
                  ],
                ),
              ),
            ),
            const SizedBox(height: 16),
            SizedBox(
              width: double.infinity,
              child: FilledButton(
                onPressed: busy ? null : () => onCheckout(key, plan),
                child: Text(iapMode
                    ? (showTrial
                        ? 'Start your $_trialDays-day free trial'
                        : 'Buy from Store')
                    : showTrial
                        ? 'Start your $_trialDays-day free trial'
                        : 'Upgrade to $name'),
              ),
            ),
          ],
        ),
      ),
    );
  }
}