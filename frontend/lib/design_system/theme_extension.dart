import 'package:flutter/material.dart';
import 'tokens.dart';

class AppThemeExtension extends ThemeExtension<AppThemeExtension> {
  const AppThemeExtension({
    this.colors = const _AppColors(),
    this.spacing = const _AppSpacing(),
    this.borderRadius = const _AppBorderRadius(),
    this.shadows = const _AppShadows(),
    this.typography = const _AppTypography(),
    this.elevation = const _AppElevation(),
    this.animation = const _AppAnimation(),
    this.breakpoints = const _AppBreakpoints(),
  });

  final _AppColors colors;
  final _AppSpacing spacing;
  final _AppBorderRadius borderRadius;
  final _AppShadows shadows;
  final _AppTypography typography;
  final _AppElevation elevation;
  final _AppAnimation animation;
  final _AppBreakpoints breakpoints;

  @override
  AppThemeExtension copyWith({
    _AppColors? colors,
    _AppSpacing? spacing,
    _AppBorderRadius? borderRadius,
    _AppShadows? shadows,
    _AppTypography? typography,
    _AppElevation? elevation,
    _AppAnimation? animation,
    _AppBreakpoints? breakpoints,
  }) {
    return AppThemeExtension(
      colors: colors ?? this.colors,
      spacing: spacing ?? this.spacing,
      borderRadius: borderRadius ?? this.borderRadius,
      shadows: shadows ?? this.shadows,
      typography: typography ?? this.typography,
      elevation: elevation ?? this.elevation,
      animation: animation ?? this.animation,
      breakpoints: breakpoints ?? this.breakpoints,
    );
  }

  @override
  AppThemeExtension lerp(ThemeExtension<AppThemeExtension>? other, double t) {
    if (other is! AppThemeExtension) return this;
    return AppThemeExtension(
      colors: _AppColors.lerp(colors, other.colors, t),
      spacing: _AppSpacing.lerp(spacing, other.spacing, t),
      borderRadius: _AppBorderRadius.lerp(borderRadius, other.borderRadius, t),
      shadows: _AppShadows.lerp(shadows, other.shadows, t),
      typography: _AppTypography.lerp(typography, other.typography, t),
      elevation: _AppElevation.lerp(elevation, other.elevation, t),
      animation: _AppAnimation.lerp(animation, other.animation, t),
      breakpoints: _AppBreakpoints.lerp(breakpoints, other.breakpoints, t),
    );
  }

  static AppThemeExtension of(BuildContext context) {
    return Theme.of(context).extension<AppThemeExtension>() ?? const AppThemeExtension();
  }
}

class _AppColors {
  const _AppColors();

  static const primary = AppColors.primary;
  static const primaryDark = AppColors.primaryDark;
  static const primaryLight = AppColors.primaryLight;
  static const secondary = AppColors.secondary;
  static const accent = AppColors.accent;
  static const success = AppColors.success;
  static const warning = AppColors.warning;
  static const error = AppColors.error;
  static const info = AppColors.info;

  static const bgDark = AppColors.bgDark;
  static const surfaceDark = AppColors.surfaceDark;
  static const cardDark = AppColors.cardDark;
  static const bgLight = AppColors.bgLight;
  static const surfaceLight = AppColors.surfaceLight;
  static const cardLight = AppColors.cardLight;

  static const textPrimaryDark = AppColors.textPrimaryDark;
  static const textSecondaryDark = AppColors.textSecondaryDark;
  static const textPrimaryLight = AppColors.textPrimaryLight;
  static const textSecondaryLight = AppColors.textSecondaryLight;

  static const borderDark = AppColors.borderDark;
  static const borderLight = AppColors.borderLight;

  static const overlayDark = AppColors.overlayDark;
  static const overlayLight = AppColors.overlayLight;

  static _AppColors lerp(_AppColors a, _AppColors b, double t) => a;
}

class _AppSpacing {
  const _AppSpacing();

  static const xs = AppSpacing.xs;
  static const sm = AppSpacing.sm;
  static const md = AppSpacing.md;
  static const lg = AppSpacing.lg;
  static const xl = AppSpacing.xl;
  static const xxl = AppSpacing.xxl;

  static const insetXs = AppSpacing.insetXs;
  static const insetSm = AppSpacing.insetSm;
  static const insetMd = AppSpacing.insetMd;
  static const insetLg = AppSpacing.insetLg;
  static const insetXl = AppSpacing.insetXl;

  static double desktopScale(double base) => AppSpacing.desktopScale(base);

  static _AppSpacing lerp(_AppSpacing a, _AppSpacing b, double t) => a;
}

class _AppBorderRadius {
  const _AppBorderRadius();

  static const xs = AppBorderRadius.xs;
  static const sm = AppBorderRadius.sm;
  static const md = AppBorderRadius.md;
  static const lg = AppBorderRadius.lg;
  static const xl = AppBorderRadius.xl;
  static const xxl = AppBorderRadius.xxl;
  static const pill = AppBorderRadius.pill;
  static const circle = AppBorderRadius.circle;

  static _AppBorderRadius lerp(_AppBorderRadius a, _AppBorderRadius b, double t) => a;
}

class _AppShadows {
  const _AppShadows();

  static const card = AppShadows.card;
  static const elevated = AppShadows.elevated;
  static const modal = AppShadows.modal;

  static _AppShadows lerp(_AppShadows a, _AppShadows b, double t) => a;
}

class _AppTypography {
  const _AppTypography();

  static const displayLarge = AppTypography.displayLarge;
  static const displayMedium = AppTypography.displayMedium;
  static const displaySmall = AppTypography.displaySmall;
  static const headlineLarge = AppTypography.headlineLarge;
  static const headlineMedium = AppTypography.headlineMedium;
  static const headlineSmall = AppTypography.headlineSmall;
  static const titleLarge = AppTypography.titleLarge;
  static const titleMedium = AppTypography.titleMedium;
  static const titleSmall = AppTypography.titleSmall;
  static const bodyLarge = AppTypography.bodyLarge;
  static const bodyMedium = AppTypography.bodyMedium;
  static const bodySmall = AppTypography.bodySmall;
  static const labelLarge = AppTypography.labelLarge;
  static const labelMedium = AppTypography.labelMedium;
  static const labelSmall = AppTypography.labelSmall;

  static _AppTypography lerp(_AppTypography a, _AppTypography b, double t) => a;
}

class _AppElevation {
  const _AppElevation();

  static const level0 = AppElevation.level0;
  static const level1 = AppElevation.level1;
  static const level2 = AppElevation.level2;
  static const level3 = AppElevation.level3;
  static const level4 = AppElevation.level4;
  static const level5 = AppElevation.level5;

  static _AppElevation lerp(_AppElevation a, _AppElevation b, double t) => a;
}

class _AppAnimation {
  const _AppAnimation();

  static const fast = AppAnimation.fast;
  static const medium = AppAnimation.medium;
  static const slow = AppAnimation.slow;

  static const standard = AppAnimation.standard;
  static const emphasized = AppAnimation.emphasized;
  static const decelerated = AppAnimation.decelerated;

  static _AppAnimation lerp(_AppAnimation a, _AppAnimation b, double t) => a;
}

class _AppBreakpoints {
  const _AppBreakpoints();

  static const mobile = AppBreakpoints.mobile;
  static const tablet = AppBreakpoints.tablet;
  static const desktop = AppBreakpoints.desktop;
  static const wideDesktop = AppBreakpoints.wideDesktop;
  static const ultraWide = AppBreakpoints.ultraWide;

  static _AppBreakpoints lerp(_AppBreakpoints a, _AppBreakpoints b, double t) => a;
}

extension AppThemeContext on BuildContext {
  AppThemeExtension get appTheme => AppThemeExtension.of(this);
}