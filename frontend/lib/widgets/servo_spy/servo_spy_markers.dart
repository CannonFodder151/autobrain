import 'dart:ui' as ui;

import 'package:flutter/material.dart';
import 'package:latlong2/latlong.dart';
import 'package:flutter_map/flutter_map.dart';

import 'servo_spy_models.dart';

class _StationMarker extends StatelessWidget {
  const _StationMarker({
    required this.station,
    required this.selectedFuelType,
    required this.isCheapest,
    required this.onTap,
  });
  final _MapStation station;
  final String? selectedFuelType;
  final bool isCheapest;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    final priceCents = selectedFuelType != null ? station.priceFor(selectedFuelType!) : null;
    final priceStr = priceCents != null && priceCents > 0
        ? '\$${(priceCents / 100).toStringAsFixed(1)}'
        : '—';
    final isDark = Theme.of(context).brightness == Brightness.dark;
    final color = isCheapest
        ? const Color(0xFF3B82F6) // Blue for cheapest
        : (isDark ? Colors.white : Colors.black);

    Widget? logo;
    if (station.logoUrl != null) {
      logo = ClipOval(
        child: Image.network(
          station.logoUrl!,
          width: 20,
          height: 20,
          fit: BoxFit.cover,
          errorBuilder: (_, __, ___) => Icon(Icons.local_gas_station, size: 16, color: Colors.white),
        ),
      );
    } else {
      logo = Icon(Icons.local_gas_station, size: 16, color: Colors.white);
    }

    return GestureDetector(
      onTap: onTap,
      child: Column(
        mainAxisSize: MainAxisSize.min,
        children: [
          Container(
            padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 4),
            decoration: BoxDecoration(
              color: color,
              borderRadius: BorderRadius.circular(10),
              border: Border.all(color: Colors.white, width: 1.5),
              boxShadow: const [BoxShadow(color: Colors.black38, blurRadius: 3)],
            ),
            child: Row(
              mainAxisSize: MainAxisSize.min,
              children: [
                logo,
                const SizedBox(width: 4),
                Text(
                  priceStr,
                  style: TextStyle(
                    color: isCheapest ? Colors.white : (isDark ? Colors.black : Colors.white),
                    fontWeight: FontWeight.w800,
                    fontSize: 12,
                  ),
                ),
              ],
            ),
          ),
          CustomPaint(
            size: const Size(12, 8),
            painter: _TrianglePainter(color),
          ),
        ],
      ),
    );
  }
}

class _TrianglePainter extends CustomPainter {
  const _TrianglePainter(this.color);
  final Color color;
  @override
  void paint(ui.Canvas canvas, ui.Size size) {
    final paint = ui.Paint()..color = color;
    canvas.drawPath(
      ui.Path()
        ..moveTo(0, 0)
        ..lineTo(size.width, 0)
        ..lineTo(size.width / 2, size.height)
        ..close(),
      paint,
    );
  }

  @override
  bool shouldRepaint(covariant CustomPainter old) => false;
}

class _ClusterMarker extends StatelessWidget {
  const _ClusterMarker({
    required this.stations,
    required this.selectedFuelType,
    required this.cheapestPrice,
    required this.onTap,
  });
  final List<_MapStation> stations;
  final String? selectedFuelType;
  final double? cheapestPrice;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    final isDark = Theme.of(context).brightness == Brightness.dark;
    final count = stations.length;

    // Find cheapest in cluster
    double? clusterCheapest;
    if (selectedFuelType != null) {
      final prices = stations
          .map((s) => s.priceFor(selectedFuelType!))
          .where((p) => p != null)
          .cast<double>();
      if (prices.isNotEmpty) {
        clusterCheapest = prices.reduce((a, b) => a < b ? a : b);
      }
    }

    final isCheapestCluster = cheapestPrice != null && clusterCheapest == cheapestPrice;
    final color = isCheapestCluster
        ? const Color(0xFF3B82F6)
        : (isDark ? Colors.white : Colors.black);

    return GestureDetector(
      onTap: onTap,
      child: Column(
        mainAxisSize: MainAxisSize.min,
        children: [
          Container(
            padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 6),
            decoration: BoxDecoration(
              color: color,
              borderRadius: BorderRadius.circular(14),
              border: Border.all(color: Colors.white, width: 1.5),
              boxShadow: const [BoxShadow(color: Colors.black38, blurRadius: 3)],
            ),
            child: Row(
              mainAxisSize: MainAxisSize.min,
              children: [
                Icon(Icons.local_gas_station, size: 16, color: isCheapestCluster ? Colors.white : (isDark ? Colors.black : Colors.white)),
                const SizedBox(width: 4),
                Text(
                  '$count',
                  style: TextStyle(
                    color: isCheapestCluster ? Colors.white : (isDark ? Colors.black : Colors.white),
                    fontWeight: FontWeight.w800,
                    fontSize: 14,
                  ),
                ),
              ],
            ),
          ),
          CustomPaint(
            size: const Size(12, 8),
            painter: _TrianglePainter(color),
          ),
        ],
      ),
    );
  }
}

List<Marker> buildStationMarkers({
  required List<_MapStation> stations,
  required String? selectedFuelType,
  required double? cheapestPrice,
  required LatLng? userLoc,
  required VoidCallback Function(_MapStation) onStationTap,
  required VoidCallback Function(List<_MapStation>) onClusterTap,
}) {
  final clusters = clusterStations(stations, 0.1);
  final markers = <Marker>[
    for (final cluster in clusters)
      if (cluster.first.lat != null && cluster.first.lon != null)
        Marker(
          point: LatLng(cluster.first.lat!, cluster.first.lon!),
          width: cluster.length > 1 ? 80 : 72,
          height: cluster.length > 1 ? 60 : 48,
          alignment: Alignment.topCenter,
          child: cluster.length == 1
              ? _StationMarker(
                  station: cluster.first,
                  selectedFuelType: selectedFuelType,
                  isCheapest: cheapestPrice != null &&
                      cluster.first.priceFor(selectedFuelType!) == cheapestPrice,
                  onTap: () => onStationTap(cluster.first),
                )
              : _ClusterMarker(
                  stations: cluster,
                  selectedFuelType: selectedFuelType,
                  cheapestPrice: cheapestPrice,
                  onTap: () => onClusterTap(cluster),
                ),
        ),
    if (userLoc != null)
      Marker(
        point: userLoc,
        width: 22,
        height: 22,
        alignment: Alignment.center,
        child: Container(
          decoration: BoxDecoration(
            color: Colors.blue,
            shape: BoxShape.circle,
            border: Border.all(color: Colors.white, width: 3),
            boxShadow: const [
              BoxShadow(color: Colors.black38, blurRadius: 4),
            ],
          ),
        ),
      ),
  ];
  return markers;
}