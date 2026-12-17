import 'package:flutter/material.dart';
import 'package:flutter_map/flutter_map.dart';
import 'package:latlong2/latlong.dart';
import 'package:provider/provider.dart';

import '../../core/api_client.dart';
import '../../core/auth_state.dart';
import '../../core/fuel_types.dart';
import '../../core/geoloc.dart';
import '../../core/models.dart';
import '../../services/fuel_prices_api.dart';
import 'servo_spy_models.dart';
import 'servo_spy_clustering.dart';
import 'servo_spy_markers.dart';
import 'servo_spy_sheet.dart';

/// Empty key -> empty string. Non-empty key -> `?key=<key>` (CARTO's
/// required parameter name for raster basemaps; `api_key` is the old name
/// and is silently ignored, leaving the "API key required" watermark).
@visibleForTesting
String cartoKeyParam(String key) => key.isEmpty ? '' : '?key=$key';

const String _kCartoApiKey = String.fromEnvironment('CARTO_API_KEY');
final String _kCartoKeyParam = cartoKeyParam(_kCartoApiKey);

static const _auCenter = LatLng(-25.2744, 133.7751);

class _ServoSpyMap extends StatefulWidget {
  const _ServoSpyMap();

  @override
  State<_ServoSpyMap> createState() => _ServoSpyMapState();
}

class _ServoSpyMapState extends State<_ServoSpyMap> {
  bool _loading = true;
  String? _error;
  LatLng? _userLoc;
  bool _locationDenied = false;
  List<_MapStation> _stations = const [];
  List<String> _fuelTypes = List<String>.from(defaultFuelTypes);
  String? _selectedFuelType;
  String? _vehicleId;  // AUT-2053: for $/km + avg fill cost projection
  double _maxDistanceKm = 5000;
  final MapController _mapController = MapController();
  LatLng? _mapCenter;

  void _onMapEvent(MapEvent event) {
    if (event is MapEventMoveEnd) {
      _mapCenter = event.camera.center;
      if (mounted) setState(() {});
    }
  }

  void _recenter() {
    if (_userLoc == null) return;
    _mapController.move(_userLoc!, _mapController.camera.zoom);
  }

  @override
  void initState() {
    super.initState();
    _bootstrap();
  }

  Future<void> _bootstrap() async {
    setState(() => _loading = true);
    _error = null;

    final pos = await getCurrentPosition();
    if (pos != null) {
      _userLoc = LatLng(pos['latitude']!, pos['longitude']!);
      _locationDenied = false;
    } else {
      _locationDenied = true;
    }

    if (!mounted) return;

    if (_userLoc == null) {
      setState(() {
        _loading = false;
        _error = 'Enable location to find nearby stations.';
      });
      return;
    }

    try {
      final api = context.read<AuthState>().api;
      final vData = await api.get('/vehicles') as List;
      final vehicles = vData
          .map((e) => Vehicle.fromJson(e as Map<String, dynamic>))
          .toList();
      final current = Vehicle.resolveSelection(vehicles, null);
      _vehicleId = current?.id;
      _selectedFuelType = current?.fuelType;

      _fuelTypes = await fetchFuelTypes(api);
      if (_selectedFuelType == null || !_fuelTypes.contains(_selectedFuelType)) {
        _selectedFuelType = _fuelTypes.isNotEmpty ? _fuelTypes.first : null;
      }

      await _fetchStations();
    } on ApiException catch (e) {
      if (!mounted) return;
      setState(() => _error = 'Could not reach the server (${e.statusCode}).');
    } catch (_) {
      if (!mounted) return;
      setState(() => _error = 'Could not load data. Check your connection.');
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  Future<void> _fetchStations() async {
    if (_userLoc == null) return;
    setState(() => _loading = true);
    try {
      final api = context.read<AuthState>().api;
      final params = <String, String>{
        'lat': _userLoc!.latitude.toStringAsFixed(6),
        'lon': _userLoc!.longitude.toStringAsFixed(6),
        'radius_km': _maxDistanceKm.toInt().toString(),
        'limit': '50',
      };
      if (_vehicleId != null) params['vehicle_id'] = _vehicleId!;
      final qs = params.entries
          .map((e) => '${e.key}=${Uri.encodeComponent(e.value)}')
          .join('&');
      final data = await api.get('/fuel/stations?$qs') as List;
      final rows = data
          .map((e) => _MapStation.fromApi(e as Map<String, dynamic>))
          .toList();
      if (!mounted) return;
      setState(() {
        _stations = rows;
        _loading = false;
      });
    } on ApiException catch (e) {
      if (!mounted) return;
      setState(() => _error = 'Failed to load stations (${e.statusCode}).');
    } catch (_) {
      if (!mounted) return;
      setState(() => _error = 'Failed to load stations.');
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  double? get _cheapestPrice {
    if (_selectedFuelType == null) return null;
    final prices = _stations
        .map((s) => s.priceFor(_selectedFuelType!))
        .where((p) => p != null)
        .cast<double>();
    if (prices.isEmpty) return null;
    return prices.reduce((a, b) => a < b ? a : b);
  }

  void _openStation(_MapStation s) {
    showStationSheet(context, s, _userLoc);
  }

  void _openStationCluster(List<_MapStation> cluster) {
    if (cluster.length == 1) {
      _openStation(cluster.first);
      return;
    }
    showStationClusterSheet(context, cluster, _selectedFuelType, _cheapestPrice, _openStation);
  }

  void _openFilter() {
    String fuel = _selectedFuelType ?? (_fuelTypes.isNotEmpty ? _fuelTypes.first : '91');
    showModalBottomSheet(
      context: context,
      isScrollControlled: true,
      builder: (ctx) => StatefulBuilder(
        builder: (ctx, setSheet) => Padding(
          padding: const EdgeInsets.fromLTRB(16, 20, 16, 32),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text('Filters', style: Theme.of(context).textTheme.titleMedium),
              const SizedBox(height: 16),
              DropdownButtonFormField<String>(
                initialValue: fuel,
                decoration: const InputDecoration(
                  labelText: 'Fuel type',
                  border: OutlineInputBorder(),
                  isDense: true,
                ),
                items: _fuelTypes
                    .map((f) => DropdownMenuItem(value: f, child: Text(f)))
                    .toList(),
                onChanged: (v) => setSheet(() => fuel = v ?? fuel),
              ),
              const SizedBox(height: 16),
              Align(
                alignment: AlignmentDirectional.centerEnd,
                child: FilledButton(
                  onPressed: () {
                    Navigator.of(ctx).pop();
                    setState(() {
                      _selectedFuelType = fuel;
                    });
                    _fetchStations();
                  },
                  child: const Text('Apply'),
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final isDark = Theme.of(context).brightness == Brightness.dark;
    final scheme = Theme.of(context).colorScheme;
    final LatLng center = _userLoc ?? _auCenter;

    final markers = buildStationMarkers(
      stations: _stations,
      selectedFuelType: _selectedFuelType,
      cheapestPrice: _cheapestPrice,
      userLoc: _userLoc,
      onStationTap: _openStation,
      onClusterTap: _openStationCluster,
    );

    final showEmpty = !_loading &&
        _error == null &&
        _userLoc != null &&
        _stations.isEmpty;

    return Column(
      children: [
        if (_locationDenied)
          Container(
            width: double.infinity,
            color: Colors.amber.withOpacity(0.15),
            padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 8),
            child: const Text(
              'Location off — showing stations in the selected region. '
              'Enable location for nearby results.',
              style: TextStyle(fontSize: 12),
            ),
          ),
        Row(
          children: [
            if (_locationDenied)
              IconButton(
                tooltip: 'Enable location',
                icon: const Icon(Icons.location_disabled),
                onPressed: _bootstrap,
              ),
            const Spacer(),
            IconButton(
              tooltip: 'Refresh',
              icon: const Icon(Icons.refresh),
              onPressed: _bootstrap,
            ),
            IconButton(
              tooltip: 'Filters',
              icon: const Icon(Icons.filter_alt_outlined),
              onPressed: _openFilter,
            ),
          ],
        ),
        if (_selectedFuelType != null)
          SingleChildScrollView(
            scrollDirection: Axis.horizontal,
            padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 4),
            child: Row(
              children: [
                for (final ft in _fuelTypes)
                  Padding(
                    padding: const EdgeInsets.only(right: 8),
                    child: ChoiceChip(
                      label: Text(ft),
                      selected: ft == _selectedFuelType,
                      onSelected: (_) {
                        setState(() => _selectedFuelType = ft);
                        _fetchStations();
                      },
                    ),
                  ),
              ],
            ),
          ),
        Expanded(
          child: Stack(
            children: [
              Container(color: scheme.surfaceContainerHighest),
              FlutterMap(
                mapController: _mapController,
                options: MapOptions(
                  initialCenter: center,
                  initialZoom: _userLoc != null ? 12 : 11,
                  interactionOptions: InteractionOptions(
                    flags: InteractiveFlag.all & ~InteractiveFlag.rotate,
                  ),
                  onMapEvent: _onMapEvent,
                ),
                children: [
                  TileLayer(
                    urlTemplate: isDark
                        ? 'https://{s}.basemaps.cartocdn.com/dark_all/{z}/{x}/{y}{r}.png${_kCartoKeyParam}'
                        : 'https://{s}.basemaps.cartocdn.com/light_all/{z}/{x}/{y}{r}.png${_kCartoKeyParam}',
                    subdomains: const ['a', 'b', 'c', 'd'],
                    userAgentPackageName: 'com.autobrain',
                  ),
                  MarkerLayer(markers: markers),
                ],
              ),
              if (_loading)
                const Positioned.fill(
                  child: ColoredBox(
                    color: Color(0x66000000),
                    child: Center(child: CircularProgressIndicator()),
                  ),
                ),
              if (showEmpty)
                Positioned.fill(
                  child: Center(
                    child: Container(
                      margin: const EdgeInsets.all(24),
                      padding: const EdgeInsets.all(16),
                      decoration: BoxDecoration(
                        color: scheme.surface.withOpacity(0.95),
                        borderRadius: BorderRadius.circular(12),
                      ),
                      child: Column(
                        mainAxisSize: MainAxisSize.min,
                        children: [
                          Icon(Icons.local_gas_station_outlined,
                              size: 40, color: scheme.onSurfaceVariant),
                          const SizedBox(height: 8),
                          Text(
                            'No fuel stations within ${_maxDistanceKm.toInt()} km.',
                            style: Theme.of(context).textTheme.titleSmall,
                            textAlign: TextAlign.center,
                          ),
                          const SizedBox(height: 4),
                          Text(
                            'Try increasing the distance in Filters.',
                            style: Theme.of(context)
                                .textTheme
                                .bodySmall
                                ?.copyWith(color: scheme.onSurfaceVariant),
                            textAlign: TextAlign.center,
                          ),
                          const SizedBox(height: 12),
                          FilledButton.tonal(
                            onPressed: _openFilter,
                            child: const Text('Adjust filters'),
                          ),
                        ],
                      ),
                    ),
                  ),
                ),
              if (_error != null && !_loading)
                Positioned(
                  left: 16,
                  right: 16,
                  top: 16,
                  child: Container(
                    padding: const EdgeInsets.all(12),
                    decoration: BoxDecoration(
                      color: scheme.errorContainer,
                      borderRadius: BorderRadius.circular(12),
                    ),
                    child: Row(
                      children: [
                        Icon(Icons.error_outline, color: scheme.onErrorContainer),
                        const SizedBox(width: 8),
                        Expanded(
                          child: Text(
                            'Prices unavailable: $_error',
                            style: TextStyle(color: scheme.onErrorContainer),
                          ),
                        ),
                        TextButton(onPressed: _bootstrap, child: const Text('Retry')),
                      ],
                    ),
                  ),
                ),
              Positioned(
                left: 0,
                right: 0,
                bottom: 0,
                child: Container(
                  color: scheme.scrim.withOpacity(0.6),
                  padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 2),
                  child: const Text(
                    '© OpenStreetMap contributors © CARTO',
                    style: TextStyle(color: Colors.white, fontSize: 11),
                  ),
                ),
              ),
              if (_userLoc != null)
                Positioned(
                  right: 16,
                  bottom: 28,
                  child: FloatingActionButton.small(
                    heroTag: 'servoSpyRecenter',
                    tooltip: 'Center on your location',
                    onPressed: _recenter,
                    child: const Icon(Icons.my_location),
                  ),
                ),
            ],
          ),
        ),
      ],
    );
  }
}