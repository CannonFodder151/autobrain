import 'package:flutter/material.dart';
import '../tokens.dart';

enum AppChipVariant {
  filter,
  input,
  choice,
  action,
  suggestion,
}

class AppChip extends StatelessWidget {
  const AppChip({
    super.key,
    required this.label,
    this.variant = AppChipVariant.filter,
    this.avatar,
    this.icon,
    this.onDeleted,
    this.deleteIcon,
    this.onPressed,
    this.isSelected = false,
    this.isDisabled = false,
    this.backgroundColor,
    this.labelStyle,
    this.padding,
    this.shape,
    this.semanticLabel,
    this.tooltip,
    this.visualDensity,
    this.materialTapTargetSize,
    this.elevation,
    this.pressElevation,
    this.side,
    this.shadowColor,
    this.surfaceTintColor,
  });

  final Widget label;
  final AppChipVariant variant;
  final Widget? avatar;
  final Widget? icon;
  final VoidCallback? onDeleted;
  final Widget? deleteIcon;
  final VoidCallback? onPressed;
  final bool isSelected;
  final bool isDisabled;
  final Color? backgroundColor;
  final TextStyle? labelStyle;
  final EdgeInsetsGeometry? padding;
  final ShapeBorder? shape;
  final String? semanticLabel;
  final String? tooltip;
  final VisualDensity? visualDensity;
  final MaterialTapTargetSize? materialTapTargetSize;
  final double? elevation;
  final double? pressElevation;
  final BorderSide? side;
  final Color? shadowColor;
  final Color? surfaceTintColor;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final isDark = theme.brightness == Brightness.dark;
    final disabled = isDisabled || (onPressed == null && onDeleted == null);

    Color defaultBackgroundColor;
    Color defaultLabelColor;
    Color defaultDeleteIconColor;
    Color defaultAvatarBackgroundColor;
    BorderSide defaultSide;
    double defaultElevation;
    double defaultPressElevation;

    switch (variant) {
      case AppChipVariant.filter:
        defaultBackgroundColor = isDark
            ? AppColors.primary.withOpacity(0.16)
            : AppColors.primaryDark.withOpacity(0.12);
        defaultLabelColor = isDark ? AppColors.primary : AppColors.primaryDark;
        defaultDeleteIconColor = isDark ? AppColors.textSecondaryDark : AppColors.textSecondaryLight;
        defaultAvatarBackgroundColor = isDark
            ? AppColors.primary.withOpacity(0.24)
            : AppColors.primaryDark.withOpacity(0.16);
        defaultSide = BorderSide.none;
        defaultElevation = 0;
        defaultPressElevation = 0;
        break;
      case AppChipVariant.input:
        defaultBackgroundColor = isDark ? AppColors.cardDark : AppColors.cardLight;
        defaultLabelColor = isDark ? AppColors.textPrimaryDark : AppColors.textPrimaryLight;
        defaultDeleteIconColor = isDark ? AppColors.textSecondaryDark : AppColors.textSecondaryLight;
        defaultAvatarBackgroundColor = isDark
            ? AppColors.borderDark.withOpacity(0.2)
            : AppColors.borderLight;
        defaultSide = BorderSide(
          color: isDark
              ? AppColors.borderDark.withOpacity(0.12)
              : AppColors.borderLight,
          width: 1,
        );
        defaultElevation = 0;
        defaultPressElevation = 0;
        break;
      case AppChipVariant.choice:
        defaultBackgroundColor = isSelected
            ? (isDark ? AppColors.primary : AppColors.primaryDark)
            : (isDark ? AppColors.surfaceDark : AppColors.surfaceLight);
        defaultLabelColor = isSelected
            ? Colors.white
            : (isDark ? AppColors.textPrimaryDark : AppColors.textPrimaryLight);
        defaultDeleteIconColor = isSelected
            ? Colors.white70
            : (isDark ? AppColors.textSecondaryDark : AppColors.textSecondaryLight);
        defaultAvatarBackgroundColor = isSelected
            ? Colors.white.withOpacity(0.2)
            : (isDark ? AppColors.borderDark.withOpacity(0.2) : AppColors.borderLight);
        defaultSide = BorderSide.none;
        defaultElevation = 0;
        defaultPressElevation = 0;
        break;
      case AppChipVariant.action:
        defaultBackgroundColor = isDark
            ? AppColors.primary.withOpacity(0.16)
            : AppColors.primaryDark.withOpacity(0.12);
        defaultLabelColor = isDark ? AppColors.primary : AppColors.primaryDark;
        defaultDeleteIconColor = isDark ? AppColors.textSecondaryDark : AppColors.textSecondaryLight;
        defaultAvatarBackgroundColor = isDark
            ? AppColors.primary.withOpacity(0.24)
            : AppColors.primaryDark.withOpacity(0.16);
        defaultSide = BorderSide.none;
        defaultElevation = 0;
        defaultPressElevation = 0;
        break;
      case AppChipVariant.suggestion:
        defaultBackgroundColor = isDark ? AppColors.surfaceDark : AppColors.surfaceLight;
        defaultLabelColor = isDark ? AppColors.textPrimaryDark : AppColors.textPrimaryLight;
        defaultDeleteIconColor = isDark ? AppColors.textSecondaryDark : AppColors.textSecondaryLight;
        defaultAvatarBackgroundColor = isDark
            ? AppColors.borderDark.withOpacity(0.2)
            : AppColors.borderLight;
        defaultSide = BorderSide(
          color: isDark
              ? AppColors.borderDark.withOpacity(0.12)
              : AppColors.borderLight,
          width: 1,
        );
        defaultElevation = 0;
        defaultPressElevation = 0;
        break;
    }

    final effectiveBackgroundColor = backgroundColor ??
        (disabled
            ? (isDark
                ? AppColors.surfaceDark.withOpacity(0.5)
                : AppColors.surfaceLight.withOpacity(0.5))
            : defaultBackgroundColor);

    final effectiveLabelColor = disabled
        ? (isDark ? AppColors.textSecondaryDark : AppColors.textSecondaryLight).withOpacity(0.6)
        : defaultLabelColor;

    final effectiveSide = side ?? defaultSide;

    Widget chip;
    if (onPressed != null) {
      chip = ActionChip(
        avatar: avatar,
        label: DefaultTextStyle(
          style: (labelStyle ?? AppTypography.labelMedium).copyWith(
            color: effectiveLabelColor,
          ),
          child: label,
        ),
        onPressed: disabled ? null : onPressed,
        padding: padding ?? const EdgeInsets.symmetric(horizontal: 12, vertical: 8),
        backgroundColor: effectiveBackgroundColor,
        shape: shape ??
            RoundedRectangleBorder(
              borderRadius: BorderRadius.circular(AppBorderRadius.pill),
              side: effectiveSide,
            ),
        elevation: elevation ?? defaultElevation,
        pressElevation: pressElevation ?? defaultPressElevation,
        shadowColor: shadowColor,
        surfaceTintColor: surfaceTintColor,
        visualDensity: visualDensity,
        materialTapTargetSize: materialTapTargetSize,
        side: WidgetStateProperty.resolveWith<BorderSide?>((states) {
          if (states.contains(WidgetState.hovered) || states.contains(WidgetState.pressed)) {
            return effectiveSide.copyWith(width: (effectiveSide.width) * 1.5);
          }
          return effectiveSide;
        }),
      );
    } else if (onDeleted != null) {
      chip = InputChip(
        avatar: avatar,
        label: DefaultTextStyle(
          style: (labelStyle ?? AppTypography.labelMedium).copyWith(
            color: effectiveLabelColor,
          ),
          child: label,
        ),
        onDeleted: disabled ? null : onDeleted,
        deleteIcon: deleteIcon ??
            Icon(
              Icons.close,
              size: 18,
              color: disabled
                  ? (isDark ? AppColors.textSecondaryDark : AppColors.textSecondaryLight).withOpacity(0.6)
                  : defaultDeleteIconColor,
            ),
        onPressed: onPressed,
        padding: padding ?? const EdgeInsets.symmetric(horizontal: 12, vertical: 8),
        backgroundColor: effectiveBackgroundColor,
        shape: shape ??
            RoundedRectangleBorder(
              borderRadius: BorderRadius.circular(AppBorderRadius.pill),
              side: effectiveSide,
            ),
        elevation: elevation ?? defaultElevation,
        pressElevation: pressElevation ?? defaultPressElevation,
        shadowColor: shadowColor,
        surfaceTintColor: surfaceTintColor,
        visualDensity: visualDensity,
        materialTapTargetSize: materialTapTargetSize,
        selected: isSelected,
        selectedColor: isSelected
            ? (isDark ? AppColors.primary : AppColors.primaryDark)
            : null,
        checkmarkColor: Colors.white,
      );
    } else if (isSelected || variant == AppChipVariant.choice) {
      chip = ChoiceChip(
        avatar: avatar,
        label: DefaultTextStyle(
          style: (labelStyle ?? AppTypography.labelMedium).copyWith(
            color: effectiveLabelColor,
          ),
          child: label,
        ),
        selected: isSelected,
        onSelected: onPressed != null
            ? (selected) => onPressed!()
            : null,
        padding: padding ?? const EdgeInsets.symmetric(horizontal: 12, vertical: 8),
        backgroundColor: effectiveBackgroundColor,
        selectedColor: isDark ? AppColors.primary : AppColors.primaryDark,
        shape: shape ??
            RoundedRectangleBorder(
              borderRadius: BorderRadius.circular(AppBorderRadius.pill),
              side: effectiveSide,
            ),
        elevation: elevation ?? defaultElevation,
        pressElevation: pressElevation ?? defaultPressElevation,
        shadowColor: shadowColor,
        surfaceTintColor: surfaceTintColor,
        visualDensity: visualDensity,
        materialTapTargetSize: materialTapTargetSize,
        labelStyle: WidgetStateProperty.resolveWith<TextStyle>((states) {
          if (states.contains(WidgetState.selected)) {
            return (labelStyle ?? AppTypography.labelMedium).copyWith(color: Colors.white);
          }
          return (labelStyle ?? AppTypography.labelMedium).copyWith(color: effectiveLabelColor);
        }),
        side: WidgetStateProperty.resolveWith<BorderSide?>((states) {
          if (states.contains(WidgetState.hovered) || states.contains(WidgetState.pressed)) {
            return effectiveSide.copyWith(width: (effectiveSide.width) * 1.5);
          }
          return effectiveSide;
        }),
      );
    } else {
      chip = FilterChip(
        avatar: avatar,
        label: DefaultTextStyle(
          style: (labelStyle ?? AppTypography.labelMedium).copyWith(
            color: effectiveLabelColor,
          ),
          child: label,
        ),
        onSelected: onPressed != null
            ? (selected) => onPressed!()
            : null,
        selected: isSelected,
        padding: padding ?? const EdgeInsets.symmetric(horizontal: 12, vertical: 8),
        backgroundColor: effectiveBackgroundColor,
        selectedColor: isDark ? AppColors.primary.withOpacity(0.24) : AppColors.primaryDark.withOpacity(0.16),
        checkmarkColor: isDark ? AppColors.primary : AppColors.primaryDark,
        shape: shape ??
            RoundedRectangleBorder(
              borderRadius: BorderRadius.circular(AppBorderRadius.pill),
              side: effectiveSide,
            ),
        elevation: elevation ?? defaultElevation,
        pressElevation: pressElevation ?? defaultPressElevation,
        shadowColor: shadowColor,
        surfaceTintColor: surfaceTintColor,
        visualDensity: visualDensity,
        materialTapTargetSize: materialTapTargetSize,
        labelStyle: WidgetStateProperty.resolveWith<TextStyle>((states) {
          if (states.contains(WidgetState.selected)) {
            return (labelStyle ?? AppTypography.labelMedium).copyWith(
              color: isDark ? AppColors.primary : AppColors.primaryDark,
            );
          }
          return (labelStyle ?? AppTypography.labelMedium).copyWith(color: effectiveLabelColor);
        }),
        side: WidgetStateProperty.resolveWith<BorderSide?>((states) {
          if (states.contains(WidgetState.hovered) || states.contains(WidgetState.pressed)) {
            return effectiveSide.copyWith(width: (effectiveSide.width) * 1.5);
          }
          return effectiveSide;
        }),
      );
    }

    if (semanticLabel != null) {
      chip = Semantics(
        label: semanticLabel,
        button: onPressed != null,
        enabled: !disabled,
        selected: isSelected,
        child: chip,
      );
    }

    if (tooltip != null) {
      chip = Tooltip(message: tooltip!, child: chip);
    }

    return chip;
  }
}

class AppChipGroup extends StatelessWidget {
  const AppChipGroup({
    super.key,
    required this.chips,
    this.selectionMode = ChipSelectionMode.multiple,
    this.onSelectionChanged,
    this.selectedIndices = const [],
    this.spacing = AppSpacing.sm,
    this.runSpacing = AppSpacing.sm,
    this.alignment = WrapAlignment.start,
    this.runAlignment = WrapAlignment.start,
    this.crossAxisAlignment = WrapCrossAlignment.start,
  });

  final List<Widget> chips;
  final ChipSelectionMode selectionMode;
  final ValueChanged<List<int>>? onSelectionChanged;
  final List<int> selectedIndices;
  final double spacing;
  final double runSpacing;
  final WrapAlignment alignment;
  final WrapAlignment runAlignment;
  final WrapCrossAlignment crossAxisAlignment;

  @override
  Widget build(BuildContext context) {
    return Wrap(
      spacing: spacing,
      runSpacing: runSpacing,
      alignment: alignment,
      runAlignment: runAlignment,
      crossAxisAlignment: crossAxisAlignment,
      children: List.generate(chips.length, (index) {
        final chip = chips[index];
        if (chip is AppChip) {
          return AppChip(
            key: chip.key,
            label: chip.label,
            variant: chip.variant,
            avatar: chip.avatar,
            icon: chip.icon,
            onDeleted: chip.onDeleted,
            deleteIcon: chip.deleteIcon,
            onPressed: chip.onPressed,
            isSelected: selectedIndices.contains(index),
            isDisabled: chip.isDisabled,
            backgroundColor: chip.backgroundColor,
            labelStyle: chip.labelStyle,
            padding: chip.padding,
            shape: chip.shape,
            semanticLabel: chip.semanticLabel,
            tooltip: chip.tooltip,
            visualDensity: chip.visualDensity,
            materialTapTargetSize: chip.materialTapTargetSize,
            elevation: chip.elevation,
            pressElevation: chip.pressElevation,
            side: chip.side,
            shadowColor: chip.shadowColor,
            surfaceTintColor: chip.surfaceTintColor,
          );
        }
        return chip;
      }),
    );
  }
}

enum ChipSelectionMode {
  single,
  multiple,
}