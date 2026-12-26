import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../../core/auth_state.dart';
import '../../core/api_client.dart';
import '../../core/models.dart';

/// Explainable per-vehicle service plan view (AUT-400 Phase 0).
///
/// Fetches `GET /vehicles/{vehicleId}/service-plan` (which returns 404 when the
/// server flag is off) and renders suggestions with basis/rationale/heuristic
/// label, plus an informational disclaimer. "Add to schedule" pre-fills a
/// scheduled service record using the existing create path.
class ServicePlanScreen extends StatefulWidget {
  const ServicePlanScreen({super.key, required this.vehicleId});

  final String vehicleId;

  @override
  State<ServicePlanScreen> createState() => _ServicePlanScreenState();
}

class _ServicePlanScreenState extends State<ServicePlanScreen> {
  ServicePlan? _plan;
  bool _loading = true;
  String? _error;

  Future<void> _load() async {
    final api = context.read<AuthState>().api;
    setState(() {
      _loading = true;
      _error = null;
      _plan = null;
    });
    try {
      final data = await api.servicePlan(widget.vehicleId);
      setState(() => _plan = ServicePlan.fromJson(data));
    } on ApiException catch (e) {
      if (e.statusCode == 404 || e.statusCode == 403) {
        setState(() => _plan = null);
      } else {
        setState(() => _error = e.message);
      }
    } catch (e) {
      setState(() => _error = '$e');
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  Future<void> _addToSchedule(ServicePlanSuggestion s) async {
    final api = context.read<AuthState>().api;
    try {
      await api.post('/vehicles/${widget.vehicleId}/services', {
        'service_date': s.nextDueDate,
        'odometer_km': s.nextDueKm,
        'service_type': s.serviceType,
        'cost': 0.0,
        'status': 'scheduled',
        'description': s.rationale,
        'steps': const [],
        'items': const [],
      });
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          const SnackBar(content: Text('Added to Upcoming services')),
        );
      }
    } catch (e) {
      if (mounted) {
        ScaffoldMessenger.of(context)
            .showSnackBar(SnackBar(content: Text('$e')));
      }
    }
  }

  @override
  void initState() {
    super.initState();
    _load();
  }

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return Scaffold(
      appBar: AppBar(title: const Text('Service plan')),
      body: _loading
          ? const Center(child: CircularProgressIndicator())
          : _error != null
              ? Center(child: Text(_error!))
              : _plan == null || _plan!.suggestions.isEmpty
                  ? const Center(
                      child: Text('Service plan is not available.'))
                  : SingleChildScrollView(
                      padding: const EdgeInsets.all(16),
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          Text(
                            'Generated ${_plan!.generatedAt}',
                            style: theme.textTheme.bodySmall,
                          ),
                          const SizedBox(height: 4),
                          Text(
                            'Odometer: ${_plan!.odometerKm} km  •  '
                            'Plan v${_plan!.planVersion}',
                            style: theme.textTheme.bodySmall,
                          ),
                          const SizedBox(height: 12),
                          const Card(
                            color: Color(0xFFFFF3CD),
                            child: Padding(
                              padding: EdgeInsets.all(12),
                              child: Text(
                                'Diagnostic-driven output is informational and '
                                'does not replace professional inspection.',
                              ),
                            ),
                          ),
                          const SizedBox(height: 12),
                          ..._plan!.suggestions.map((s) => Card(
                                margin: const EdgeInsets.only(bottom: 12),
                                child: Padding(
                                  padding: const EdgeInsets.all(12),
                                  child: Column(
                                    crossAxisAlignment:
                                        CrossAxisAlignment.start,
                                    children: [
                                      Row(
                                        children: [
                                          Text(
                                            s.serviceType,
                                            style: theme.textTheme.titleMedium
                                                ?.copyWith(
                                                    fontWeight:
                                                        FontWeight.bold),
                                          ),
                                          const SizedBox(width: 8),
                                          if (s.isSafety)
                                            Chip(
                                              label: const Text('safety'),
                                              backgroundColor:
                                                  Colors.red.shade100,
                                            ),
                                        ],
                                      ),
                                      const SizedBox(height: 4),
                                      Text(
                                        'Due in ${s.dueInKm} km / '
                                        '${s.dueInDays} days '
                                        '(${s.nextDueDate})',
                                      ),
                                      const SizedBox(height: 4),
                                      Text(
                                        'Source: ${s.source}  •  '
                                        'Confidence: estimate '
                                        '(${s.confidenceBasis})',
                                      ),
                                      const SizedBox(height: 4),
                                      Text('Rationale: ${s.rationale}'),
                                      const SizedBox(height: 4),
                                      Text('Basis: ${s.basis.map((b) => b.signal).join(", ")}'),
                                      ...s.basis.map((b) => Padding(
                                            padding: const EdgeInsets.only(
                                                top: 2),
                                            child: Text(
                                              '• ${b.signal}: ${b.explanation}'
                                              '${b.value.isEmpty ? '' : ' (${b.value})'}',
                                              style: theme.textTheme.bodySmall,
                                            ),
                                          )),
                                      const SizedBox(height: 8),
                                      Align(
                                        alignment: Alignment.centerRight,
                                        child: FilledButton(
                                          onPressed: () =>
                                              _addToSchedule(s),
                                          child: const Text(
                                              'Add to schedule'),
                                        ),
                                      ),
                                    ],
                                  ),
                                ),
                              )),
                        ],
                      ),
                    ),
    );
  }
}
