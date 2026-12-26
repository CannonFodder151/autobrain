import 'package:flutter/material.dart';
import '../tokens.dart';

enum AppButtonVariant {
  filled,
  tonal,
  outlined,
  text,
  elevated,
}

enum AppButtonSize {
  small,
  medium,
  large,
}

class AppButton extends StatelessWidget {
  const AppButton({
    super.key,
    required this.onPressed,
    required this.child,
    this.variant = AppButtonVariant.filled,
    this.size = AppButtonSize.medium,
    this.isLoading = false,
    this.isDisabled = false,
    this.icon,
    this.iconAlignment = IconAlignment.start,
    this.expanded = false,
    this.semanticLabel,
    this.tooltip,
  });

  final VoidCallback? onPressed;
  final Widget child;
  final AppButtonVariant variant;
  final AppButtonSize size;
  final bool isLoading;
  final bool isDisabled;
  final Widget? icon;
  final IconAlignment iconAlignment;
  final bool expanded;
  final String? semanticLabel;
  final String? tooltip;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final isDark = theme.brightness == Brightness.dark;
    final disabled = isDisabled || isLoading || onPressed == null;

    final Color backgroundColor;
    final Color foregroundColor;
    final Color? overlayColor;
    final BorderSide? borderSide;
    final List<BoxShadow>? shadows;

    switch (variant) {
      case AppButtonVariant.filled:
        backgroundColor = isDark ? AppColors.primary : AppColors.primaryDark;
        foregroundColor = Colors.white;
        overlayColor = Colors.white.withOpacity(0.12);
        borderSide = null;
        shadows = null;
        break;
      case AppButtonVariant.tonal:
        backgroundColor = isDark
            ? AppColors.primary.withOpacity(0.16)
            : AppColors.primaryDark.withOpacity(0.12);
        foregroundColor = isDark ? AppColors.primary : AppColors.primaryDark;
        overlayColor = foregroundColor.withOpacity(0.12);
        borderSide = null;
        shadows = null;
        break;
      case AppButtonVariant.outlined:
        backgroundColor = Colors.transparent;
        foregroundColor = isDark ? AppColors.primary : AppColors.primaryDark;
        overlayColor = foregroundColor.withOpacity(0.12);
        borderSide = BorderSide(
          color: isDark
              ? AppColors.primary.withOpacity(0.4)
              : AppColors.primaryDark.withOpacity(0.4),
          width: 1.5,
        );
        shadows = null;
        break;
      case AppButtonVariant.text:
        backgroundColor = Colors.transparent;
        foregroundColor = isDark ? AppColors.primary : AppColors.primaryDark;
        overlayColor = foregroundColor.withOpacity(0.12);
        borderSide = null;
        shadows = null;
        break;
      case AppButtonVariant.elevated:
        backgroundColor = isDark ? AppColors.cardDark : AppColors.cardLight;
        foregroundColor = isDark ? AppColors.textPrimaryDark : AppColors.textPrimaryLight;
        overlayColor = foregroundColor.withOpacity(0.12);
        borderSide = BorderSide(
          color: isDark
              ? AppColors.borderDark.withOpacity(0.12)
              : AppColors.borderLight.withOpacity(0.4),
          width: 1,
        );
        shadows = AppShadows.card;
        break;
    }

    final double height;
    final EdgeInsetsGeometry padding;
    final TextStyle textStyle;
    final double iconSize;

    switch (size) {
      case AppButtonSize.small:
        height = 32;
        padding = const EdgeInsets.symmetric(horizontal: 12);
        textStyle = AppTypography.labelSmall.copyWith(fontSize: 12);
        iconSize = 16;
        break;
      case AppButtonSize.medium:
        height = 40;
        padding = const EdgeInsets.symmetric(horizontal: 16);
        textStyle = AppTypography.labelLarge;
        iconSize = 18;
        break;
      case AppButtonSize.large:
        height = 48;
        padding = const EdgeInsets.symmetric(horizontal: 24);
        textStyle = AppTypography.titleMedium;
        iconSize = 20;
        break;
    }

    final buttonChild = isLoading
        ? SizedBox(
            width: iconSize,
            height: iconSize,
            child: CircularProgressIndicator(
              strokeWidth: 2,
              valueColor: AlwaysStoppedAnimation<Color>(foregroundColor),
            ),
          )
        : Row(
            mainAxisSize: expanded ? MainAxisSize.max : MainAxisSize.min,
            mainAxisAlignment: MainAxisAlignment.center,
            children: [
              if (icon != null && iconAlignment == IconAlignment.start) ...[
                IconTheme(
                  data: IconThemeData(size: iconSize, color: foregroundColor),
                  child: icon!,
                ),
                const SizedBox(width: 8),
              ],
              DefaultTextStyle(
                style: textStyle.copyWith(color: foregroundColor),
                child: child,
              ),
              if (icon != null && iconAlignment == IconAlignment.end) ...[
                const SizedBox(width: 8),
                IconTheme(
                  data: IconThemeData(size: iconSize, color: foregroundColor),
                  child: icon!,
                ),
              ],
            ],
          );

    final button = FilledButton(
      onPressed: disabled ? null : onPressed,
      style: FilledButton.styleFrom(
        backgroundColor: backgroundColor,
        foregroundColor: foregroundColor,
        disabledBackgroundColor: isDark
            ? AppColors.primary.withOpacity(0.3)
            : AppColors.primaryDark.withOpacity(0.3),
        disabledForegroundColor: isDark
            ? Colors.white.withOpacity(0.3)
            : Colors.white.withOpacity(0.3),
        padding: padding,
        minimumSize: Size(expanded ? double.infinity : 0, height),
        maximumSize: Size(expanded ? double.infinity : double.infinity, height),
        shape: RoundedRectangleBorder(
          borderRadius: BorderRadius.circular(AppBorderRadius.md),
          side: borderSide ?? BorderSide.none,
        ),
        elevation: shadows != null ? AppElevation.level1 : 0,
        shadowColor: shadows != null ? Colors.black : Colors.transparent,
        surfaceTintColor: Colors.transparent,
        overlayColor: overlayColor,
        tapTargetSize: MaterialTapTargetSize.shrinkWrap,
      ).copyWith(
        side: WidgetStateProperty.resolveWith<BorderSide?>((states) {
          if (states.contains(WidgetState.pressed) || states.contains(WidgetState.hovered)) {
            return borderSide?.copyWith(width: (borderSide?.width ?? 1) * 1.5);
          }
          return borderSide;
        }),
      ),
      child: Semantics(
        label: semanticLabel,
        button: true,
        enabled: !disabled,
        child: buttonChild,
      ),
    );

    if (tooltip != null) {
      return Tooltip(
        message: tooltip!,
        child: button,
      );
    }

    return button;
  }
}

class AppIconButton extends StatelessWidget {
  const AppIconButton({
    super.key,
    required this.onPressed,
    required this.icon,
    this.size = AppButtonSize.medium,
    this.variant = AppButtonVariant.tonal,
    this.isDisabled = false,
    this.semanticLabel,
    this.tooltip,
  });

  final VoidCallback? onPressed;
  final Widget icon;
  final AppButtonSize size;
  final AppButtonVariant variant;
  final bool isDisabled;
  final String? semanticLabel;
  final String? tooltip;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final isDark = theme.brightness == Brightness.dark;
    final disabled = isDisabled || onPressed == null;

    double dimension;
    double iconSize;

    switch (size) {
      case AppButtonSize.small:
        dimension = 32;
        iconSize = 16;
        break;
      case AppButtonSize.medium:
        dimension = 40;
        iconSize = 20;
        break;
      case AppButtonSize.large:
        dimension = 48;
        iconSize = 24;
        break;
    }

    Color backgroundColor;
    Color foregroundColor;
    Color? overlayColor;
    BorderSide? borderSide;

    switch (variant) {
      case AppButtonVariant.filled:
        backgroundColor = isDark ? AppColors.primary : AppColors.primaryDark;
        foregroundColor = Colors.white;
        overlayColor = Colors.white.withOpacity(0.12);
        borderSide = null;
        break;
      case AppButtonVariant.tonal:
        backgroundColor = isDark
            ? AppColors.primary.withOpacity(0.16)
            : AppColors.primaryDark.withOpacity(0.12);
        foregroundColor = isDark ? AppColors.primary : AppColors.primaryDark;
        overlayColor = foregroundColor.withOpacity(0.12);
        borderSide = null;
        break;
      case AppButtonVariant.outlined:
        backgroundColor = Colors.transparent;
        foregroundColor = isDark ? AppColors.primary : AppColors.primaryDark;
        overlayColor = foregroundColor.withOpacity(0.12);
        borderSide = BorderSide(
          color: isDark
              ? AppColors.primary.withOpacity(0.4)
              : AppColors.primaryDark.withOpacity(0.4),
          width: 1.5,
        );
        break;
      case AppButtonVariant.text:
        backgroundColor = Colors.transparent;
        foregroundColor = isDark ? AppColors.primary : AppColors.primaryDark;
        overlayColor = foregroundColor.withOpacity(0.12);
        borderSide = null;
        break;
      case AppButtonVariant.elevated:
        backgroundColor = isDark ? AppColors.cardDark : AppColors.cardLight;
        foregroundColor = isDark ? AppColors.textPrimaryDark : AppColors.textPrimaryLight;
        overlayColor = foregroundColor.withOpacity(0.12);
        borderSide = BorderSide(
          color: isDark
              ? AppColors.borderDark.withOpacity(0.12)
              : AppColors.borderLight.withOpacity(0.4),
          width: 1,
        );
        break;
    }

    final button = IconButton(
      onPressed: disabled ? null : onPressed,
      icon: IconTheme(
        data: IconThemeData(size: iconSize, color: foregroundColor),
        child: icon,
      ),
      style: IconButton.styleFrom(
        backgroundColor: backgroundColor,
        foregroundColor: foregroundColor,
        disabledBackgroundColor: isDark
            ? AppColors.primary.withOpacity(0.1)
            : AppColors.primaryDark.withOpacity(0.1),
        disabledForegroundColor: isDark
            ? AppColors.primary.withOpacity(0.4)
            : AppColors.primaryDark.withOpacity(0.4),
        padding: EdgeInsets.zero,
        minimumSize: Size(dimension, dimension),
        maximumSize: Size(dimension, dimension),
        shape: RoundedRectangleBorder(
          borderRadius: BorderRadius.circular(AppBorderRadius.md),
          side: borderSide ?? BorderSide.none,
        ),
        elevation: 0,
        surfaceTintColor: Colors.transparent,
        overlayColor: overlayColor,
        tapTargetSize: MaterialTapTargetSize.shrinkWrap,
      ),
    );

    return Semantics(
      label: semanticLabel,
      button: true,
      enabled: !disabled,
      child: tooltip != null
          ? Tooltip(message: tooltip!, child: button)
          : button,
    );
  }
}

class AppButtonSegmented extends StatelessWidget {
  const AppButtonSegmented({
    super.key,
    required this.segments,
    required this.selectedIndex,
    required this.onSegmentSelected,
    this.variant = AppButtonVariant.tonal,
    this.size = AppButtonSize.medium,
    this.enabled = true,
  });

  final List<Widget> segments;
  final int selectedIndex;
  final ValueChanged<int> onSegmentSelected;
  final AppButtonVariant variant;
  final AppButtonSize size;
  final bool enabled;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final isDark = theme.brightness == Brightness.dark;

    return LayoutBuilder(
      builder: (context, constraints) {
        final segmentWidth = constraints.maxWidth / segments.length;
        return Row(
          children: List.generate(segments.length, (index) {
            final isSelected = index == selectedIndex;
            return Expanded(
              child: AppButton(
                onPressed: enabled ? () => onSegmentSelected(index) : null,
                variant: isSelected ? AppButtonVariant.filled : variant,
                size: size,
                isDisabled: !enabled,
                child: DefaultTextStyle(
                  style: TextStyle(
                    color: isSelected
                        ? Colors.white
                        : (isDark
                            ? AppColors.textPrimaryDark
                            : AppColors.textPrimaryLight),
                  ),
                  child: Center(child: segments[index]),
                ),
              ),
            );
          }),
        );
      },
    );
  }
}