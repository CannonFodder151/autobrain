import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../../core/api_client.dart';
import '../../core/auth_state.dart';
import '../../core/models.dart';
import '../../services/vass/vass_api.dart';
import '../../widgets/vass/vass.dart';
import 'compliance_results_screen.dart';
import 'pdf_viewer_screen.dart';

/// Multi-step VASS pre-check wizard.
///
/// Steps:
/// 1. Vehicle info (make/model/year + VIN)
/// 2. Modification checklist
/// 3. Jurisdiction selection
/// 4. Run check → results
class PrecheckWizardScreen extends StatefulWidget {
  const PrecheckWizardScreen({super.key, this.vehicleId});

  final String? vehicleId;

  @override
  State<PrecheckWizardScreen> createState() => _PrecheckWizardScreenState();
}

class _PrecheckWizardScreenState extends State<PrecheckWizardScreen> {
  late final VassApi _api;
  int _step = 0;
  bool _busy = false;
  String? _error;

  // Form data
  VassJurisdiction _jurisdiction = VassJurisdiction.VIC;
  final _vinController = TextEditingController();
  final _makeController = TextEditingController();
  final _modelController = TextEditingController();
  final _yearController = TextEditingController();
  String _bodyType = 'Sedan';
  final _engineController = TextEditingController();
  final _transmissionController = TextEditingController();
  final List<ModificationSelection> _modifications = [];

  VassPrecheck? _createdPrecheck;
  List<VassComplianceResult> _results = [];

  static const _bodyTypes = [
    'Sedan', 'Hatchback', 'SUV', 'Ute', 'Coupe', 'Wagon',
    'Convertible', 'Van', 'Truck', 'Motorcycle', 'Other',
  ];

  static const _modCategories = [
    'performance', 'engine', 'exhaust', 'suspension', 'brakes',
    'audio', 'visual', 'interior', 'exterior', 'other',
  ];

  @override
  void initState() {
    super.initState();
    _api = VassApi(context.read<AuthState>().api);
    _loadVehicleDefaults();
  }

  Future<void> _loadVehicleDefaults() async {
    if (widget.vehicleId == null) return;
    try {
      final cached = await context.read<AuthState>().api.getCachedDecoded('/vehicles', null);
      if (cached == null) return;
      final vehicles = (cached as List)
          .map((e) => Vehicle.fromJson(e as Map<String, dynamic>))
          .toList();
      final v = Vehicle.byId(vehicles, widget.vehicleId!);
      if (v == null || !mounted) return;
      setState(() {
        _makeController.text = v.make ?? '';
        _modelController.text = v.model ?? '';
        _yearController.text = v.year?.toString() ?? '';
        _vinController.text = v.vin ?? '';
        _engineController.text = v.engine ?? '';
        _transmissionController.text = v.transmission ?? '';
        if (v.bodyType != null) _bodyType = v.bodyType!;
      });
    } catch (_) {}
  }

  @override
  void dispose() {
    _vinController.dispose();
    _makeController.dispose();
    _modelController.dispose();
    _yearController.dispose();
    _engineController.dispose();
    _transmissionController.dispose();
    super.dispose();
  }

  void _nextStep() {
    if (_step < 3) {
      setState(() => _step++);
    }
  }

  void _prevStep() {
    if (_step > 0) {
      setState(() => _step--);
    }
  }

  Future<void> _runCheck() async {
    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      // Create precheck
      _createdPrecheck = await _api.createPrecheck(
        vehicleId: widget.vehicleId ?? '',
        jurisdiction: _jurisdiction,
        modifications: _modifications,
        vin: _vinController.text.isNotEmpty ? _vinController.text : null,
        make: _makeController.text.isNotEmpty ? _makeController.text : null,
        model: _modelController.text.isNotEmpty ? _modelController.text : null,
        year: int.tryParse(_yearController.text),
        bodyType: _bodyType,
        engine: _engineController.text.isNotEmpty ? _engineController.text : null,
        transmission: _transmissionController.text.isNotEmpty ? _transmissionController.text : null,
      );

      // Complete the precheck (runs compliance engine)
      _createdPrecheck = await _api.completePrecheck(_createdPrecheck!.id);

      // Fetch results
      _results = await _api.getComplianceResults(_createdPrecheck!.id);

      if (mounted) setState(() => _step = 3);
    } catch (e) {
      if (mounted) setState(() => _error = e is ApiException ? e.message : '$e');
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  Future<void> _addModification() async {
    final mod = await showAddModificationDialog(
      context,
      categories: _modCategories,
      vehicles: [], // Will be populated from cache
    );
    if (mod != null) {
      setState(() {
        _modifications.add(mod);
      });
    }
  }

  void _removeModification(int index) {
    setState(() => _modifications.removeAt(index));
  }

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;

    return Scaffold(
      appBar: AppBar(
        title: const Text('VASS Pre-Check'),
        leading: _step > 0
            ? IconButton(
                icon: const Icon(Icons.arrow_back),
                onPressed: _busy ? null : _prevStep,
              )
            : null,
      ),
      body: _busy
          ? const Center(
              child: Column(
                mainAxisSize: MainAxisSize.min,
                children: [
                  CircularProgressIndicator(),
                  SizedBox(height: 16),
                  Text('Running compliance checks...'),
                ],
              ),
            )
          : Column(
              children: [
                // Step indicator
                VassStepIndicator(currentStep: _step, totalSteps: 4),
                if (_error != null)
                  Container(
                    padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 8),
                    color: scheme.errorContainer,
                    child: Row(
                      children: [
                        Icon(Icons.error_outline, color: scheme.onErrorContainer, size: 18),
                        const SizedBox(width: 8),
                        Expanded(
                          child: Text(
                            _error!,
                            style: TextStyle(color: scheme.onErrorContainer, fontSize: 13),
                          ),
                        ),
                      ],
                    ),
                  ),
                Expanded(
                  child: SingleChildScrollView(
                    padding: const EdgeInsets.all(16),
                    child: _buildStepContent(),
                  ),
                ),
                // Bottom navigation
                SafeArea(
                  child: Padding(
                    padding: const EdgeInsets.all(16),
                    child: Row(
                      children: [
                        if (_step > 0)
                          Expanded(
                            child: OutlinedButton(
                              onPressed: _prevStep,
                              child: const Text('Back'),
                            ),
                          ),
                        if (_step > 0) const SizedBox(width: 12),
                        Expanded(
                          child: _step == 2
                              ? FilledButton(
                                  onPressed: _modifications.isNotEmpty ? _runCheck : null,
                                  child: const Text('Run Compliance Check'),
                                )
                              : _step == 3
                                  ? FilledButton(
                                      onPressed: () {
                                        if (_createdPrecheck != null) {
                                          Navigator.of(context).push(
                                            MaterialPageRoute(
                                              builder: (_) => ComplianceResultsScreen(
                                                precheckId: _createdPrecheck!.id,
                                              ),
                                            ),
                                          );
                                        }
                                      },
                                      child: const Text('View Full Results'),
                                    )
                                  : FilledButton(
                                      onPressed: _nextStep,
                                      child: const Text('Next'),
                                    ),
                        ),
                      ],
                    ),
                  ),
                ),
              ],
            ),
    );
  }

  Widget _buildStepContent() {
    switch (_step) {
      case 0:
      case 1:
        return VassVehicleInfoStep(
          vinController: _vinController,
          makeController: _makeController,
          modelController: _modelController,
          yearController: _yearController,
          bodyType: _bodyType,
          bodyTypes: _bodyTypes,
          engineController: _engineController,
          transmissionController: _transmissionController,
          jurisdiction: _jurisdiction,
          onJurisdictionChanged: (j) => setState(() => _jurisdiction = j),
          onBodyTypeChanged: (t) => setState(() => _bodyType = t),
        );
      case 2:
        return VassModificationChecklistStep(
          modifications: _modifications,
          onAdd: _addModification,
          onRemove: _removeModification,
        );
      case 3:
        return VassResultsSummaryStep(
          precheck: _createdPrecheck,
          results: _results,
          jurisdiction: _jurisdiction,
          onGeneratePack: _createdPrecheck != null
              ? () async {
                  try {
                    final pack = await _api.generatePack(_createdPrecheck!.id);
                    if (mounted) {
                      Navigator.of(context).push(
                        MaterialPageRoute(
                          builder: (_) => PdfViewerScreen(
                            packId: pack.id,
                            title: pack.filename,
                          ),
                        ),
                      );
                    }
                  } catch (e) {
                    if (mounted) {
                      ScaffoldMessenger.of(context).showSnackBar(
                        SnackBar(content: Text('Failed to generate pack: $e')),
                      );
                    }
                  }
                }
              : null,
        );
      default:
        return const SizedBox.shrink();
    }
  }
}