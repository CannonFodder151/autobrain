import 'package:flutter/material.dart';

import '../../core/models.dart';

class VassVehicleInfoStep extends StatelessWidget {
  const VassVehicleInfoStep({
    required this.vinController,
    required this.makeController,
    required this.modelController,
    required this.yearController,
    required this.bodyType,
    required this.bodyTypes,
    required this.engineController,
    required this.transmissionController,
    required this.jurisdiction,
    required this.onJurisdictionChanged,
    required this.onBodyTypeChanged,
    super.key,
  });

  final TextEditingController vinController, makeController, modelController;
  final TextEditingController yearController, engineController, transmissionController;
  final String bodyType;
  final List<String> bodyTypes;
  final VassJurisdiction jurisdiction;
  final ValueChanged<VassJurisdiction> onJurisdictionChanged;
  final ValueChanged<String> onBodyTypeChanged;

  @override
  Widget build(BuildContext context) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text(
          'Vehicle Information',
          style: Theme.of(context).textTheme.titleMedium?.copyWith(
            fontWeight: FontWeight.w700,
          ),
        ),
        const SizedBox(height: 4),
        Text(
          'Enter your vehicle details or scan the VIN.',
          style: TextStyle(
            color: Theme.of(context).colorScheme.onSurfaceVariant,
            fontSize: 13,
          ),
        ),
        const SizedBox(height: 16),
        TextField(
          controller: vinController,
          decoration: InputDecoration(
            labelText: 'VIN',
            hintText: '17-character Vehicle Identification Number',
            prefixIcon: const Icon(Icons.qr_code_scanner, size: 20),
            border: OutlineInputBorder(
              borderRadius: BorderRadius.circular(12),
            ),
          ),
          maxLength: 17,
          textCapitalization: TextCapitalization.characters,
        ),
        const SizedBox(height: 12),
        Row(
          children: [
            Expanded(
              child: TextField(
                controller: makeController,
                decoration: InputDecoration(
                  labelText: 'Make *',
                  hintText: 'e.g., Honda',
                  border: OutlineInputBorder(
                    borderRadius: BorderRadius.circular(12),
                  ),
                ),
                textCapitalization: TextCapitalization.words,
              ),
            ),
            const SizedBox(width: 12),
            Expanded(
              child: TextField(
                controller: modelController,
                decoration: InputDecoration(
                  labelText: 'Model *',
                  hintText: 'e.g., CBR500R',
                  border: OutlineInputBorder(
                    borderRadius: BorderRadius.circular(12),
                  ),
                ),
                textCapitalization: TextCapitalization.words,
              ),
            ),
          ],
        ),
        const SizedBox(height: 12),
        Row(
          children: [
            Expanded(
              child: TextField(
                controller: yearController,
                decoration: InputDecoration(
                  labelText: 'Year',
                  hintText: 'e.g., 2023',
                  border: OutlineInputBorder(
                    borderRadius: BorderRadius.circular(12),
                  ),
                ),
                keyboardType: TextInputType.number,
              ),
            ),
            const SizedBox(width: 12),
            Expanded(
              child: DropdownButtonFormField<String>(
                value: bodyType,
                decoration: InputDecoration(
                  labelText: 'Body Type',
                  border: OutlineInputBorder(
                    borderRadius: BorderRadius.circular(12),
                  ),
                ),
                items: bodyTypes.map((t) =>
                  DropdownMenuItem(value: t, child: Text(t))
                ).toList(),
                onChanged: (v) {
                  if (v != null) onBodyTypeChanged(v);
                },
              ),
            ),
          ],
        ),
        const SizedBox(height: 12),
        TextField(
          controller: engineController,
          decoration: InputDecoration(
            labelText: 'Engine',
            hintText: 'e.g., 471cc Parallel Twin',
            border: OutlineInputBorder(
              borderRadius: BorderRadius.circular(12),
            ),
          ),
        ),
        const SizedBox(height: 12),
        TextField(
          controller: transmissionController,
          decoration: InputDecoration(
            labelText: 'Transmission',
            hintText: 'e.g., 6-Speed Manual',
            border: OutlineInputBorder(
              borderRadius: BorderRadius.circular(12),
            ),
          ),
        ),
        const SizedBox(height: 20),
        Text(
          'Jurisdiction',
          style: Theme.of(context).textTheme.titleSmall?.copyWith(
            fontWeight: FontWeight.w700,
          ),
        ),
        const SizedBox(height: 8),
        Wrap(
          spacing: 8,
          runSpacing: 8,
          children: VassJurisdiction.values.map((j) {
            final isSelected = j == jurisdiction;
            return ChoiceChip(
              label: Text(j.name),
              selected: isSelected,
              onSelected: (_) => onJurisdictionChanged(j),
              avatar: isSelected ? Icon(Icons.check_circle, size: 16) : null,
            );
          }).toList(),
        ),
      ],
    );
  }
}