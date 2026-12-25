import 'package:flutter/material.dart';
import 'package:flutter/scheduler.dart';
import 'package:provider/provider.dart';

import '../../core/active_vehicle_provider.dart';
import '../../core/models.dart';
import '../../widgets/responsive.dart';
import '../../widgets/rego_status_badge.dart';
import '../vehicles/add_vehicle_screen.dart';
import '../vehicles/edit_vehicle_screen.dart';

class GarageScreen extends StatefulWidget {
  const GarageScreen({super.key});

  @override
  State<GarageScreen> createState() => _GarageScreenState();
}

class _GarageScreenState extends State<GarageScreen> {
  @override
  void initState() {
    super.initState();
    // Defer to post-frame so notifyListeners() doesn't fire during build.
    SchedulerBinding.instance.addPostFrameCallback((_) {
      if (mounted) context.read<ActiveVehicleProvider>().load();
    });
  }

  Future<void> _add() async {
    await Navigator.of(context).push(
      MaterialPageRoute(builder: (_) => const AddVehicleScreen()),
    );
    if (!mounted) return;
    await context.read<ActiveVehicleProvider>().load();
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(title: const Text('My Garage')),
      floatingActionButton: FloatingActionButton.extended(
        onPressed: _add,
        icon: const Icon(Icons.add),
        label: const Text('Add vehicle'),
      ),
      body: Consumer<ActiveVehicleProvider>(
          builder: (context, p, _) {
            if (p.loading && p.vehicles.isEmpty) {
              return const Center(child: CircularProgressIndicator());
            }
            final isDesktop = context.isDesktop;
            final cols = isDesktop ? 3 : 2;
            return RefreshIndicator(
              onRefresh: p.refresh,
              child: ListView(
                padding: const EdgeInsets.all(16),
                children: [
                  GridView.count(
                    crossAxisCount: cols,
                    shrinkWrap: true,
                    physics: const NeverScrollableScrollPhysics(),
                    mainAxisSpacing: 12,
                    crossAxisSpacing: 12,
                    childAspectRatio: 1.1,
                    children: [
                      for (final v in p.vehicles)
                        _VehicleCard(
                          vehicle: v,
                          isActive: p.active?.id == v.id,
                          onSelect: () => p.setActive(v),
                          onEdit: () async {
                            await Navigator.of(context).push(
                              MaterialPageRoute(
                                  builder: (_) => EditVehicleScreen(vehicle: v)),
                            );
                            await p.load();
                          },
                        ),
                    ],
                  ),
                ],
              ),
            );
          },
        ),
    );
  }
}

class _VehicleCard extends StatelessWidget {
  const _VehicleCard({
    required this.vehicle,
    required this.isActive,
    required this.onSelect,
    required this.onEdit,
  });

  final Vehicle vehicle;
  final bool isActive;
  final VoidCallback onSelect;
  final VoidCallback onEdit;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    return Card(
      color: isActive ? scheme.primaryContainer : null,
      child: InkWell(
        onTap: onSelect,
        child: Padding(
          padding: const EdgeInsets.all(12),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Row(
                children: [
                  Icon(
                    vehicle.vehicleType == 'motorcycle'
                        ? Icons.two_wheeler
                        : Icons.directions_car,
                    color: isActive ? scheme.primary : null,
                  ),
                  const SizedBox(width: 8),
                  Expanded(
                    child: Text(vehicle.displayName,
                        style: const TextStyle(fontWeight: FontWeight.w700)),
                  ),
                  if (isActive)
                    Icon(Icons.check_circle, color: scheme.primary, size: 18),
                ],
              ),
              const SizedBox(height: 4),
              Text(
                '${vehicle.make ?? ''} ${vehicle.model ?? ''}'
                        '${vehicle.year != null ? ' · ${vehicle.year}' : ''}'
                    .trim(),
                style: Theme.of(context).textTheme.bodySmall,
              ),
              const Spacer(),
              RegoStatusBadge(vehicle: vehicle, premium: true, dense: true),
              const SizedBox(height: 4),
              Row(
                children: [
                  TextButton(onPressed: onEdit, child: const Text('Edit')),
                  const Spacer(),
                  Text('${vehicle.odometerKm ?? 0} km',
                      style: Theme.of(context).textTheme.bodySmall),
                ],
              ),
            ],
          ),
        ),
      ),
    );
  }
}
