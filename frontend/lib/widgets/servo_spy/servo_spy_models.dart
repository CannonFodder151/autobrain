import 'package:flutter/foundation.dart';

/// Represents a single fuel price entry for a station.
@visibleForTesting
class _FuelPriceEntry {
  const _FuelPriceEntry({
    required this.fuelType,
    this.priceCents,
    this.costPerKm,
    this.avgFillCost,
  });

  final String fuelType;
  final double? priceCents; // null = no price
  final double? costPerKm; // $/km (AUT-2201/2202, null without vehicle_id)
  final double? avgFillCost; // $ per fill (AUT-2201/2202)
}

/// Represents a fuel station on the map.
@visibleForTesting
class _MapStation {
  const _MapStation({
    required this.id,
    this.brand,
    this.name,
    this.address,
    this.logoUrl,
    this.lat,
    this.lon,
    this.distanceKm,
    required this.prices,
  });

  final String id;
  final String? brand;
  final String? name;
  final String? address;
  final String? logoUrl;
  final double? lat;
  final double? lon;
  final double? distanceKm;
  final List<_FuelPriceEntry> prices;

  factory _MapStation.fromApi(Map<String, dynamic> m) {
    final rawPrices = (m['prices'] as List? ?? []) as List;
    return _MapStation(
      id: m['id'] as String? ?? '',
      brand: m['brand'] as String?,
      name: m['name'] as String? ?? 'Unknown',
      address: m['address'] as String?,
      logoUrl: m['logo'] as String?,
      lat: (m['lat'] as num?)?.toDouble(),
      lon: (m['lon'] as num?)?.toDouble(),
      distanceKm: (m['distance_km'] as num?)?.toDouble(),
      prices: rawPrices
          .map((p) => _FuelPriceEntry(
                fuelType: p['fuel_type'] as String? ?? '',
                priceCents: p['price'] != null ? (p['price'] as num).toDouble() : null,
                costPerKm: (p['cost_per_km'] as num?)?.toDouble(),
                avgFillCost: (p['avg_fill_cost'] as num?)?.toDouble(),
              ))
          .toList(),
    );
  }

  double? priceFor(String fuelType) {
    final p = prices.firstWhere(
      (p) => p.fuelType == fuelType,
      orElse: () => const _FuelPriceEntry(fuelType: ''),
    );
    return p.priceCents;
  }
}