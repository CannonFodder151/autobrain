import 'package:flutter/material.dart';

class LicenseStatusCard extends StatelessWidget {
  const LicenseStatusCard({
    required this.profile,
    required this.iapMode,
    required this.trialAvailable,
    required this.trialDays,
    required this.maxVehicles,
    required this.busy,
    required this.onManage,
    super.key,
  });

  final Map<String, dynamic>? profile;
  final bool iapMode;
  final bool trialAvailable;
  final int trialDays;
  final int maxVehicles;
  final bool busy;
  final VoidCallback onManage;

  String? get _subStatus => profile?['subscription_status'] as String?;
  String? get _licenseStatus {
    final s = profile?['license_status'] as String?;
    if (s != null) return s;
    final sub = _subStatus;
    if (sub == 'active' || sub == 'trialing' || sub == 'past_due') return 'active';
    if (sub == 'incomplete' || sub == 'incomplete_expired' || sub == 'unpaid') {
      return 'pending';
    }
    return 'free';
  }

  bool get _hasSub => _licenseStatus == 'active';
  bool get _hasPending => _licenseStatus == 'pending';

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    final IconData icon;
    final String title;
    final String subtitle;
    final Color color;
    if (_hasSub) {
      icon = Icons.verified_user;
      color = Colors.green;
      title = 'Subscription active';
      subtitle = 'You have full access to AutoBrain. '
          '${iapMode ? 'Managed by App Store / Play Store.' : 'Managed by Stripe.'}';
    } else if (_hasPending) {
      icon = Icons.hourglass_top;
      color = Colors.orange;
      title = 'License pending';
      subtitle = 'Your licence payment has not been confirmed yet. '
          'Finish the checkout, or try upgrading again.';
    } else {
      icon = Icons.info_outline;
      color = Colors.blue;
      title = 'No active subscription';
      subtitle = '$maxVehicles vehicle, no AI. '
          'Upgrade for rego lookup and more vehicles.'
          '${trialAvailable ? ' Monthly plans start with a $_trialDays-day free trial.' : ''}';
    }
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(
              children: [
                Icon(icon, color: color),
                const SizedBox(width: 10),
                Expanded(
                  child: Text(title,
                      style: const TextStyle(fontWeight: FontWeight.w700)),
                ),
                if (_hasSub)
                  IconButton(
                    icon: const Icon(Icons.manage_accounts_outlined),
                    tooltip: 'Manage subscription',
                    onPressed: busy ? null : onManage,
                  ),
              ],
            ),
            const SizedBox(height: 4),
            Text(subtitle,
                style: Theme.of(context)
                    .textTheme
                    .bodySmall
                    ?.copyWith(color: scheme.onSurfaceVariant)),
          ],
        ),
      ),
    );
  }
}

class LicenseErrorState extends StatelessWidget {
  const LicenseErrorState({
    required this.error,
    required this.profile,
    required this.iapMode,
    required this.trialAvailable,
    required this.trialDays,
    required this.maxVehicles,
    required this.onRetry,
    super.key,
  });

  final String? error;
  final Map<String, dynamic>? profile;
  final bool iapMode;
  final bool trialAvailable;
  final int trialDays;
  final int maxVehicles;
  final VoidCallback onRetry;

  @override
  Widget build(BuildContext context) {
    return ListView(
      padding: const EdgeInsets.all(16),
      children: [
        LicenseStatusCard(
          profile: profile,
          iapMode: iapMode,
          trialAvailable: trialAvailable,
          trialDays: trialDays,
          maxVehicles: maxVehicles,
          busy: false,
          onManage: () {},
        ),
        const SizedBox(height: 20),
        Center(
          child: Column(
            children: [
              const Icon(Icons.error_outline, size: 48, color: Colors.grey),
              const SizedBox(height: 16),
              Text(error ?? 'Error loading plans'),
              const SizedBox(height: 16),
              FilledButton(onPressed: onRetry, child: const Text('Retry')),
            ],
          ),
        ),
      ],
    );
  }
}