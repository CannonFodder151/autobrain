import 'package:flutter/material.dart';
import 'package:url_launcher/url_launcher.dart';
import 'package:latlong2/latlong.dart';
import 'package:provider/provider.dart';

import '../../core/api_client.dart';
import '../../core/auth_state.dart';
import '../../services/fuel_prices_api.dart';
import 'servo_spy_models.dart';
import 'servo_spy_station_history_screen.dart';

class _StationSheet extends StatelessWidget {
  const _StationSheet({required this.station, this.userLoc});
  final _MapStation station;
  final LatLng? userLoc;

  Future<void> _navigate(BuildContext context) async {
    if (station.lat == null || station.lon == null) return;
    final uri = Uri.https('www.google.com', '/maps/dir/', {
      if (userLoc != null) 'origin': '${userLoc!.latitude},${userLoc!.longitude}',
      'destination': '${station.lat},${station.lon}',
    });
    if (!await launchUrl(uri, mode: LaunchMode.externalApplication)) {
      await launchUrl(uri);
    }
  }

  Future<void> _openHistory(BuildContext context) async {
    final stationId = station.id;
    if (stationId == null || stationId.isEmpty) return;
    final stationName = station.name ?? 'Station';
    Navigator.of(context, rootNavigator: true).pop();
    Navigator.of(context, rootNavigator: true).push(
      MaterialPageRoute(
        builder: (_) => ServoSpyStationHistoryScreen(
          stationId: stationId,
          stationName: stationName,
        ),
      ),
    );
  }

  Future<void> _addFavourite(BuildContext context, String fuelType) async {
    final scheme = Theme.of(context).colorScheme;
    final state = 'NSW'; // TODO: determine state from location
    final api = context.read<AuthState>().api;
    final fuelApi = FuelPricesApi(api);
    try {
      await fuelApi.addWatch(
        state: state,
        stationCode: station.id,
        fuelType: fuelType,
      );
      if (!context.mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(
          content: Text('Added ${station.name} ($fuelType) to favourites'),
          backgroundColor: scheme.primary,
        ),
      );
    } on ApiException catch (e) {
      if (!context.mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(
          content: Text('Failed to add favourite (${e.statusCode})'),
          backgroundColor: scheme.error,
        ),
      );
    } catch (_) {
      if (!context.mounted) return;
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(
          content: const Text('Failed to add favourite'),
          backgroundColor: scheme.error,
        ),
      );
    }
  }

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    final sortedPrices = [...station.prices]..sort((a, b) =>
        (a.priceCents ?? double.infinity).compareTo(b.priceCents ?? double.infinity));
    return DraggableScrollableSheet(
      initialChildSize: 0.5,
      maxChildSize: 0.85,
      expand: false,
      builder: (_, scroll) => ListView(
        controller: scroll,
        padding: const EdgeInsets.all(16),
        children: [
          Text(station.name ?? 'Station',
              style: Theme.of(context).textTheme.titleLarge),
          if (station.address != null) ...[
            const SizedBox(height: 4),
            Text(station.address!,
                style: Theme.of(context).textTheme.bodyMedium),
          ],
          const SizedBox(height: 16),
          Text('Fuel prices', style: Theme.of(context).textTheme.titleMedium),
          const SizedBox(height: 8),
          for (final p in sortedPrices)
            ListTile(
              contentPadding: EdgeInsets.zero,
              leading: Icon(Icons.local_gas_station, color: scheme.primary),
              title: Text(p.fuelType),
              subtitle: Text(
                p.costPerKm != null
                    ? '\$${p.costPerKm!.toStringAsFixed(3)}/km'
                        '${p.avgFillCost != null ? '  ·  fill \$${p.avgFillCost!.toStringAsFixed(2)}' : ''}'
                    : '—',
                style: TextStyle(color: scheme.onSurfaceVariant, fontSize: 12),
              ),
              trailing: Row(
                mainAxisSize: MainAxisSize.min,
                children: [
                  Text(
                    p.priceCents == null
                        ? '—'
                        : '\$${(p.priceCents! / 100).toStringAsFixed(3)}',
                    style: const TextStyle(fontWeight: FontWeight.w700),
                  ),
                  IconButton(
                    tooltip: 'Add to favourites',
                    icon: const Icon(Icons.favorite_border),
                    onPressed: () => _addFavourite(context, p.fuelType),
                  ),
                ],
              ),
            ),
          const SizedBox(height: 12),
          SizedBox(
            width: double.infinity,
            child: FilledButton.icon(
              onPressed: () => _navigate(context),
              icon: const Icon(Icons.navigation),
              label: const Text('Navigate'),
            ),
          ),
          const SizedBox(height: 8),
          SizedBox(
            width: double.infinity,
            child: OutlinedButton.icon(
              onPressed: () => _openHistory(context),
              icon: const Icon(Icons.history),
              label: const Text('Price History'),
            ),
          ),
        ],
      ),
    );
  }
}

void showStationSheet(BuildContext context, _MapStation station, LatLng? userLoc) {
  showModalBottomSheet(
    context: context,
    isScrollControlled: true,
    builder: (_) => _StationSheet(station: station, userLoc: userLoc),
  );
}

void showStationClusterSheet(BuildContext context, List<_MapStation> cluster, String? selectedFuelType, double? cheapestPrice, VoidCallback Function(_MapStation) onStationTap) {
  showModalBottomSheet(
    context: context,
    isScrollControlled: true,
    builder: (_) => DraggableScrollableSheet(
      initialChildSize: 0.5,
      maxChildSize: 0.85,
      expand: false,
      builder: (_, scroll) => ListView(
        controller: scroll,
        padding: const EdgeInsets.all(16),
        children: [
          Text('${cluster.length} stations nearby',
              style: Theme.of(context).textTheme.titleLarge),
          const SizedBox(height: 16),
          for (final s in cluster)
            ListTile(
              leading: s.logoUrl != null
                  ? CircleAvatar(
                      backgroundImage: NetworkImage(s.logoUrl!),
                    )
                  : CircleAvatar(
                      child: Text(s.name?.substring(0, 1).toUpperCase() ?? '?'),
                    ),
              title: Text(s.name ?? 'Unknown'),
              subtitle: Text(s.address ?? ''),
              trailing: selectedFuelType != null
                  ? Text(
                      s.priceFor(selectedFuelType!) != null
                          ? '\$${(s.priceFor(selectedFuelType!)! / 100).toStringAsFixed(3)}'
                          : '—',
                      style: const TextStyle(fontWeight: FontWeight.w700),
                    )
                  : null,
              onTap: () {
                Navigator.of(context).pop();
                onStationTap(s);
              },
            ),
        ],
      ),
    ),
  );
}