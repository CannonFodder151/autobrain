import 'package:flutter/foundation.dart';
import 'package:flutter/material.dart';

import '../../core/auth_state.dart';
import '../../widgets/responsive.dart';
import '../../screens/advisor/car_check_screen.dart';
import '../../screens/advisor/overview_screen.dart';
import '../../screens/analytics/analytics_screen.dart';
import '../../screens/community_garage/community_garage_screen.dart'
    hide CommunityGarageScreen;
import '../../screens/diagnostics/diagnostics_screen.dart';
import '../../screens/fuel/fuel_screen.dart';
import '../../screens/fuel/petrol_price_map_screen.dart';
import '../../screens/logbook/logbook_screen.dart';
import '../../screens/mods/mods_screen.dart';
import '../../screens/notifications/notifications_screen.dart';
import '../../screens/obd/obd_screen.dart';
import '../../screens/parts/parts_screen.dart';
import '../../screens/receipts/receipts_screen.dart';
import '../../screens/servo_spy/servo_spy_screen.dart';
import '../../screens/valuation/valuation_screen.dart';
import '../../screens/vehicles/vehicle_timeline_screen.dart';
import '../../services/service_list_screen.dart';
import 'home_feature_tile.dart';

class HomeFeatureGrid extends StatelessWidget {
  const HomeFeatureGrid({required this.vehicle, super.key});
  final Vehicle vehicle;

  @override
  Widget build(BuildContext context) {
    final isDesktop = context.isDesktop;
    final items = [
      HomeFeature('Timeline', Icons.timeline, const Color(0xFF0B6B6A),
          VehicleTimelineScreen(vehicleId: vehicle.id)),
      HomeFeature('Services', Icons.build, const Color(0xFF2563EB),
          ServiceListScreen(vehicleId: vehicle.id)),
      HomeFeature('Fuel', Icons.local_gas_station, const Color(0xFF16A34A),
          FuelScreen(vehicleId: vehicle.id)),
      if (!vehicle.clubReg)
        HomeFeature('Logbook', Icons.book, const Color(0xFF0D9488),
            LogbookScreen(vehicleId: vehicle.id)),
      HomeFeature('Diagnostics', Icons.medical_services, const Color(0xFFEA580C),
          DiagnosticsScreen(vehicleId: vehicle.id)),
      HomeFeature('Mods', Icons.tune, const Color(0xFF7C3AED),
          ModsScreen(vehicleId: vehicle.id)),
      HomeFeature('Receipts', Icons.receipt_long, const Color(0xFFDB2777),
          ReceiptsScreen(vehicleId: vehicle.id)),
      HomeFeature('Parts', Icons.inventory_2, const Color(0xFF0891B2),
          PartsScreen(vehicle: vehicle)),
      HomeFeature('Valuation', Icons.sell, const Color(0xFF059669),
          ValuationScreen(vehicleId: vehicle.id)),
      const HomeFeature('Car Check', Icons.fact_check, Color(0xFF7C3AED),
          CarCheckScreen()),
      HomeFeature('Analytics', Icons.insights, const Color(0xFFCA8A04),
          AnalyticsScreen(vehicleId: vehicle.id)),
      HomeFeature('Notifications', Icons.notifications_active,
          const Color(0xFF0E7490), NotificationsScreen(vehicleId: vehicle.id)),
      if (!kIsWeb)
        HomeFeature('OBD', Icons.settings_input_component, const Color(0xFF334155),
            ObdScreen(vehicleId: vehicle.id)),
      HomeFeature('Ownership Advisor', Icons.insights,
          const Color(0xFF6366F1),
          _AdvisorEntry(vehicle: vehicle)),
      const HomeFeature('Servo Spy', Icons.local_gas_station, Color(0xFFF59E0B),
          ServoSpyScreen()),
      const HomeFeature('Petrol Prices', Icons.local_gas_station, Color(0xFF059669),
          PetrolPriceMapScreen(state: 'WA')),
      const HomeFeature('Community Garage', Icons.groups, Color(0xFF0D9488),
          CommunityGarageScreen()),
    ];
    final width = MediaQuery.of(context).size.width;
    final cols = isDesktop
        ? (width > 1400 ? 4 : 3)
        : 2;
    return GridView.count(
      crossAxisCount: cols,
      shrinkWrap: true,
      physics: const NeverScrollableScrollPhysics(),
      mainAxisSpacing: isDesktop ? 10 : 12,
      crossAxisSpacing: isDesktop ? 10 : 12,
      childAspectRatio: isDesktop ? 1.35 : 0.92,
      children: [
        for (final f in items)
          HomeFeatureTile(feature: f),
      ],
    );
  }
}

/// Bridges the home grid to the Ownership Advisor entry point. The overview
/// screen needs the live vehicleId, which the grid already filters for on
/// `_Feature`s that need a vehicle; this indirection unpacks the id.
class _AdvisorEntry extends StatelessWidget {
  const _AdvisorEntry({required this.vehicle});
  final Vehicle vehicle;

  @override
  Widget build(BuildContext context) =>
      AdvisorOverviewScreen(vehicleId: vehicle.id);
}