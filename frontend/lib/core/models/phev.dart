part of models;

double? _d(dynamic v) => v == null ? null : (v as num).toDouble();

class PhevMetrics {
  final String vehicleId;
  final String powertrain;
  final int? periodDays;
  final double? kwhPer100km, lPer100km, costPer100km, costPerKm;
  final double? evCostPerKm, fuelCostPerKm, evCostPer100km, fuelCostPer100km;
  final double totalKm, evKm, iceKm, evRatio;
  final double fuelLitres, chargeKwh, fuelCost, electricityCost, totalCost;
  final double electricityPricePerKwh, fuelPricePerLitre;
  final int fuelEvents, chargeEvents;

  const PhevMetrics({
    required this.vehicleId,
    required this.powertrain,
    this.periodDays,
    this.kwhPer100km,
    this.lPer100km,
    this.costPer100km,
    this.costPerKm,
    this.evCostPerKm,
    this.fuelCostPerKm,
    this.evCostPer100km,
    this.fuelCostPer100km,
    this.totalKm = 0,
    this.evKm = 0,
    this.iceKm = 0,
    this.evRatio = 0,
    this.fuelLitres = 0,
    this.chargeKwh = 0,
    this.fuelCost = 0,
    this.electricityCost = 0,
    this.totalCost = 0,
    this.electricityPricePerKwh = 0,
    this.fuelPricePerLitre = 0,
    this.fuelEvents = 0,
    this.chargeEvents = 0,
  });

  bool get hasActivity =>
      totalKm > 0 || fuelEvents > 0 || chargeEvents > 0 || totalCost > 0;

  factory PhevMetrics.fromJson(Map<String, dynamic> j) => PhevMetrics(
        vehicleId: j['vehicle_id'] as String,
        powertrain: (j['powertrain'] as String?) ?? 'PHEV',
        periodDays: j['period_days'] as int?,
        kwhPer100km: _d(j['kwh_per_100km']),
        lPer100km: _d(j['l_per_100km']),
        costPer100km: _d(j['cost_per_100km']),
        costPerKm: _d(j['cost_per_km']),
        evCostPerKm: _d(j['ev_cost_per_km']),
        fuelCostPerKm: _d(j['fuel_cost_per_km']),
        evCostPer100km: _d(j['ev_cost_per_100km']),
        fuelCostPer100km: _d(j['fuel_cost_per_100km']),
        totalKm: _d(j['total_km']) ?? 0,
        evKm: _d(j['ev_km']) ?? 0,
        iceKm: _d(j['ice_km']) ?? 0,
        evRatio: _d(j['ev_ratio']) ?? 0,
        fuelLitres: _d(j['fuel_litres']) ?? 0,
        chargeKwh: _d(j['charge_kwh']) ?? 0,
        fuelCost: _d(j['fuel_cost']) ?? 0,
        electricityCost: _d(j['electricity_cost']) ?? 0,
        totalCost: _d(j['total_cost']) ?? 0,
        electricityPricePerKwh: _d(j['electricity_price_per_kwh']) ?? 0,
        fuelPricePerLitre: _d(j['fuel_price_per_litre']) ?? 0,
        fuelEvents: j['fuel_events'] as int? ?? 0,
        chargeEvents: j['charge_events'] as int? ?? 0,
      );
}

class PhevTimelineEvent {
  final String id, eventType, title;
  final String? occurredOn, sourceId, notes;
  final int? odometerKm;
  final double? amount, litres, kwh, distanceKm;
  final double? lPer100km, kmPerKwh, costPerKm, evDistanceKm, iceDistanceKm;

  const PhevTimelineEvent({
    required this.id,
    required this.eventType,
    required this.title,
    this.occurredOn,
    this.odometerKm,
    this.amount,
    this.sourceId,
    this.notes,
    this.litres,
    this.kwh,
    this.distanceKm,
    this.lPer100km,
    this.kmPerKwh,
    this.costPerKm,
    this.evDistanceKm,
    this.iceDistanceKm,
  });

  factory PhevTimelineEvent.fromJson(Map<String, dynamic> j) =>
      PhevTimelineEvent(
        id: j['id'] as String,
        eventType: (j['event_type'] as String?) ?? 'trip',
        title: j['title'] as String,
        occurredOn: j['occurred_on'] as String?,
        odometerKm: j['odometer_km'] as int?,
        amount: _d(j['amount']),
        sourceId: j['source_id'] as String?,
        notes: j['notes'] as String?,
        litres: _d(j['litres']),
        kwh: _d(j['kwh']),
        distanceKm: _d(j['distance_km']),
        lPer100km: _d(j['l_per_100km']),
        kmPerKwh: _d(j['km_per_kwh']),
        costPerKm: _d(j['cost_per_km']),
        evDistanceKm: _d(j['ev_distance_km']),
        iceDistanceKm: _d(j['ice_distance_km']),
      );
}

class PhevRecommendation {
  final String type, title, detail, priority;
  final String? recommendedMode;
  final double? estimatedSavingsPer100km;

  const PhevRecommendation({
    this.type = 'mode_switch',
    required this.title,
    required this.detail,
    this.priority = 'medium',
    this.recommendedMode,
    this.estimatedSavingsPer100km,
  });

  factory PhevRecommendation.fromJson(Map<String, dynamic> j) =>
      PhevRecommendation(
        type: (j['type'] as String?) ?? 'mode_switch',
        title: j['title'] as String,
        detail: (j['detail'] as String?) ?? '',
        priority: (j['priority'] as String?) ?? 'medium',
        recommendedMode: j['recommended_mode'] as String?,
        estimatedSavingsPer100km: _d(j['estimated_savings_per_100km']),
      );
}

class PhevRecommendations {
  final String vehicleId, source;
  final List<PhevRecommendation> recommendations;
  final PhevMetrics metrics;

  const PhevRecommendations({
    required this.vehicleId,
    required this.source,
    required this.recommendations,
    required this.metrics,
  });

  factory PhevRecommendations.fromJson(Map<String, dynamic> j) =>
      PhevRecommendations(
        vehicleId: j['vehicle_id'] as String,
        source: (j['source'] as String?) ?? 'deterministic',
        recommendations: ((j['recommendations'] as List?) ?? const [])
            .map((e) => PhevRecommendation.fromJson(e as Map<String, dynamic>))
            .toList(),
        metrics: PhevMetrics.fromJson(j['metrics'] as Map<String, dynamic>),
      );
}
