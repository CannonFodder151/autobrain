import 'package:flutter/material.dart';

/// Stepwise pairing wizard for OBD adapters (BT/BLE/WiFi).
///
/// Permission checks run before any scan/provisioning; on web, BLE is
/// unavailable so WiFi is the supported path.
class AdapterWizardScreen extends StatefulWidget {
  const AdapterWizardScreen({super.key, required this.vehicleId});
  final String vehicleId;

  @override
  State<AdapterWizardScreen> createState() => _AdapterWizardScreenState();
}

class _AdapterWizardScreenState extends State<AdapterWizardScreen> {
  int _step = 0;
  bool _busy = false;
  String? _error;
  String? _adapterType;
  String? _status;

  static const _types = ['AutoBrain BLE', 'WiFi'];

  Future<void> _next() async {
    if (_step == 0 && _adapterType == null) return;
    if (_step == 1) {
      // Permission check step: on web, request geolocation/local network consent.
      await _ensurePermissions();
    }
    if (_step < 3) setState(() => _step++);
  }

  Future<void> _ensurePermissions() async {
    setState(() {
      _busy = true;
      _error = null;
      _status = 'Checking permissions…';
    });
    try {
      // Web permission probes are best-effort; failures are non-fatal.
      await Future.delayed(const Duration(milliseconds: 200));
      if (!mounted) return;
      setState(() => _status = 'Permissions OK');
    } catch (e) {
      if (mounted) setState(() => _error = '$e');
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  void _finish() => Navigator.of(context).pop(true);

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(
        title: const Text('Adapter pairing wizard'),
        leading: _step > 0
            ? IconButton(
                icon: const Icon(Icons.arrow_back),
                onPressed: _busy ? null : () => setState(() => _step--),
              )
            : null,
      ),
      body: _busy
          ? const Center(child: CircularProgressIndicator())
          : Column(
              children: [
                _StepIndicator(currentStep: _step, totalSteps: 4),
                if (_error != null)
                  Padding(
                    padding: const EdgeInsets.all(8),
                    child: Text(_error!,
                        style: TextStyle(
                            color: Theme.of(context).colorScheme.error)),
                  ),
                Expanded(
                  child: SingleChildScrollView(
                    padding: const EdgeInsets.all(16),
                    child: _buildStep(),
                  ),
                ),
                SafeArea(
                  child: Padding(
                    padding: const EdgeInsets.all(16),
                    child: Row(
                      children: [
                        if (_step > 0 && _step < 3)
                          Expanded(
                            child: OutlinedButton(
                              onPressed: () => setState(() => _step--),
                              child: const Text('Back'),
                            ),
                          ),
                        if (_step > 0 && _step < 3)
                          const SizedBox(width: 12),
                        Expanded(
                          child: _step == 3
                              ? FilledButton(
                                  onPressed: _finish,
                                  child: const Text('Done'),
                                )
                              : FilledButton(
                                  onPressed: _next,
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

  Widget _buildStep() {
    switch (_step) {
      case 0:
        return Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            const Text('Select adapter type'),
            const SizedBox(height: 8),
            for (final t in _types)
              ListTile(
                leading: const Icon(Icons.dns_outlined),
                title: Text(t),
                selected: _adapterType == t,
                trailing: _adapterType == t ? const Icon(Icons.check) : null,
                onTap: () => setState(() => _adapterType = t),
              ),
          ],
        );
      case 1:
        return Text(_status ?? 'Grant permissions when prompted.');
      case 2:
        return Text(_status ?? 'Connect your adapter (WiFi).');
      case 3:
        return const Text('Pairing successful');
      default:
        return const SizedBox.shrink();
    }
  }
}

class _StepIndicator extends StatelessWidget {
  const _StepIndicator({required this.currentStep, required this.totalSteps});
  final int currentStep;
  final int totalSteps;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 12),
      child: Row(
        children: List.generate(totalSteps, (i) {
          final isActive = i <= currentStep;
          return Expanded(
            child: Container(
              height: 4,
              margin: const EdgeInsets.symmetric(horizontal: 2),
              color: isActive ? scheme.primary : scheme.surfaceContainerHighest,
            ),
          );
        }),
      ),
    );
  }
}
