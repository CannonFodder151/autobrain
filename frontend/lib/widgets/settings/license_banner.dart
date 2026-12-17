import 'package:flutter/material.dart';

class LicenseIapBanner extends StatelessWidget {
  const LicenseIapBanner({super.key});

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    return Container(
      padding: const EdgeInsets.all(14),
      decoration: BoxDecoration(
        color: scheme.primary.withOpacity(0.1),
        borderRadius: BorderRadius.circular(12),
        border: Border.all(color: scheme.primary),
      ),
      child: Row(
        children: [
          Icon(Icons.storefront, color: scheme.primary),
          const SizedBox(width: 10),
          Expanded(
            child: Text(
              'Upgrade through the App Store or Play Store. '
              'Manage your subscription in your device settings.',
              style: Theme.of(context).textTheme.bodyMedium,
            ),
          ),
        ],
      ),
    );
  }
}

class LicenseSaleBanner extends StatelessWidget {
  const LicenseSaleBanner({required this.code, super.key});
  final String code;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    return Container(
      padding: const EdgeInsets.all(14),
      decoration: BoxDecoration(
        color: scheme.primary.withOpacity(0.1),
        borderRadius: BorderRadius.circular(12),
        border: Border.all(color: scheme.primary),
      ),
      child: Row(
        children: [
          Icon(Icons.local_fire_department, color: scheme.primary),
          const SizedBox(width: 10),
          Expanded(
            child: Text(
              'Early-adopter sale — 40% off your first 3 months. '
              'First 100 subscribers only.',
              style: Theme.of(context).textTheme.bodyMedium,
            ),
          ),
        ],
      ),
    );
  }
}

class LicensePromoField extends StatelessWidget {
  const LicensePromoField({
    required this.controller,
    required this.saleCode,
    required this.saleActive,
    super.key,
  });

  final TextEditingController controller;
  final String saleCode;
  final bool saleActive;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    final entered = controller.text.trim().toUpperCase();
    final code = saleCode.toUpperCase();
    final matches = entered.isNotEmpty && entered == code;
    return TextField(
      controller: controller,
      textCapitalization: TextCapitalization.characters,
      inputFormatters: [
        FilteringTextInputFormatter.allow(RegExp(r'[a-zA-Z0-9]')),
      ],
      decoration: InputDecoration(
        labelText: 'Promo code',
        hintText: 'e.g. $code',
        border: const OutlineInputBorder(),
        isDense: true,
        suffixIcon: matches
            ? Icon(Icons.check_circle, color: Colors.green.shade600)
            : null,
        helperText: matches
            ? '40% off your first 3 months applied at checkout'
            : 'Applied automatically at checkout when entered.',
        helperStyle: TextStyle(
          color: matches ? Colors.green.shade700 : scheme.onSurfaceVariant,
          fontSize: 12,
        ),
      ),
    );
  }
}