import 'package:flutter/material.dart';
import '../tokens.dart';

enum AppSnackBarType {
  info,
  success,
  warning,
  error,
}

class AppSnackBar {
  AppSnackBar._();

  static void show({
    required BuildContext context,
    required Widget content,
    AppSnackBarType type = AppSnackBarType.info,
    Widget? actionLabel,
    VoidCallback? onActionPressed,
    Duration duration = const Duration(seconds: 4),
    SnackBarBehavior behavior = SnackBarBehavior.floating,
    ShapeBorder? shape,
    EdgeInsetsGeometry? margin,
    EdgeInsetsGeometry? padding,
    double? width,
    DismissDirection dismissDirection = DismissDirection.horizontal,
    Animation<double>? animation,
    Duration animationDuration = AppAnimation.medium,
    Curve animationCurve = AppAnimation.standard,
    bool showCloseIcon = false,
    VoidCallback? onVisible,
    VoidCallback? onDismissed,
  }) {
    final theme = Theme.of(context);
    final isDark = theme.brightness == Brightness.dark;

    Color backgroundColor;
    Color textColor;
    IconData? leadingIcon;

    switch (type) {
      case AppSnackBarType.info:
        backgroundColor = isDark ? AppColors.info : AppColors.info;
        textColor = Colors.white;
        leadingIcon = Icons.info_outline;
        break;
      case AppSnackBarType.success:
        backgroundColor = isDark ? AppColors.success : AppColors.success;
        textColor = Colors.white;
        leadingIcon = Icons.check_circle_outline;
        break;
      case AppSnackBarType.warning:
        backgroundColor = isDark ? AppColors.warning : AppColors.warning;
        textColor = Colors.white;
        leadingIcon = Icons.warning_amber_outlined;
        break;
      case AppSnackBarType.error:
        backgroundColor = isDark ? AppColors.error : AppColors.error;
        textColor = Colors.white;
        leadingIcon = Icons.error_outline;
        break;
    }

    final snackBar = SnackBar(
      content: Row(
        children: [
          if (leadingIcon != null) ...[
            Icon(leadingIcon, color: textColor, size: 20),
            const SizedBox(width: AppSpacing.sm),
          ],
          Expanded(
            child: DefaultTextStyle(
              style: AppTypography.bodyMedium.copyWith(color: textColor),
              child: content,
            ),
          ),
          if (showCloseIcon)
            IconButton(
              icon: Icon(Icons.close, color: textColor, size: 20),
              onPressed: () => ScaffoldMessenger.of(context).hideCurrentSnackBar(),
              padding: EdgeInsets.zero,
              constraints: const BoxConstraints(),
              visualDensity: VisualDensity.compact,
            ),
        ],
      ),
      action: actionLabel != null && onActionPressed != null
          ? SnackBarAction(
              label: '',
              textColor: textColor,
              backgroundColor: Colors.transparent,
              onPressed: onActionPressed,
              child: DefaultTextStyle(
                style: AppTypography.labelLarge.copyWith(
                  color: textColor,
                  decoration: TextDecoration.underline,
                ),
                child: actionLabel,
              ),
            )
          : null,
      behavior: behavior,
      shape: shape ??
          RoundedRectangleBorder(
            borderRadius: BorderRadius.circular(AppBorderRadius.md),
          ),
      margin: margin ??
          const EdgeInsets.symmetric(horizontal: AppSpacing.md, vertical: AppSpacing.sm),
      padding: padding ??
          const EdgeInsets.symmetric(horizontal: AppSpacing.md, vertical: AppSpacing.md),
      width: width,
      dismissDirection: dismissDirection,
      duration: duration,
      animation: animation,
      backgroundColor: backgroundColor,
      elevation: AppElevation.level3,
      padding: padding ??
          const EdgeInsets.symmetric(horizontal: AppSpacing.md, vertical: AppSpacing.md),
    );

    ScaffoldMessenger.of(context)
      ..hideCurrentSnackBar()
      ..showSnackBar(snackBar)
      ..showSnackBar(snackBar).closed.then((_) {
        onDismissed?.call();
      });

    onVisible?.call();
  }

  static void showInfo({
    required BuildContext context,
    required Widget content,
    Widget? actionLabel,
    VoidCallback? onActionPressed,
    Duration duration = const Duration(seconds: 4),
    bool showCloseIcon = false,
  }) {
    show(
      context: context,
      content: content,
      type: AppSnackBarType.info,
      actionLabel: actionLabel,
      onActionPressed: onActionPressed,
      duration: duration,
      showCloseIcon: showCloseIcon,
    );
  }

  static void showSuccess({
    required BuildContext context,
    required Widget content,
    Widget? actionLabel,
    VoidCallback? onActionPressed,
    Duration duration = const Duration(seconds: 4),
    bool showCloseIcon = false,
  }) {
    show(
      context: context,
      content: content,
      type: AppSnackBarType.success,
      actionLabel: actionLabel,
      onActionPressed: onActionPressed,
      duration: duration,
      showCloseIcon: showCloseIcon,
    );
  }

  static void showWarning({
    required BuildContext context,
    required Widget content,
    Widget? actionLabel,
    VoidCallback? onActionPressed,
    Duration duration = const Duration(seconds: 6),
    bool showCloseIcon = true,
  }) {
    show(
      context: context,
      content: content,
      type: AppSnackBarType.warning,
      actionLabel: actionLabel,
      onActionPressed: onActionPressed,
      duration: duration,
      showCloseIcon: showCloseIcon,
    );
  }

  static void showError({
    required BuildContext context,
    required Widget content,
    Widget? actionLabel,
    VoidCallback? onActionPressed,
    Duration duration = const Duration(seconds: 8),
    bool showCloseIcon = true,
  }) {
    show(
      context: context,
      content: content,
      type: AppSnackBarType.error,
      actionLabel: actionLabel,
      onActionPressed: onActionPressed,
      duration: duration,
      showCloseIcon: showCloseIcon,
    );
  }

  static void hide(BuildContext context) {
    ScaffoldMessenger.of(context).hideCurrentSnackBar();
  }

  static void clear(BuildContext context) {
    ScaffoldMessenger.of(context).clearSnackBars();
  }
}

class AppBanner extends StatelessWidget {
  const AppBanner({
    super.key,
    required this.content,
    this.type = AppSnackBarType.info,
    this.leading,
    this.actions,
    this.onDismissed,
    this.padding = const EdgeInsets.all(AppSpacing.md),
    this.backgroundColor,
    this.forceBelowAppBar = false,
  });

  final Widget content;
  final AppSnackBarType type;
  final Widget? leading;
  final List<Widget>? actions;
  final VoidCallback? onDismissed;
  final EdgeInsetsGeometry padding;
  final Color? backgroundColor;
  final bool forceBelowAppBar;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final isDark = theme.brightness == Brightness.dark;

    Color effectiveBackgroundColor;
    Color textColor;
    IconData? defaultLeadingIcon;

    switch (type) {
      case AppSnackBarType.info:
        effectiveBackgroundColor = backgroundColor ??
            (isDark ? AppColors.info.withOpacity(0.16) : AppColors.info.withOpacity(0.12));
        textColor = isDark ? AppColors.info : AppColors.info;
        defaultLeadingIcon = Icons.info_outline;
        break;
      case AppSnackBarType.success:
        effectiveBackgroundColor = backgroundColor ??
            (isDark ? AppColors.success.withOpacity(0.16) : AppColors.success.withOpacity(0.12));
        textColor = isDark ? AppColors.success : AppColors.success;
        defaultLeadingIcon = Icons.check_circle_outline;
        break;
      case AppSnackBarType.warning:
        effectiveBackgroundColor = backgroundColor ??
            (isDark ? AppColors.warning.withOpacity(0.16) : AppColors.warning.withOpacity(0.12));
        textColor = isDark ? AppColors.warning : AppColors.warning;
        defaultLeadingIcon = Icons.warning_amber_outlined;
        break;
      case AppSnackBarType.error:
        effectiveBackgroundColor = backgroundColor ??
            (isDark ? AppColors.error.withOpacity(0.16) : AppColors.error.withOpacity(0.12));
        textColor = isDark ? AppColors.error : AppColors.error;
        defaultLeadingIcon = Icons.error_outline;
        break;
    }

    return MaterialBanner(
      content: DefaultTextStyle(
        style: AppTypography.bodyMedium.copyWith(color: textColor),
        child: content,
      ),
      leading: leading ??
          Icon(defaultLeadingIcon, color: textColor, size: 24),
      backgroundColor: effectiveBackgroundColor,
      forceBelowAppBar: forceBelowAppBar,
      padding: padding,
      actions: actions ??
          [
            TextButton(
              onPressed: () {
                onDismissed?.call();
                ScaffoldMessenger.of(context).hideCurrentMaterialBanner();
              },
              child: Text(
                'Dismiss',
                style: AppTypography.labelLarge.copyWith(color: textColor),
              ),
            ),
          ],
    );
  }
}

class AppSnackBarHost extends StatelessWidget {
  const AppSnackBarHost({
    super.key,
    required this.child,
  });

  final Widget child;

  @override
  Widget build(BuildContext context) {
    return ScaffoldMessenger(
      child: child,
    );
  }
}