import 'package:flutter/material.dart';

class DongleStatusMessages extends StatelessWidget {
  const DongleStatusMessages({
    required this.busy,
    required this.firmwareStatus,
    required this.status,
    super.key,
  });

  final bool busy;
  final String? firmwareStatus;
  final String? status;

  @override
  Widget build(BuildContext context) {
    return Column(
      children: [
        if (firmwareStatus != null)
          Padding(
            padding: const EdgeInsets.only(top: 12),
            child: busy
                ? const Row(children: [
                    SizedBox(
                        width: 16,
                        height: 16,
                        child: CircularProgressIndicator(strokeWidth: 2)),
                    SizedBox(width: 8),
                    Expanded(child: Text('Reading firmware info over BLE…')),
                  ])
                : Text(firmwareStatus!),
          ),
        if (status != null)
          Padding(
            padding: const EdgeInsets.only(top: 12),
            child: busy
                ? const Row(children: [
                    SizedBox(
                        width: 16,
                        height: 16,
                        child: CircularProgressIndicator(strokeWidth: 2)),
                    SizedBox(width: 8),
                    Expanded(child: Text('Looking for the dongle…')),
                  ])
                : Text(status!),
          ),
      ],
    );
  }
}