import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../core/active_vehicle_provider.dart';
import '../core/models.dart';

/// Compact AppBar chip showing the active vehicle with a dropdown arrow.
///
/// Tap opens a vehicle list (bottom sheet on mobile, dropdown menu on web)
/// where the active vehicle is marked with a checkmark. Includes an "Add
/// vehicle" trailing action.
class VehicleSwitcher extends StatelessWidget {
  const VehicleSwitcher({super.key});

  @override
  Widget build(BuildContext context) {
    final active = context.watch<ActiveVehicleProvider>().active;
    return Builder(
      builder: (context) {
        final label = active != null ? active.dropdownLabel : 'No vehicle';
        return OutlinedButton.icon(
          onPressed: () => _openPicker(context),
          icon: const Icon(Icons.drive_file_rename_outline, size: 18),
          label: Text(label, overflow: TextOverflow.ellipsis),
          style: OutlinedButton.styleFrom(
            padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 8),
            tapTargetSize: MaterialTapTargetSize.shrinkWrap,
          ),
        );
      },
    );
  }

  void _openPicker(BuildContext context) {
    final provider = context.read<ActiveVehicleProvider>();
    final vehicles = provider.vehicles;
    if (vehicles.isEmpty) {
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('No vehicles available.')),
      );
      return;
    }
    if (MediaQuery.of(context).size.shortestSide >= 600) {
      showMenu<Vehicle?>(
        context: context,
        position: const RelativeRect.fromLTRB(0, 48, 0, 0),
        items: [
          for (final v in vehicles)
            _menuItem(context, v, provider.active?.id == v.id),
          const PopupMenuDivider(),
          const PopupMenuItem<Vehicle?>(
            value: null,
            child: ListTile(
              leading: Icon(Icons.add),
              title: Text('Add vehicle'),
            ),
          ),
        ],
      ).then((v) {
        if (v != null) provider.setActive(v.id);
      });
    } else {
      showModalBottomSheet<Vehicle?>(
        context: context,
        isScrollControlled: true,
        builder: (sheet) => _bottomSheet(context, sheet, provider),
      ).then((v) {
        if (v != null) provider.setActive(v.id);
      });
    }
  }

  PopupMenuItem<Vehicle> _menuItem(BuildContext context, Vehicle v, bool active) {
    return PopupMenuItem<Vehicle>(
      value: v,
      child: Row(
        children: [
          Icon(active ? Icons.check_circle : Icons.radio_button_unchecked,
              color: active ? Theme.of(context).colorScheme.primary : null),
          const SizedBox(width: 12),
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              mainAxisSize: MainAxisSize.min,
              children: [
                Text(v.dropdownLabel,
                    style: const TextStyle(fontWeight: FontWeight.w600)),
                if (_detail(v).isNotEmpty)
                  Text(_detail(v),
                      style: TextStyle(
                          fontSize: 12,
                          color: Theme.of(context).colorScheme.onSurfaceVariant)),
              ],
            ),
          ),
        ],
      ),
    );
  }

  Widget _bottomSheet(BuildContext context, BuildContext sheet, ActiveVehicleProvider provider) {
    final activeId = provider.active?.id;
    return SafeArea(
      child: Column(
        mainAxisSize: MainAxisSize.min,
        children: [
          const ListTile(
            leading: Icon(Icons.drive_file_rename_outline),
            title: Text('Select vehicle'),
          ),
          const Divider(height: 1),
          ...provider.vehicles.map((v) => ListTile(
                leading: Icon(activeId == v.id ? Icons.check_circle : Icons.radio_button_unchecked,
                    color: activeId == v.id ? Theme.of(context).colorScheme.primary : null),
                title: Text(v.dropdownLabel),
                subtitle: Text(_detail(v)),
                onTap: () => Navigator.pop(sheet, v),
              )),
          const Divider(height: 1),
          ListTile(
            leading: const Icon(Icons.add),
            title: const Text('Add vehicle'),
            onTap: () => Navigator.pop(sheet, null as Vehicle?),
          ),
        ],
      ),
    );
  }

  String _detail(Vehicle v) {
    final parts = <String>[];
    if (v.year != null) { parts.add('${v.year}'); }
    if (v.make != null && v.model != null) { parts.add('${v.make} ${v.model}'); }
    else if (v.make != null) { parts.add('${v.make}'); }
    if (v.rego != null && v.rego!.isNotEmpty) parts.add(v.rego!);
    return parts.join(' · ');
  }
}
