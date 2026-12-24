library;

import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../../core/auth_state.dart';
import '../../core/api_client.dart';
import '../../core/models.dart';
import '../../core/download.dart';

/// Ownership Insights report screen (AUT-405 Phase 1).
///
/// Gated behind [AuthState.insightsPackEnabled]. Fetches the pack from
/// `GET /vehicles/{vehicleId}/insights-pack` and offers a PDF export via
/// `GET /vehicles/{vehicleId}/insights-pack/export?format=pdf`. Renders the
/// readiness score, valuation, trend and TCO sections, plus empty/insufficient
/// history states.
class InsightsPackScreen extends StatefulWidget {
  const InsightsPackScreen({super.key, required this.vehicleId});

  final String vehicleId;

  @override
  State<InsightsPackScreen> createState() => _InsightsPackScreenState();
}

class _InsightsPackScreenState extends State<InsightsPackScreen> {
  InsightsPack? _pack;
  bool _loading = true;
  String? _error;

  Future<void> _load() async {
    final api = context.read<AuthState>().api;
    setState(() {
      _loading = true;
      _error = null;
      _pack = null;
    });
    try {
      final pack = InsightsPack.fromJson(await api.insightsPack(widget.vehicleId));
      setState(() => _pack = pack);
