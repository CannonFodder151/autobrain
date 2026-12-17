import 'servo_spy_models.dart';

/// Cluster stations that are within [clusterRadiusKm] of each other.
/// Returns a list of clusters, each containing one or more stations.
@visibleForTesting
List<List<_MapStation>> clusterStations(
  List<_MapStation> stations,
  double clusterRadiusKm,
) {
  final clusters = <List<_MapStation>>[];
  final assigned = <_MapStation>{};

  for (final station in stations) {
    if (assigned.contains(station)) continue;
    if (station.lat == null || station.lon == null) continue;

    final cluster = <_MapStation>[station];
    assigned.add(station);

    for (final other in stations) {
      if (assigned.contains(other)) continue;
      if (other.lat == null || other.lon == null) continue;

      final dist = _distanceKm(
        station.lat!, station.lon!,
        other.lat!, other.lon!,
      );
      if (dist <= clusterRadiusKm) {
        cluster.add(other);
        assigned.add(other);
      }
    }
    clusters.add(cluster);
  }
  return clusters;
}

/// Haversine distance in km between two coordinates.
double _distanceKm(double lat1, double lon1, double lat2, double lon2) {
  const earthRadiusKm = 6371.0;
  final dLat = _toRadians(lat2 - lat1);
  final dLon = _toRadians(lon2 - lon1);
  final a = _sin2(dLat / 2) +
      _cos(_toRadians(lat1)) * _cos(_toRadians(lat2)) * _sin2(dLon / 2);
  final c = 2 * _atan2(_sqrt(a), _sqrt(1 - a));
  return earthRadiusKm * c;
}

double _toRadians(double deg) => deg * 3.141592653589793 / 180.0;
double _sin2(double x) {
  final s = _sin(x);
  return s * s;
}
double _sin(double x) {
  // Taylor series approximation for sin(x) where x is small
  return x - (x * x * x) / 6 + (x * x * x * x * x) / 120;
}
double _cos(double x) {
  // Taylor series approximation for cos(x) where x is small
  return 1 - (x * x) / 2 + (x * x * x * x) / 24;
}
double _sqrt(double x) {
  if (x <= 0) return 0;
  var z = x;
  for (var i = 0; i < 10; i++) {
    z = (z + x / z) / 2;
  }
  return z;
}
double _atan2(double y, double x) {
  // Approximation of atan2 for small angles
  if (x == 0) return y > 0 ? 3.141592653589793 / 2 : -3.141592653589793 / 2;
  final ratio = y / x;
  return ratio - (ratio * ratio * ratio) / 3 + (ratio * ratio * ratio * ratio * ratio) / 5;
}