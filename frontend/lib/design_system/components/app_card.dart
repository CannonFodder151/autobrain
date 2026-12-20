import 'package:flutter/material.dart';
import '../tokens.dart';

enum AppCardVariant {
  elevated,
  outlined,
  filled,
  tonal,
}

class AppCard extends StatelessWidget {
  const AppCard({
    super.key,
    required this.child,
    this.variant = AppCardVariant.elevated,
    this.padding = const EdgeInsets.all(AppSpacing.md),
    this.margin = EdgeInsets.zero,
    this.onTap,
    this.borderRadius = AppBorderRadius.lg,
    this.semanticLabel,
    this.constraints,
    this.clipBehavior = Clip.none,
  });

  final Widget child;
  final AppCardVariant variant;
  final EdgeInsetsGeometry padding;
  final EdgeInsetsGeometry margin;
  final VoidCallback? onTap;
  final double borderRadius;
  final String? semanticLabel;
  final BoxConstraints? constraints;
  final Clip clipBehavior;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final isDark = theme.brightness == Brightness.dark;

    Color backgroundColor;
    Color? borderColor;
    List<BoxShadow>? shadows;
    double elevation = 0;

    switch (variant) {
      case AppCardVariant.elevated:
        backgroundColor = isDark ? AppColors.cardDark : AppColors.cardLight;
        borderColor = isDark
            ? AppColors.primary.withOpacity(0.12)
            : AppColors.primaryDark.withOpacity(0.10);
        shadows = AppShadows.card;
        elevation = AppElevation.level2;
        break;
      case AppCardVariant.outlined:
        backgroundColor = isDark ? AppColors.surfaceDark : AppColors.surfaceLight;
        borderColor = isDark
            ? AppColors.borderDark.withOpacity(0.2)
            : AppColors.borderLight;
        shadows = null;
        elevation = 0;
        break;
      case AppCardVariant.filled:
        backgroundColor = isDark ? AppColors.surfaceDark : AppColors.surfaceLight;
        borderColor = Colors.transparent;
        shadows = null;
        elevation = 0;
        break;
      case AppCardVariant.tonal:
        backgroundColor = isDark
            ? AppColors.primary.withOpacity(0.08)
            : AppColors.primaryDark.withOpacity(0.06);
        borderColor = Colors.transparent;
        shadows = null;
        elevation = 0;
        break;
    }

    final card = Container(
      constraints: constraints,
      margin: margin,
      decoration: BoxDecoration(
        color: backgroundColor,
        borderRadius: BorderRadius.circular(borderRadius),
        border: borderColor != null
            ? Border.all(color: borderColor, width: 1)
            : null,
        boxShadow: shadows,
      ),
      clipBehavior: clipBehavior,
      child: Material(
        color: Colors.transparent,
        child: InkWell(
          onTap: onTap,
          borderRadius: BorderRadius.circular(borderRadius),
          child: Padding(padding: padding, child: child),
        ),
      ),
    );

    if (semanticLabel != null) {
      return Semantics(
        label: semanticLabel,
        button: onTap != null,
        child: card,
      );
    }

    return card;
  }
}

class AppCardHeader extends StatelessWidget {
  const AppCardHeader({
    super.key,
    this.title,
    this.subtitle,
    this.action,
    this.leading,
    this.titleStyle,
    this.subtitleStyle,
    this.spacing = AppSpacing.sm,
  });

  final Widget? title;
  final Widget? subtitle;
  final Widget? action;
  final Widget? leading;
  final TextStyle? titleStyle;
  final TextStyle? subtitleStyle;
  final double spacing;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final isDark = theme.brightness == Brightness.dark;

    return Row(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        if (leading != null) ...[
          leading!,
          const SizedBox(width: AppSpacing.md),
        ],
        Expanded(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            mainAxisSize: MainAxisSize.min,
            children: [
              if (title != null)
                DefaultTextStyle(
                  style: titleStyle ??
                      AppTypography.titleMedium.copyWith(
                        color: isDark
                            ? AppColors.textPrimaryDark
                            : AppColors.textPrimaryLight,
                      ),
                  child: title!,
                ),
              if (subtitle != null) ...[
                SizedBox(height: spacing),
                DefaultTextStyle(
                  style: subtitleStyle ??
                      AppTypography.bodySmall.copyWith(
                        color: isDark
                            ? AppColors.textSecondaryDark
                            : AppColors.textSecondaryLight,
                      ),
                  child: subtitle!,
                ),
              ],
            ],
          ),
        ),
        if (action != null) action!,
      ],
    );
  }
}

class AppCardDivider extends StatelessWidget {
  const AppCardDivider({
    super.key,
    this.indent = 0,
    this.endIndent = 0,
    this.color,
    this.height = 1,
  });

  final double indent;
  final double endIndent;
  final Color? color;
  final double height;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final isDark = theme.brightness == Brightness.dark;

    return Padding(
      padding: EdgeInsets.only(left: indent, right: endIndent),
      child: Divider(
        height: height,
        thickness: height,
        color: color ??
            (isDark
                ? AppColors.borderDark.withOpacity(0.12)
                : AppColors.borderLight),
      ),
    );
  }
}

class AppCardFooter extends StatelessWidget {
  const AppCardFooter({
    super.key,
    required this.actions,
    this.alignment = MainAxisAlignment.end,
    this.spacing = AppSpacing.sm,
    this.padding = const EdgeInsets.all(AppSpacing.md),
  });

  final List<Widget> actions;
  final MainAxisAlignment alignment;
  final double spacing;
  final EdgeInsetsGeometry padding;

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: padding,
      child: Wrap(
        alignment: alignment,
        spacing: spacing,
        runSpacing: spacing,
        children: actions,
      ),
    );
  }
}

class AppCardMedia extends StatelessWidget {
  const AppCardMedia({
    super.key,
    required this.child,
    this.aspectRatio = 16 / 9,
    this.borderRadius = AppBorderRadius.lg,
    this.fit = BoxFit.cover,
  });

  final Widget child;
  final double aspectRatio;
  final double borderRadius;
  final BoxFit fit;

  @override
  Widget build(BuildContext context) {
    return AspectRatio(
      aspectRatio: aspectRatio,
      child: ClipRRect(
        borderRadius: BorderRadius.vertical(top: Radius.circular(borderRadius)),
        child: FittedBox(fit: fit, child: child),
      ),
    );
  }
}