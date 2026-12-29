import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../../core/api_client.dart';
import '../../core/auth_state.dart';
import '../../core/download.dart';
import '../../core/models.dart';
import '../electricity/add_electricity_screen.dart';
import '../fuel/add_fuel_screen.dart';

/// Combined ICE + EV dashboard for plug-in hybrids (AUT-460).
///
/// Wires AUT-459 endpoints: /phev/metrics, /phev/timeline,
/// /phev/recommendations and /phev/export.csv.
class PhevDashboardScreen extends StatefulWidget {
  const PhevDashboardScreen({super.key, required this.vehicleId});
  final String vehicleId;

  @override
  State<PhevDashboardScreen> createState() => _PhevDashboardScreenState();
}

class _PhevDashboardScreenState extends State<PhevDashboardScreen> {
  PhevMetrics? _metrics;
  PhevRecommendations? _recs;
  List<PhevTimelineEvent> _events = const [];
  bool _loading = true;
  bool _exporting = false;
  String? _error;

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    setState(() {
      _loading = true;
      _error = null;
    });
    final api = context.read<AuthState>().api;
    final base = '/vehicles/${widget.vehicleId}/phev';
    try {
      final results = await Future.wait([
        api.get('$base/metrics'),
        api.get('$base/timeline'),
        api.get('$base/recommendations'),
      ]);
      if (!mounted) return;
      setState(() {
        _metrics = PhevMetrics.fromJson(results[0] as Map<String, dynamic>);
        final timeline = results[1] as Map<String, dynamic>;
        _events = ((timeline['events'] as List?) ?? const [])
            .map((e) => PhevTimelineEvent.fromJson(e as Map<String, dynamic>))
            .toList();
        _recs =
            PhevRecommendations.fromJson(results[2] as Map<String, dynamic>);
        _loading = false;
      });
    } catch (e) {
      if (!mounted) return;
      setState(() {
        _error = e is ApiException ? e.message : 'Could not load PHEV data.';
        _loading = false;
      });
    }
  }

  Future<void> _exportCsv() async {
    setState(() => _exporting = true);
    final api = context.read<AuthState>().api;
    try {
      final bytes =
          await api.export('/vehicles/${widget.vehicleId}/phev/export.csv');
      await downloadBytes('phev-${widget.vehicleId}.csv', bytes);
      if (mounted) {
        ScaffoldMessenger.of(context)
            .showSnackBar(const SnackBar(content: Text('PHEV CSV exported')));
      }
    } catch (e) {
      if (mounted) {
        ScaffoldMessenger.of(context)
            .showSnackBar(SnackBar(content: Text('Export failed: $e')));
      }
    } finally {
      if (mounted) setState(() => _exporting = false);
    }
  }

  Future<void> _openAddCharge() async {
    await Navigator.of(context).push(MaterialPageRoute(
      builder: (_) => AddElectricityScreen(vehicleId: widget.vehicleId),
    ));
    _load();
  }

  Future<void> _openAddFuel() async {
    await Navigator.of(context).push(MaterialPageRoute(
      builder: (_) => AddFuelScreen(vehicleId: widget.vehicleId),
    ));
    _load();
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(
        title: const Text('PHEV dashboard'),
        actions: [
          IconButton(
            tooltip: 'Export CSV',
            onPressed: _exporting ? null : _exportCsv,
            icon: _exporting
                ? const SizedBox(
                    width: 18,
                    height: 18,
                    child: CircularProgressIndicator(strokeWidth: 2))
                : const Icon(Icons.download_outlined),
          ),
        ],
      ),
      body: RefreshIndicator(
        onRefresh: _load,
        child: _loading
            ? const Center(child: CircularProgressIndicator())
            : _error != null
                ? _ErrorState(message: _error!, onRetry: _load)
                : _buildContent(context),
      ),
    );
  }

  Widget _buildContent(BuildContext context) {
    final m = _metrics!;
    final recs = _recs;
    return Center(
      child: ConstrainedBox(
        constraints: const BoxConstraints(maxWidth: 900),
        child: ListView(
          padding: const EdgeInsets.all(16),
          children: [
            Row(
              children: [
                Expanded(
                  child: OutlinedButton.icon(
                    onPressed: _openAddCharge,
                    icon: const Icon(Icons.ev_station),
                    label: const Text('Add charge'),
                  ),
                ),
                const SizedBox(width: 12),
                Expanded(
                  child: OutlinedButton.icon(
                    onPressed: _openAddFuel,
                    icon: const Icon(Icons.local_gas_station),
                    label: const Text('Add fuel'),
                  ),
                ),
              ],
            ),
            const SizedBox(height: 16),
            _CombinedCostCard(m: m),
            const SizedBox(height: 12),
            _BreakdownCard(m: m),
            const SizedBox(height: 12),
            _RecommendationsCard(recs: recs),
            const SizedBox(height: 12),
            Text('Unified timeline',
                style: Theme.of(context).textTheme.titleMedium),
            const SizedBox(height: 8),
            if (_events.isEmpty)
              const Card(
                child: Padding(
                  padding: EdgeInsets.all(20),
                  child: Text(
                    'No charge sessions, fuel fills or trips yet. '
                    'Add one above to start the combined view.',
                    textAlign: TextAlign.center,
                  ),
                ),
              )
            else
              for (final e in _events) _TimelineTile(e: e),
          ],
        ),
      ),
    );
  }
}

class _ErrorState extends StatelessWidget {
  const _ErrorState({required this.message, required this.onRetry});
  final String message;
  final VoidCallback onRetry;

  @override
  Widget build(BuildContext context) => Center(
        child: Padding(
          padding: const EdgeInsets.all(24),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              const Icon(Icons.cloud_off, size: 48),
              const SizedBox(height: 12),
              Text(message, textAlign: TextAlign.center),
              const SizedBox(height: 16),
              FilledButton.icon(
                onPressed: onRetry,
                icon: const Icon(Icons.refresh),
                label: const Text('Retry'),
              ),
            ],
          ),
        ),
      );
}

String _money(double? v, {String symbol = r'$', int digits = 2}) =>
    v == null ? '—' : '$symbol${v.toStringAsFixed(digits)}';

String _num(double? v, {int digits = 2, String suffix = ''}) =>
    v == null ? '—' : '${v.toStringAsFixed(digits)}$suffix';

class _CombinedCostCard extends StatelessWidget {
  const _CombinedCostCard({required this.m});
  final PhevMetrics m;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text('Combined running cost', style: theme.textTheme.titleMedium),
            const SizedBox(height: 12),
            Row(
              children: [
                Expanded(
                  child: _Metric(
                    label: r'Unified $/100km',
                    value: _money(m.costPer100km),
                    emphasise: true,
                  ),
                ),
                Expanded(
                  child: _Metric(
                    label: 'Electric',
                    value: _money(m.evCostPer100km),
                  ),
                ),
                Expanded(
                  child: _Metric(
                    label: 'Petrol',
                    value: _money(m.fuelCostPer100km),
                  ),
                ),
              ],
            ),
            if (!m.hasActivity) ...[
              const SizedBox(height: 12),
              const Text(
                  'No PHEV activity in this period yet. Costs appear once charge sessions or fuel fills are logged.'),
            ],
          ],
        ),
      ),
    );
  }
}

class _Metric extends StatelessWidget {
  const _Metric(
      {required this.label, required this.value, this.emphasise = false});
  final String label, value;
  final bool emphasise;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text(label, style: theme.textTheme.bodySmall),
        const SizedBox(height: 4),
        Text(value,
            style: (emphasise
                    ? theme.textTheme.headlineSmall
                    : theme.textTheme.titleMedium)
                ?.copyWith(fontWeight: FontWeight.w700)),
      ],
    );
  }
}

class _BreakdownCard extends StatelessWidget {
  const _BreakdownCard({required this.m});
  final PhevMetrics m;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final pct = (m.evRatio.clamp(0, 1) * 100).toStringAsFixed(0);
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text('Efficiency & energy breakdown',
                style: theme.textTheme.titleMedium),
            const SizedBox(height: 12),
            Wrap(
              spacing: 24,
              runSpacing: 12,
              children: [
                _Kv('EV efficiency', _num(m.kwhPer100km, suffix: ' kWh/100km')),
                _Kv('Petrol efficiency', _num(m.lPer100km, suffix: ' L/100km')),
                _Kv('Distance', _num(m.totalKm, digits: 0, suffix: ' km')),
                _Kv('EV share', '$pct%'),
                _Kv('EV distance', _num(m.evKm, digits: 0, suffix: ' km')),
                _Kv('ICE distance', _num(m.iceKm, digits: 0, suffix: ' km')),
                _Kv('Charge energy', _num(m.chargeKwh, suffix: ' kWh')),
                _Kv('Fuel used', _num(m.fuelLitres, suffix: ' L')),
                _Kv('Electricity cost', _money(m.electricityCost)),
                _Kv('Fuel cost', _money(m.fuelCost)),
                _Kv('Total spend', _money(m.totalCost)),
                _Kv('Cost/km', _money(m.costPerKm, digits: 3)),
              ],
            ),
            const Divider(height: 24),
            Text('Assumptions & inputs', style: theme.textTheme.labelLarge),
            const SizedBox(height: 8),
            Wrap(
              spacing: 24,
              runSpacing: 8,
              children: [
                _Kv('Electricity price',
                    '${_money(m.electricityPricePerKwh, digits: 2)}/kWh'),
                _Kv('Fuel price',
                    '${_money(m.fuelPricePerLitre, digits: 2)}/L'),
                _Kv('Period',
                    m.periodDays == null ? 'All time' : '${m.periodDays} days'),
                _Kv('Events',
                    '${m.chargeEvents} charges · ${m.fuelEvents} fills'),
              ],
            ),
          ],
        ),
      ),
    );
  }
}

class _Kv extends StatelessWidget {
  const _Kv(this.label, this.value);
  final String label, value;

  @override
  Widget build(BuildContext context) => Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(label, style: Theme.of(context).textTheme.bodySmall),
          const SizedBox(height: 2),
          Text(value, style: const TextStyle(fontWeight: FontWeight.w600)),
        ],
      );
}

class _RecommendationsCard extends StatelessWidget {
  const _RecommendationsCard({required this.recs});
  final PhevRecommendations? recs;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final r = recs;
    final items = r?.recommendations ?? const <PhevRecommendation>[];
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(
              children: [
                Expanded(
                  child: Text('Mode-switch recommendations',
                      style: theme.textTheme.titleMedium),
                ),
                Chip(
                  visualDensity: VisualDensity.compact,
                  label: Text(
                      (r?.source ?? 'deterministic') == 'ai' ? 'AI' : 'Rules'),
                ),
              ],
            ),
            const SizedBox(height: 8),
            if (r == null)
              const Text('Recommendations unavailable.')
            else if (items.isEmpty)
              const Text(
                  'Not enough EV and petrol data yet to recommend a mode switch.')
            else
              for (final rec in items) _RecommendationTile(rec: rec),
            if (r != null) ...[
              const Divider(height: 24),
              Text(
                'Based on: electricity ${_money(r.metrics.electricityPricePerKwh)}/kWh, '
                'fuel ${_money(r.metrics.fuelPricePerLitre)}/L, '
                '${r.metrics.chargeEvents} charge sessions and '
                '${r.metrics.fuelEvents} fuel fills over '
                '${r.metrics.totalKm.toStringAsFixed(0)} km.',
                style: theme.textTheme.bodySmall,
              ),
            ],
          ],
        ),
      ),
    );
  }
}

class _RecommendationTile extends StatelessWidget {
  const _RecommendationTile({required this.rec});
  final PhevRecommendation rec;

  Color _priorityColor(String p) => switch (p) {
        'high' => Colors.redAccent,
        'low' => Colors.green,
        _ => Colors.orangeAccent,
      };

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return Padding(
      padding: const EdgeInsets.only(top: 10),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Icon(Icons.lightbulb_outline, color: _priorityColor(rec.priority)),
          const SizedBox(width: 10),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(rec.title,
                    style: const TextStyle(fontWeight: FontWeight.w700)),
                const SizedBox(height: 2),
                Text(rec.detail, style: theme.textTheme.bodyMedium),
                const SizedBox(height: 6),
                Wrap(
                  spacing: 8,
                  runSpacing: 4,
                  children: [
                    if (rec.recommendedMode != null)
                      Chip(
                        visualDensity: VisualDensity.compact,
                        label: Text('Mode: ${rec.recommendedMode}'),
                      ),
                    if (rec.estimatedSavingsPer100km != null)
                      Chip(
                        visualDensity: VisualDensity.compact,
                        label: Text(
                            'Save ${_money(rec.estimatedSavingsPer100km)}/100km'),
                      ),
                    Chip(
                      visualDensity: VisualDensity.compact,
                      label: Text('Priority: ${rec.priority}'),
                    ),
                  ],
                ),
              ],
            ),
          ),
        ],
      ),
    );
  }
}

class _TimelineTile extends StatelessWidget {
  const _TimelineTile({required this.e});
  final PhevTimelineEvent e;

  IconData get _icon => switch (e.eventType) {
        'fuel' => Icons.local_gas_station,
        'charge' => Icons.ev_station,
        'trip' => Icons.route,
        _ => Icons.event,
      };

  Color _color(BuildContext context) => switch (e.eventType) {
        'fuel' => const Color(0xFF16A34A),
        'charge' => const Color(0xFF0EA5E9),
        'trip' => const Color(0xFF7C3AED),
        _ => Theme.of(context).colorScheme.primary,
      };

  @override
  Widget build(BuildContext context) {
    final parts = <String>[
      if (e.litres != null) '${e.litres!.toStringAsFixed(1)} L',
      if (e.kwh != null) '${e.kwh!.toStringAsFixed(1)} kWh',
      if (e.distanceKm != null) '${e.distanceKm!.toStringAsFixed(0)} km',
      if (e.evDistanceKm != null) 'EV ${e.evDistanceKm!.toStringAsFixed(0)} km',
      if (e.iceDistanceKm != null)
        'ICE ${e.iceDistanceKm!.toStringAsFixed(0)} km',
      if (e.odometerKm != null) '${e.odometerKm} km odo',
      if (e.notes != null && e.notes!.isNotEmpty) e.notes!,
    ];
    return Card(
      child: ListTile(
        leading: CircleAvatar(
          backgroundColor: _color(context).withOpacity(0.15),
          child: Icon(_icon, color: _color(context), size: 20),
        ),
        title: Text(e.title),
        subtitle: Text(
          [
            if (e.occurredOn != null) e.occurredOn!,
            ...parts,
          ].join(' · '),
        ),
        trailing: e.amount == null
            ? null
            : Text(_money(e.amount),
                style: const TextStyle(fontWeight: FontWeight.w600)),
      ),
    );
  }
}
