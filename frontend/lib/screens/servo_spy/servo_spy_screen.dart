/// Servo Spy — premium fuel-price explorer (AUT-1818, shell + Map/List).
///
/// Paid-tier feature: free accounts see the shared [PremiumGate] and never
/// any map/list data (gating requirement from AUT-1813). Paid accounts get a
/// theme-aware Map/List segmented view.
///
/// The map view (AUT-1820) renders live station markers with brand logos and
/// the current vehicle's fuel-type price, highlights the cheapest, and offers
/// a detail bottom sheet with all fuel prices + one-tap navigate.

library;

import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../../community_garage/widgets/premium_gate.dart';
import '../../core/auth_state.dart';
import '../../widgets/servo_spy/servo_spy.dart';
import 'favourite_stations_screen.dart';
import 'servo_spy_station_history_screen.dart';

enum _ServoSpyView { map, list, favourites }

class ServoSpyScreen extends StatefulWidget {
  const ServoSpyScreen({super.key});

  @override
  State<ServoSpyScreen> createState() => _ServoSpyScreenState();
}

class _ServoSpyScreenState extends State<ServoSpyScreen> {
  _ServoSpyView _view = _ServoSpyView.map;

  @override
  Widget build(BuildContext context) {
    final auth = context.watch<AuthState>();
    return Scaffold(
      appBar: AppBar(title: const Text('Servo Spy')),
      body: auth.freeAccount
          ? const PremiumGate(
              lockedReason: 'Servo Spy is a premium member feature.',
            )
          : Column(
              children: [
                Padding(
                  padding: const EdgeInsets.fromLTRB(16, 12, 16, 8),
                  child: SegmentedButton<_ServoSpyView>(
                    segments: const [
                      ButtonSegment(
                        value: _ServoSpyView.map,
                        label: Text('Map'),
                        icon: Icon(Icons.map_outlined),
                      ),
                      ButtonSegment(
                        value: _ServoSpyView.list,
                        label: Text('List'),
                        icon: Icon(Icons.list_alt_outlined),
                      ),
                      ButtonSegment(
                        value: _ServoSpyView.favourites,
                        label: Text('Favourites'),
                        icon: Icon(Icons.favorite_outlined),
                      ),
                    ],
                    selected: {_view},
                    onSelectionChanged: (s) => setState(() => _view = s.first),
                  ),
                ),
                Expanded(
                  child: _view == _ServoSpyView.map
                      ? const _ServoSpyMap()
                      : _view == _ServoSpyView.list
                          ? const _ServoSpyList()
                          : const FavouriteStationsScreen(),
                ),
              ],
            ),
    );
  }
}