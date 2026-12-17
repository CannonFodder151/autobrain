import 'package:flutter/material.dart';
import 'package:flutter/foundation.dart';

class DownloadAppDialog extends StatelessWidget {
  const DownloadAppDialog({super.key});

  @override
  Widget build(BuildContext context) => AlertDialog(
        icon: const Icon(Icons.smartphone),
        title: const Text('Get the mobile app'),
        content: const Text(
          'AutoBrain is available as a native app for Android and iOS. '
          'Open this page on your phone to download it.',
        ),
        actions: [
          TextButton(
              onPressed: () => Navigator.of(context).pop(),
              child: const Text('Close')),
        ],
      );
}

void showDownloadAppDialog(BuildContext context) {
  if (!kIsWeb) return;
  showDialog<void>(
    context: context,
    builder: (_) => const DownloadAppDialog(),
  );
}