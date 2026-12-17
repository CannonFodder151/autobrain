import 'package:flutter/material.dart';

class HomeErrorView extends StatelessWidget {
  const HomeErrorView({
    required this.message,
    required this.sessionExpired,
    required this.onLogout,
    required this.onRetry,
    super.key,
  });
  final String message;
  final bool sessionExpired;
  final VoidCallback onLogout;
  final VoidCallback onRetry;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    return Center(
      child: Padding(
        padding: const EdgeInsets.all(24),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            Icon(Icons.error_outline, size: 48, color: scheme.error),
            const SizedBox(height: 12),
            Text(message, textAlign: TextAlign.center),
            const SizedBox(height: 16),
            FilledButton.tonal(onPressed: onRetry, child: const Text('Retry')),
            if (sessionExpired)
              TextButton(onPressed: onLogout, child: const Text('Log in again')),
          ],
        ),
      ),
    );
  }
}