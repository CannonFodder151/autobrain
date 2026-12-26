import 'package:flutter/material.dart';
import '../tokens.dart';

class AppDialog extends StatelessWidget {
  const AppDialog({
    super.key,
    this.title,
    this.titlePadding,
    this.content,
    this.contentPadding,
    this.actions,
    this.actionsPadding,
    this.actionsAlignment = MainAxisAlignment.end,
    this.insetPadding,
    this.clipBehavior = Clip.none,
    this.shape,
    this.elevation = AppElevation.level5,
    this.backgroundColor,
    this.surfaceTintColor,
    this.shadowColor,
    this.alignment,
    this.scrollable = false,
    this.semanticLabel,
    this.barrierDismissible = true,
    this.barrierColor,
    this.barrierLabel,
    this.useRootNavigator = true,
    this.routeSettings,
  });

  final Widget? title;
  final EdgeInsetsGeometry? titlePadding;
  final Widget? content;
  final EdgeInsetsGeometry? contentPadding;
  final List<Widget>? actions;
  final EdgeInsetsGeometry? actionsPadding;
  final MainAxisAlignment actionsAlignment;
  final EdgeInsets? insetPadding;
  final Clip clipBehavior;
  final ShapeBorder? shape;
  final double elevation;
  final Color? backgroundColor;
  final Color? surfaceTintColor;
  final Color? shadowColor;
  final AlignmentGeometry? alignment;
  final bool scrollable;
  final String? semanticLabel;
  final bool barrierDismissible;
  final Color? barrierColor;
  final String? barrierLabel;
  final bool useRootNavigator;
  final RouteSettings? routeSettings;

  static Future<T?> show<T>({
    required BuildContext context,
    required Widget Function(BuildContext) builder,
    bool barrierDismissible = true,
    Color? barrierColor,
    String? barrierLabel,
    bool useRootNavigator = true,
    RouteSettings? routeSettings,
  }) {
    return showDialog<T>(
      context: context,
      barrierDismissible: barrierDismissible,
      barrierColor: barrierColor ?? AppColors.overlayDark,
      barrierLabel: barrierLabel,
      useRootNavigator: useRootNavigator,
      routeSettings: routeSettings,
      builder: builder,
    );
  }

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final isDark = theme.brightness == Brightness.dark;

    return Dialog(
      insetPadding: insetPadding ?? const EdgeInsets.symmetric(horizontal: 40, vertical: 24),
      clipBehavior: clipBehavior,
      shape: shape ??
          RoundedRectangleBorder(
            borderRadius: BorderRadius.circular(AppBorderRadius.xl),
          ),
      elevation: elevation,
      backgroundColor: backgroundColor ?? (isDark ? AppColors.cardDark : AppColors.cardLight),
      surfaceTintColor: surfaceTintColor,
      shadowColor: shadowColor,
      alignment: alignment,
      child: Semantics(
        label: semanticLabel,
        dialog: true,
        child: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            if (title != null)
              Padding(
                padding: titlePadding ??
                    const EdgeInsets.fromLTRB(
                      AppSpacing.lg,
                      AppSpacing.lg,
                      AppSpacing.lg,
                      AppSpacing.sm,
                    ),
                child: DefaultTextStyle(
                  style: AppTypography.headlineSmall.copyWith(
                    color: isDark ? AppColors.textPrimaryDark : AppColors.textPrimaryLight,
                  ),
                  child: title!,
                ),
              ),
            if (content != null)
              Flexible(
                child: SingleChildScrollView(
                  padding: contentPadding ??
                      const EdgeInsets.fromLTRB(
                        AppSpacing.lg,
                        AppSpacing.sm,
                        AppSpacing.lg,
                        AppSpacing.lg,
                      ),
                  child: content,
                ),
              ),
            if (actions != null && actions!.isNotEmpty)
              Padding(
                padding: actionsPadding ??
                    const EdgeInsets.fromLTRB(
                      AppSpacing.md,
                      AppSpacing.sm,
                      AppSpacing.md,
                      AppSpacing.md,
                    ),
                child: Wrap(
                  alignment: actionsAlignment,
                  spacing: AppSpacing.sm,
                  runSpacing: AppSpacing.sm,
                  children: actions!,
                ),
              ),
          ],
        ),
      ),
    );
  }
}

class AppAlertDialog extends StatelessWidget {
  const AppAlertDialog({
    super.key,
    this.title,
    this.content,
    this.actions,
    this.icon,
    this.iconColor,
    this.semanticLabel,
  });

  final Widget? title;
  final Widget? content;
  final List<Widget>? actions;
  final Widget? icon;
  final Color? iconColor;
  final String? semanticLabel;

  static Future<void> show({
    required BuildContext context,
    required Widget title,
    Widget? content,
    List<Widget>? actions,
    Widget? icon,
    Color? iconColor,
  }) {
    return AppDialog.show(
      context: context,
      builder: (context) => AppAlertDialog(
        title: title,
        content: content,
        actions: actions,
        icon: icon,
        iconColor: iconColor,
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final isDark = theme.brightness == Brightness.dark;

    return AppDialog(
      title: icon != null
          ? Row(
              children: [
                Container(
                  padding: const EdgeInsets.all(AppSpacing.sm),
                  decoration: BoxDecoration(
                    color: (iconColor ?? (isDark ? AppColors.primary : AppColors.primaryDark))
                        .withOpacity(0.16),
                    shape: BoxShape.circle,
                  ),
                  child: IconTheme(
                    data: IconThemeData(
                      color: iconColor ?? (isDark ? AppColors.primary : AppColors.primaryDark),
                      size: 24,
                    ),
                    child: icon!,
                  ),
                ),
                const SizedBox(width: AppSpacing.md),
                Expanded(child: title!),
              ],
            )
          : title,
      content: content,
      actions: actions,
      semanticLabel: semanticLabel,
    );
  }
}

class AppConfirmationDialog extends StatelessWidget {
  const AppConfirmationDialog({
    super.key,
    required this.title,
    required this.message,
    this.confirmText = 'Confirm',
    this.cancelText = 'Cancel',
    this.isDestructive = false,
    this.onConfirm,
    this.onCancel,
    this.icon,
    this.semanticLabel,
  });

  final Widget title;
  final Widget message;
  final String confirmText;
  final String cancelText;
  final bool isDestructive;
  final VoidCallback? onConfirm;
  final VoidCallback? onCancel;
  final Widget? icon;
  final String? semanticLabel;

  static Future<bool?> show({
    required BuildContext context,
    required Widget title,
    required Widget message,
    String confirmText = 'Confirm',
    String cancelText = 'Cancel',
    bool isDestructive = false,
    Widget? icon,
  }) {
    return AppDialog.show<bool>(
      context: context,
      builder: (context) => AppConfirmationDialog(
        title: title,
        message: message,
        confirmText: confirmText,
        cancelText: cancelText,
        isDestructive: isDestructive,
        icon: icon,
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final isDark = theme.brightness == Brightness.dark;

    return AppDialog(
      title: title,
      content: message,
      actions: [
        AppButton(
          onPressed: () {
            onCancel?.call();
            Navigator.of(context).pop(false);
          },
          variant: AppButtonVariant.tonal,
          child: Text(cancelText),
        ),
        AppButton(
          onPressed: () {
            onConfirm?.call();
            Navigator.of(context).pop(true);
          },
          variant: isDestructive ? AppButtonVariant.filled : AppButtonVariant.filled,
          child: Text(confirmText),
        ),
      ],
      semanticLabel: semanticLabel,
    );
  }
}

class AppBottomSheet extends StatelessWidget {
  const AppBottomSheet({
    super.key,
    required this.child,
    this.title,
    this.enableDrag = true,
    this.isDismissible = true,
    this.shape,
    this.clipBehavior = Clip.none,
    this.backgroundColor,
    this.elevation = AppElevation.level5,
    this.shadowColor,
    this.surfaceTintColor,
    this.constraints,
    this.isScrollControlled = false,
    this.useRootNavigator = true,
    this.routeSettings,
    this.semanticLabel,
  });

  final Widget child;
  final Widget? title;
  final bool enableDrag;
  final bool isDismissible;
  final ShapeBorder? shape;
  final Clip clipBehavior;
  final Color? backgroundColor;
  final double elevation;
  final Color? shadowColor;
  final Color? surfaceTintColor;
  final BoxConstraints? constraints;
  final bool isScrollControlled;
  final bool useRootNavigator;
  final RouteSettings? routeSettings;
  final String? semanticLabel;

  static Future<T?> show<T>({
    required BuildContext context,
    required Widget Function(BuildContext) builder,
    bool isScrollControlled = false,
    bool useRootNavigator = true,
    RouteSettings? routeSettings,
  }) {
    return showModalBottomSheet<T>(
      context: context,
      isScrollControlled: isScrollControlled,
      useRootNavigator: useRootNavigator,
      routeSettings: routeSettings,
      builder: builder,
    );
  }

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final isDark = theme.brightness == Brightness.dark;

    return Semantics(
      label: semanticLabel,
      dialog: true,
      child: Container(
        constraints: constraints,
        decoration: BoxDecoration(
          color: backgroundColor ?? (isDark ? AppColors.cardDark : AppColors.cardLight),
          borderRadius: const BorderRadius.vertical(top: Radius.circular(AppBorderRadius.xl)),
          boxShadow: [
            BoxShadow(
              color: Colors.black.withOpacity(0.2),
              blurRadius: 20,
              offset: const Offset(0, -4),
            ),
          ],
        ),
        clipBehavior: clipBehavior,
        child: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            Container(
              width: 36,
              height: 4,
              margin: const EdgeInsets.only(top: 12),
              decoration: BoxDecoration(
                color: isDark
                    ? AppColors.textSecondaryDark.withOpacity(0.4)
                    : AppColors.textSecondaryLight.withOpacity(0.4),
                borderRadius: BorderRadius.circular(2),
              ),
            ),
            if (title != null)
              Padding(
                padding: const EdgeInsets.fromLTRB(
                  AppSpacing.lg,
                  AppSpacing.lg,
                  AppSpacing.lg,
                  AppSpacing.md,
                ),
                child: DefaultTextStyle(
                  style: AppTypography.headlineSmall.copyWith(
                    color: isDark ? AppColors.textPrimaryDark : AppColors.textPrimaryLight,
                  ),
                  child: title!,
                ),
              ),
            Flexible(child: child),
            SafeArea(
              top: false,
              child: SizedBox(height: AppSpacing.md),
            ),
          ],
        ),
      ),
    );
  }
}