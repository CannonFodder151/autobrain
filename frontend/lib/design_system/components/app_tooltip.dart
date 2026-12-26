import 'package:flutter/material.dart';
import '../tokens.dart';

class AppTooltip extends StatelessWidget {
  const AppTooltip({
    super.key,
    required this.message,
    required this.child,
    this.preferBelow = true,
    this.verticalOffset = 8,
    this.horizontalOffset = 0,
    this.waitDuration = const Duration(milliseconds: 500),
    this.showDuration,
    this.decoration,
    this.textStyle,
    this.richMessage,
    this.excludeFromSemantics = false,
    this.triggerMode = TooltipTriggerMode.tap,
    this.enableFeedback = true,
  });

  final String message;
  final Widget child;
  final bool preferBelow;
  final double verticalOffset;
  final double horizontalOffset;
  final Duration waitDuration;
  final Duration? showDuration;
  final Decoration? decoration;
  final TextStyle? textStyle;
  final Widget? richMessage;
  final bool excludeFromSemantics;
  final TooltipTriggerMode triggerMode;
  final bool enableFeedback;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final isDark = theme.brightness == Brightness.dark;

    return Tooltip(
      message: message,
      richMessage: richMessage,
      preferBelow: preferBelow,
      verticalOffset: verticalOffset,
      horizontalOffset: horizontalOffset,
      waitDuration: waitDuration,
      showDuration: showDuration,
      decoration: decoration ??
          BoxDecoration(
            color: isDark ? AppColors.surfaceDark : AppColors.surfaceLight,
            borderRadius: BorderRadius.circular(AppBorderRadius.sm),
            border: Border.all(
              color: isDark
                  ? AppColors.borderDark.withOpacity(0.2)
                  : AppColors.borderLight,
              width: 1,
            ),
            boxShadow: AppShadows.card,
          ),
      textStyle: textStyle ??
          AppTypography.bodySmall.copyWith(
            color: isDark ? AppColors.textPrimaryDark : AppColors.textPrimaryLight,
          ),
      padding: const EdgeInsets.symmetric(
        horizontal: AppSpacing.md,
        vertical: AppSpacing.sm,
      ),
      margin: const EdgeInsets.all(AppSpacing.xs),
      excludeFromSemantics: excludeFromSemantics,
      triggerMode: triggerMode,
      enableFeedback: enableFeedback,
      child: child,
    );
  }
}

class AppTooltipTrigger extends StatelessWidget {
  const AppTooltipTrigger({
    super.key,
    required this.message,
    required this.child,
    this.icon = Icons.info_outline,
    this.iconSize = 16,
    this.iconColor,
    this.preferBelow = true,
    this.verticalOffset = 8,
    this.horizontalOffset = 0,
    this.waitDuration = const Duration(milliseconds: 500),
    this.showDuration,
    this.decoration,
    this.textStyle,
    this.richMessage,
    this.excludeFromSemantics = false,
    this.triggerMode = TooltipTriggerMode.tap,
    this.enableFeedback = true,
  });

  final String message;
  final Widget child;
  final IconData icon;
  final double iconSize;
  final Color? iconColor;
  final bool preferBelow;
  final double verticalOffset;
  final double horizontalOffset;
  final Duration waitDuration;
  final Duration? showDuration;
  final Decoration? decoration;
  final TextStyle? textStyle;
  final Widget? richMessage;
  final bool excludeFromSemantics;
  final TooltipTriggerMode triggerMode;
  final bool enableFeedback;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final isDark = theme.brightness == Brightness.dark;

    return Row(
      mainAxisSize: MainAxisSize.min,
      children: [
        child,
        const SizedBox(width: AppSpacing.xs),
        AppTooltip(
          message: message,
          preferBelow: preferBelow,
          verticalOffset: verticalOffset,
          horizontalOffset: horizontalOffset,
          waitDuration: waitDuration,
          showDuration: showDuration,
          decoration: decoration,
          textStyle: textStyle,
          richMessage: richMessage,
          excludeFromSemantics: excludeFromSemantics,
          triggerMode: triggerMode,
          enableFeedback: enableFeedback,
          child: Icon(
            icon,
            size: iconSize,
            color: iconColor ??
                (isDark ? AppColors.textSecondaryDark : AppColors.textSecondaryLight),
          ),
        ),
      ],
    );
  }
}

class AppTooltipWrapper extends StatelessWidget {
  const AppTooltipWrapper({
    super.key,
    required this.message,
    required this.child,
    this.preferBelow = true,
    this.verticalOffset = 8,
    this.horizontalOffset = 0,
    this.waitDuration = const Duration(milliseconds: 500),
    this.showDuration,
    this.decoration,
    this.textStyle,
    this.richMessage,
    this.excludeFromSemantics = false,
    this.triggerMode = TooltipTriggerMode.tap,
    this.enableFeedback = true,
  });

  final String message;
  final Widget child;
  final bool preferBelow;
  final double verticalOffset;
  final double horizontalOffset;
  final Duration waitDuration;
  final Duration? showDuration;
  final Decoration? decoration;
  final TextStyle? textStyle;
  final Widget? richMessage;
  final bool excludeFromSemantics;
  final TooltipTriggerMode triggerMode;
  final bool enableFeedback;

  @override
  Widget build(BuildContext context) {
    return AppTooltip(
      message: message,
      preferBelow: preferBelow,
      verticalOffset: verticalOffset,
      horizontalOffset: horizontalOffset,
      waitDuration: waitDuration,
      showDuration: showDuration,
      decoration: decoration,
      textStyle: textStyle,
      richMessage: richMessage,
      excludeFromSemantics: excludeFromSemantics,
      triggerMode: triggerMode,
      enableFeedback: enableFeedback,
      child: child,
    );
  }
}