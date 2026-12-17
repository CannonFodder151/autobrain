import 'package:flutter/material.dart';

import '../../core/models.dart';

Future<ModificationSelection?> showAddModificationDialog(
  BuildContext context, {
  required List<String> categories,
  required List<Vehicle> vehicles,
}) async {
  final nameCtrl = TextEditingController();
  String cat = 'other';
  final brandCtrl = TextEditingController();
  final notesCtrl = TextEditingController();
  String? vehicleId;

  return showDialog<ModificationSelection>(
    context: context,
    builder: (ctx) => AlertDialog(
      title: const Text('Add Modification'),
      content: Column(
        mainAxisSize: MainAxisSize.min,
        children: [
          TextField(
            controller: nameCtrl,
            decoration: const InputDecoration(
              labelText: 'Modification Name *',
              hintText: 'e.g., K&N Cold Air Intake',
            ),
          ),
          const SizedBox(height: 12),
          DropdownButtonFormField<String>(
            value: cat,
            decoration: const InputDecoration(labelText: 'Category'),
            items: categories.map((c) =>
              DropdownMenuItem(value: c, child: Text(c[0].toUpperCase() + c.substring(1)))
            ).toList(),
            onChanged: (v) => cat = v ?? 'other',
          ),
          const SizedBox(height: 12),
          TextField(
            controller: brandCtrl,
            decoration: const InputDecoration(
              labelText: 'Brand',
              hintText: 'e.g., K&N',
            ),
          ),
          const SizedBox(height: 12),
          DropdownButtonFormField<String?>(
            initialValue: vehicleId,
            decoration: const InputDecoration(labelText: 'Vehicle (optional)'),
            items: [
              const DropdownMenuItem<String?>(
                value: null,
                child: Text('No vehicle'),
              ),
              for (final v in vehicles)
                DropdownMenuItem<String?>(
                  value: v.id,
                  child: Text(v.dropdownLabel, overflow: TextOverflow.ellipsis),
                ),
            ],
            onChanged: (v) => vehicleId = v,
          ),
          const SizedBox(height: 12),
          TextField(
            controller: notesCtrl,
            decoration: const InputDecoration(
              labelText: 'Notes',
              hintText: 'Any additional details',
            ),
            maxLines: 2,
          ),
        ],
      ),
      actions: [
        TextButton(
          onPressed: () => Navigator.of(ctx).pop(),
          child: const Text('Cancel'),
        ),
        FilledButton(
          onPressed: () {
            if (nameCtrl.text.trim().isEmpty) return;
            Navigator.of(ctx).pop(ModificationSelection(
              name: nameCtrl.text.trim(),
              category: cat,
              brand: brandCtrl.text.trim().isNotEmpty ? brandCtrl.text.trim() : null,
              notes: notesCtrl.text.trim().isNotEmpty ? notesCtrl.text.trim() : null,
              vehicleId: vehicleId,
            ));
          },
          child: const Text('Add'),
        ),
      ],
    ),
  );
}