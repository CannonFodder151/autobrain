import 'feature_flags.dart';

class AppFeatureFlags {
  static const newDesignSystem = _NewDesignSystemFlag();
  static const improvedResponsive = _ImprovedResponsiveFlag();
  static const darkModeEnhancements = _DarkModeEnhancementsFlag();
  static const accessibilityImprovements = _AccessibilityImprovementsFlag();
  static const bundleOptimization = _BundleOptimizationFlag();
  static const featureFlagsSystem = _FeatureFlagsSystemFlag();
  static const newHomeLayout = _NewHomeLayoutFlag();
  static const advisorV2 = _AdvisorV2Flag();
  static const servoSpyV2 = _ServoSpyV2Flag();
  static const communityGarageV2 = _CommunityGarageV2Flag();
  static const receiptsV2 = _ReceiptsV2Flag();
  static const diagnosticsV2 = _DiagnosticsV2Flag();
  static const fuelPricesV2 = _FuelPricesV2Flag();
  static const valuationV2 = _ValuationV2Flag();
  static const modsV2 = _ModsV2Flag();
  static const logbookV2 = _LogbookV2Flag();
  static const timelineV2 = _TimelineV2Flag();
  static const analyticsV2 = _AnalyticsV2Flag();
  static const notificationsV2 = _NotificationsV2Flag();
  static const partsV2 = _PartsV2Flag();
  static const servicesV2 = _ServicesV2Flag();

  static const List<FeatureFlagConfig> allConfigs = [
    FeatureFlagConfig(
      key: 'new_design_system',
      defaultValue: true,
      description: 'Enable new design system components',
      category: FeatureFlagCategory.ui,
      rollout: FeatureFlagRollout.percentage100,
    ),
    FeatureFlagConfig(
      key: 'improved_responsive',
      defaultValue: true,
      description: 'Enable improved responsive utilities',
      category: FeatureFlagCategory.ui,
      rollout: FeatureFlagRollout.percentage100,
    ),
    FeatureFlagConfig(
      key: 'dark_mode_enhancements',
      defaultValue: true,
      description: 'Enable enhanced dark mode support',
      category: FeatureFlagCategory.ui,
      rollout: FeatureFlagRollout.percentage100,
    ),
    FeatureFlagConfig(
      key: 'accessibility_improvements',
      defaultValue: true,
      description: 'Enable accessibility improvements (WCAG)',
      category: FeatureFlagCategory.ui,
      rollout: FeatureFlagRollout.percentage100,
    ),
    FeatureFlagConfig(
      key: 'bundle_optimization',
      defaultValue: false,
      description: 'Enable Flutter web bundle size optimizations',
      category: FeatureFlagCategory.experimental,
      rollout: FeatureFlagRollout.percentage10,
    ),
    FeatureFlagConfig(
      key: 'feature_flags_system',
      defaultValue: true,
      description: 'Enable feature flags system',
      category: FeatureFlagCategory.internal,
      rollout: FeatureFlagRollout.percentage100,
    ),
    FeatureFlagConfig(
      key: 'new_home_layout',
      defaultValue: false,
      description: 'Enable new home screen layout',
      category: FeatureFlagCategory.experimental,
      rollout: FeatureFlagRollout.percentage25,
    ),
    FeatureFlagConfig(
      key: 'advisor_v2',
      defaultValue: false,
      description: 'Enable Ownership Advisor v2',
      category: FeatureFlagCategory.beta,
      rollout: FeatureFlagRollout.percentage25,
      minTier: UserTier.premium,
    ),
    FeatureFlagConfig(
      key: 'servo_spy_v2',
      defaultValue: false,
      description: 'Enable Servo Spy v2',
      category: FeatureFlagCategory.beta,
      rollout: FeatureFlagRollout.percentage25,
    ),
    FeatureFlagConfig(
      key: 'community_garage_v2',
      defaultValue: false,
      description: 'Enable Community Garage v2',
      category: FeatureFlagCategory.beta,
      rollout: FeatureFlagRollout.percentage25,
    ),
    FeatureFlagConfig(
      key: 'receipts_v2',
      defaultValue: false,
      description: 'Enable Receipts v2',
      category: FeatureFlagCategory.beta,
      rollout: FeatureFlagRollout.percentage25,
    ),
    FeatureFlagConfig(
      key: 'diagnostics_v2',
      defaultValue: false,
      description: 'Enable Diagnostics v2',
      category: FeatureFlagCategory.beta,
      rollout: FeatureFlagRollout.percentage25,
    ),
    FeatureFlagConfig(
      key: 'fuel_prices_v2',
      defaultValue: false,
      description: 'Enable Fuel Prices v2',
      category: FeatureFlagCategory.beta,
      rollout: FeatureFlagRollout.percentage25,
    ),
    FeatureFlagConfig(
      key: 'valuation_v2',
      defaultValue: false,
      description: 'Enable Valuation v2',
      category: FeatureFlagCategory.beta,
      rollout: FeatureFlagRollout.percentage25,
    ),
    FeatureFlagConfig(
      key: 'mods_v2',
      defaultValue: false,
      description: 'Enable Mods v2',
      category: FeatureFlagCategory.beta,
      rollout: FeatureFlagRollout.percentage25,
    ),
    FeatureFlagConfig(
      key: 'logbook_v2',
      defaultValue: false,
      description: 'Enable Logbook v2',
      category: FeatureFlagCategory.beta,
      rollout: FeatureFlagRollout.percentage25,
    ),
    FeatureFlagConfig(
      key: 'timeline_v2',
      defaultValue: false,
      description: 'Enable Timeline v2',
      category: FeatureFlagCategory.beta,
      rollout: FeatureFlagRollout.percentage25,
    ),
    FeatureFlagConfig(
      key: 'analytics_v2',
      defaultValue: false,
      description: 'Enable Analytics v2',
      category: FeatureFlagCategory.beta,
      rollout: FeatureFlagRollout.percentage25,
    ),
    FeatureFlagConfig(
      key: 'notifications_v2',
      defaultValue: false,
      description: 'Enable Notifications v2',
      category: FeatureFlagCategory.beta,
      rollout: FeatureFlagRollout.percentage25,
    ),
    FeatureFlagConfig(
      key: 'parts_v2',
      defaultValue: false,
      description: 'Enable Parts v2',
      category: FeatureFlagCategory.beta,
      rollout: FeatureFlagRollout.percentage25,
    ),
    FeatureFlagConfig(
      key: 'services_v2',
      defaultValue: false,
      description: 'Enable Services v2',
      category: FeatureFlagCategory.beta,
      rollout: FeatureFlagRollout.percentage25,
    ),
  ];
}

class _NewDesignSystemFlag extends FeatureFlag {
  const _NewDesignSystemFlag();

  @override
  String get key => 'new_design_system';

  @override
  bool get defaultValue => true;

  @override
  String? get description => 'Enable new design system components';

  @override
  FeatureFlagCategory get category => FeatureFlagCategory.ui;

  @override
  FeatureFlagRollout get rollout => FeatureFlagRollout.percentage100;
}

class _ImprovedResponsiveFlag extends FeatureFlag {
  const _ImprovedResponsiveFlag();

  @override
  String get key => 'improved_responsive';

  @override
  bool get defaultValue => true;

  @override
  String? get description => 'Enable improved responsive utilities';

  @override
  FeatureFlagCategory get category => FeatureFlagCategory.ui;

  @override
  FeatureFlagRollout get rollout => FeatureFlagRollout.percentage100;
}

class _DarkModeEnhancementsFlag extends FeatureFlag {
  const _DarkModeEnhancementsFlag();

  @override
  String get key => 'dark_mode_enhancements';

  @override
  bool get defaultValue => true;

  @override
  String? get description => 'Enable enhanced dark mode support';

  @override
  FeatureFlagCategory get category => FeatureFlagCategory.ui;

  @override
  FeatureFlagRollout get rollout => FeatureFlagRollout.percentage100;
}

class _AccessibilityImprovementsFlag extends FeatureFlag {
  const _AccessibilityImprovementsFlag();

  @override
  String get key => 'accessibility_improvements';

  @override
  bool get defaultValue => true;

  @override
  String? get description => 'Enable accessibility improvements (WCAG)';

  @override
  FeatureFlagCategory get category => FeatureFlagCategory.ui;

  @override
  FeatureFlagRollout get rollout => FeatureFlagRollout.percentage100;
}

class _BundleOptimizationFlag extends FeatureFlag {
  const _BundleOptimizationFlag();

  @override
  String get key => 'bundle_optimization';

  @override
  bool get defaultValue => false;

  @override
  String? get description => 'Enable Flutter web bundle size optimizations';

  @override
  FeatureFlagCategory get category => FeatureFlagCategory.experimental;

  @override
  FeatureFlagRollout get rollout => FeatureFlagRollout.percentage10;
}

class _FeatureFlagsSystemFlag extends FeatureFlag {
  const _FeatureFlagsSystemFlag();

  @override
  String get key => 'feature_flags_system';

  @override
  bool get defaultValue => true;

  @override
  String? get description => 'Enable feature flags system';

  @override
  FeatureFlagCategory get category => FeatureFlagCategory.internal;

  @override
  FeatureFlagRollout get rollout => FeatureFlagRollout.percentage100;
}

class _NewHomeLayoutFlag extends FeatureFlag {
  const _NewHomeLayoutFlag();

  @override
  String get key => 'new_home_layout';

  @override
  bool get defaultValue => false;

  @override
  String? get description => 'Enable new home screen layout';

  @override
  FeatureFlagCategory get category => FeatureFlagCategory.experimental;

  @override
  FeatureFlagRollout get rollout => FeatureFlagRollout.percentage25;
}

class _AdvisorV2Flag extends FeatureFlag {
  const _AdvisorV2Flag();

  @override
  String get key => 'advisor_v2';

  @override
  bool get defaultValue => false;

  @override
  String? get description => 'Enable Ownership Advisor v2';

  @override
  FeatureFlagCategory get category => FeatureFlagCategory.beta;

  @override
  FeatureFlagRollout get rollout => FeatureFlagRollout.percentage25;

  @override
  UserTier get minTier => UserTier.premium;
}

class _ServoSpyV2Flag extends FeatureFlag {
  const _ServoSpyV2Flag();

  @override
  String get key => 'servo_spy_v2';

  @override
  bool get defaultValue => false;

  @override
  String? get description => 'Enable Servo Spy v2';

  @override
  FeatureFlagCategory get category => FeatureFlagCategory.beta;

  @override
  FeatureFlagRollout get rollout => FeatureFlagRollout.percentage25;
}

class _CommunityGarageV2Flag extends FeatureFlag {
  const _CommunityGarageV2Flag();

  @override
  String get key => 'community_garage_v2';

  @override
  bool get defaultValue => false;

  @override
  String? get description => 'Enable Community Garage v2';

  @override
  FeatureFlagCategory get category => FeatureFlagCategory.beta;

  @override
  FeatureFlagRollout get rollout => FeatureFlagRollout.percentage25;
}

class _ReceiptsV2Flag extends FeatureFlag {
  const _ReceiptsV2Flag();

  @override
  String get key => 'receipts_v2';

  @override
  bool get defaultValue => false;

  @override
  String? get description => 'Enable Receipts v2';

  @override
  FeatureFlagCategory get category => FeatureFlagCategory.beta;

  @override
  FeatureFlagRollout get rollout => FeatureFlagRollout.percentage25;
}

class _DiagnosticsV2Flag extends FeatureFlag {
  const _DiagnosticsV2Flag();

  @override
  String get key => 'diagnostics_v2';

  @override
  bool get defaultValue => false;

  @override
  String? get description => 'Enable Diagnostics v2';

  @override
  FeatureFlagCategory get category => FeatureFlagCategory.beta;

  @override
  FeatureFlagRollout get rollout => FeatureFlagRollout.percentage25;
}

class _FuelPricesV2Flag extends FeatureFlag {
  const _FuelPricesV2Flag();

  @override
  String get key => 'fuel_prices_v2';

  @override
  bool get defaultValue => false;

  @override
  String? get description => 'Enable Fuel Prices v2';

  @override
  FeatureFlagCategory get category => FeatureFlagCategory.beta;

  @override
  FeatureFlagRollout get rollout => FeatureFlagRollout.percentage25;
}

class _ValuationV2Flag extends FeatureFlag {
  const _ValuationV2Flag();

  @override
  String get key => 'valuation_v2';

  @override
  bool get defaultValue => false;

  @override
  String? get description => 'Enable Valuation v2';

  @override
  FeatureFlagCategory get category => FeatureFlagCategory.beta;

  @override
  FeatureFlagRollout get rollout => FeatureFlagRollout.percentage25;
}

class _ModsV2Flag extends FeatureFlag {
  const _ModsV2Flag();

  @override
  String get key => 'mods_v2';

  @override
  bool get defaultValue => false;

  @override
  String? get description => 'Enable Mods v2';

  @override
  FeatureFlagCategory get category => FeatureFlagCategory.beta;

  @override
  FeatureFlagRollout get rollout => FeatureFlagRollout.percentage25;
}

class _LogbookV2Flag extends FeatureFlag {
  const _LogbookV2Flag();

  @override
  String get key => 'logbook_v2';

  @override
  bool get defaultValue => false;

  @override
  String? get description => 'Enable Logbook v2';

  @override
  FeatureFlagCategory get category => FeatureFlagCategory.beta;

  @override
  FeatureFlagRollout get rollout => FeatureFlagRollout.percentage25;
}

class _TimelineV2Flag extends FeatureFlag {
  const _TimelineV2Flag();

  @override
  String get key => 'timeline_v2';

  @override
  bool get defaultValue => false;

  @override
  String? get description => 'Enable Timeline v2';

  @override
  FeatureFlagCategory get category => FeatureFlagCategory.beta;

  @override
  FeatureFlagRollout get rollout => FeatureFlagRollout.percentage25;
}

class _AnalyticsV2Flag extends FeatureFlag {
  const _AnalyticsV2Flag();

  @override
  String get key => 'analytics_v2';

  @override
  bool get defaultValue => false;

  @override
  String? get description => 'Enable Analytics v2';

  @override
  FeatureFlagCategory get category => FeatureFlagCategory.beta;

  @override
  FeatureFlagRollout get rollout => FeatureFlagRollout.percentage25;
}

class _NotificationsV2Flag extends FeatureFlag {
  const _NotificationsV2Flag();

  @override
  String get key => 'notifications_v2';

  @override
  bool get defaultValue => false;

  @override
  String? get description => 'Enable Notifications v2';

  @override
  FeatureFlagCategory get category => FeatureFlagCategory.beta;

  @override
  FeatureFlagRollout get rollout => FeatureFlagRollout.percentage25;
}

class _PartsV2Flag extends FeatureFlag {
  const _PartsV2Flag();

  @override
  String get key => 'parts_v2';

  @override
  bool get defaultValue => false;

  @override
  String? get description => 'Enable Parts v2';

  @override
  FeatureFlagCategory get category => FeatureFlagCategory.beta;

  @override
  FeatureFlagRollout get rollout => FeatureFlagRollout.percentage25;
}

class _ServicesV2Flag extends FeatureFlag {
  const _ServicesV2Flag();

  @override
  String get key => 'services_v2';

  @override
  bool get defaultValue => false;

  @override
  String? get description => 'Enable Services v2';

  @override
  FeatureFlagCategory get category => FeatureFlagCategory.beta;

  @override
  FeatureFlagRollout get rollout => FeatureFlagRollout.percentage25;
}