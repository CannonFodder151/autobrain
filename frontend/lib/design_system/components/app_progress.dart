import 'package:flutter/material.dart';
import '../tokens.dart';

class AppProgressIndicator extends StatelessWidget {
  const AppProgressIndicator({
    super.key,
    this.value,
    this.color,
    this.backgroundColor,
    this.strokeWidth = 4,
    this.radius = 12,
    this.semanticsLabel,
    this.semanticsValue,
  });

  final double? value;
  final Color? color;
  final Color? backgroundColor;
  final double strokeWidth;
  final double radius;
  final String? semanticsLabel;
  final String? semanticsValue;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final isDark = theme.brightness == Brightness.dark;

    return SizedBox(
      width: radius * 2,
      height: radius * 2,
      child: Semantics(
        label: semanticsLabel,
        value: semanticsValue,
        child: CircularProgressIndicator(
          value: value,
          strokeWidth: strokeWidth,
          valueColor: AlwaysStoppedAnimation<Color>(
            color ?? (isDark ? AppColors.primary : AppColors.primaryDark),
          ),
          backgroundColor: backgroundColor ??
              (isDark
                  ? AppColors.primary.withOpacity(0.2)
                  : AppColors.primaryDark.withOpacity(0.15)),
          strokeCap: StrokeCap.round,
        ),
      ),
    );
  }
}

class AppLinearProgressIndicator extends StatelessWidget {
  const AppLinearProgressIndicator({
    super.key,
    this.value,
    this.color,
    this.backgroundColor,
    this.minHeight = 4,
    this.borderRadius = AppBorderRadius.pill,
    this.semanticsLabel,
    this.semanticsValue,
  });

  final double? value;
  final Color? color;
  final Color? backgroundColor;
  final double minHeight;
  final double borderRadius;
  final String? semanticsLabel;
  final String? semanticsValue;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final isDark = theme.brightness == Brightness.dark;

    return Semantics(
      label: semanticsLabel,
      value: semanticsValue,
      child: ClipRRect(
        borderRadius: BorderRadius.circular(borderRadius),
        child: LinearProgressIndicator(
          value: value,
          minHeight: minHeight,
          valueColor: AlwaysStoppedAnimation<Color>(
            color ?? (isDark ? AppColors.primary : AppColors.primaryDark),
          ),
          backgroundColor: backgroundColor ??
              (isDark
                  ? AppColors.primary.withOpacity(0.2)
                  : AppColors.primaryDark.withOpacity(0.15)),
          borderRadius: BorderRadius.circular(borderRadius),
        ),
      ),
    );
  }
}

class AppProgressRing extends StatelessWidget {
  const AppProgressRing({
    super.key,
    required this.progress,
    this.size = 48,
    this.strokeWidth = 4,
    this.color,
    this.backgroundColor,
    this.child,
    this.semanticsLabel,
    this.semanticsValue,
    this.animationDuration = AppAnimation.medium,
  });

  final double progress;
  final double size;
  final double strokeWidth;
  final Color? color;
  final Color? backgroundColor;
  final Widget? child;
  final String? semanticsLabel;
  final String? semanticsValue;
  final Duration animationDuration;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final isDark = theme.brightness == Brightness.dark;

    return Semantics(
      label: semanticsLabel,
      value: semanticsValue,
      child: SizedBox(
        width: size,
        height: size,
        child: Stack(
          alignment: Alignment.center,
          children: [
            TweenAnimationBuilder<double>(
              tween: Tween<double>(begin: 0, end: progress.clamp(0.0, 1.0)),
              duration: animationDuration,
              curve: AppAnimation.emphasized,
              builder: (context, value, child) {
                return CustomPaint(
                  size: Size(size, size),
                  painter: _ProgressRingPainter(
                    progress: value,
                    strokeWidth: strokeWidth,
                    color: color ?? (isDark ? AppColors.primary : AppColors.primaryDark),
                    backgroundColor: backgroundColor ??
                        (isDark
                            ? AppColors.primary.withOpacity(0.2)
                            : AppColors.primaryDark.withOpacity(0.15)),
                  ),
                );
              },
            ),
            if (child != null) child!,
          ],
        ),
      ),
    );
  }
}

class _ProgressRingPainter extends CustomPainter {
  _ProgressRingPainter({
    required this.progress,
    required this.strokeWidth,
    required this.color,
    required this.backgroundColor,
  });

  final double progress;
  final double strokeWidth;
  final Color color;
  final Color backgroundColor;

  @override
  void paint(Canvas canvas, Size size) {
    final center = Offset(size.width / 2, size.height / 2);
    final radius = (size.width - strokeWidth) / 2;

    final backgroundPaint = Paint()
      ..color = backgroundColor
      ..strokeWidth = strokeWidth
      ..style = PaintingStyle.stroke
      ..strokeCap = StrokeCap.round;

    final progressPaint = Paint()
      ..color = color
      ..strokeWidth = strokeWidth
      ..style = PaintingStyle.stroke
      ..strokeCap = StrokeCap.round;

    canvas.drawCircle(center, radius, backgroundPaint);

    const startAngle = -pi / 2;
    final sweepAngle = 2 * pi * progress;

    canvas.drawArc(
      Rect.fromCircle(center: center, radius: radius),
      startAngle,
      sweepAngle,
      false,
      progressPaint,
    );
  }

  @override
  bool shouldRepaint(covariant CustomPainter oldDelegate) {
    return oldDelegate is _ProgressRingPainter &&
        (oldDelegate.progress != progress ||
            oldDelegate.color != color ||
            oldDelegate.backgroundColor != backgroundColor);
  }
}

class AppSkeleton extends StatelessWidget {
  const AppSkeleton({
    super.key,
    this.width,
    this.height,
    this.borderRadius = AppBorderRadius.md,
    this.highlightColor,
    this.baseColor,
    this.duration = AppAnimation.slow,
    this.enabled = true,
  });

  final double? width;
  final double? height;
  final double borderRadius;
  final Color? highlightColor;
  final Color? baseColor;
  final Duration duration;
  final bool enabled;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final isDark = theme.brightness == Brightness.dark;

    if (!enabled) {
      return const SizedBox.shrink();
    }

    return Shimmer.fromColors(
      baseColor: baseColor ??
          (isDark ? AppColors.cardDark : AppColors.cardLight),
      highlightColor: highlightColor ??
          (isDark
              ? AppColors.cardDark.withOpacity(0.5)
              : AppColors.cardLight.withOpacity(0.5)),
      period: duration,
      child: Container(
        width: width,
        height: height,
        decoration: BoxDecoration(
          color: baseColor ??
              (isDark ? AppColors.cardDark : AppColors.cardLight),
          borderRadius: BorderRadius.circular(borderRadius),
        ),
      ),
    );
  }
}

class AppSkeletonList extends StatelessWidget {
  const AppSkeletonList({
    super.key,
    this.itemCount = 5,
    this.itemHeight = 80,
    this.spacing = AppSpacing.md,
    this.padding = const EdgeInsets.all(AppSpacing.md),
    this.itemBuilder,
    this.enabled = true,
  });

  final int itemCount;
  final double itemHeight;
  final double spacing;
  final EdgeInsetsGeometry padding;
  final Widget Function(BuildContext, int)? itemBuilder;
  final bool enabled;

  @override
  Widget build(BuildContext context) {
    if (!enabled) {
      return const SizedBox.shrink();
    }

    return Padding(
      padding: padding,
      child: ListView.separated(
        shrinkWrap: true,
        physics: const NeverScrollableScrollPhysics(),
        itemCount: itemCount,
        separatorBuilder: (_, __) => SizedBox(height: spacing),
        itemBuilder: (context, index) {
          if (itemBuilder != null) {
            return itemBuilder!(context, index);
          }
          return AppSkeleton(
            height: itemHeight,
            borderRadius: AppBorderRadius.lg,
          );
        },
      ),
    );
  }
}

class AppSkeletonGrid extends StatelessWidget {
  const AppSkeletonGrid({
    super.key,
    this.itemCount = 6,
    this.crossAxisCount = 2,
    this.itemAspectRatio = 1,
    this.spacing = AppSpacing.md,
    this.padding = const EdgeInsets.all(AppSpacing.md),
    this.itemBuilder,
    this.enabled = true,
  });

  final int itemCount;
  final int crossAxisCount;
  final double itemAspectRatio;
  final double spacing;
  final EdgeInsetsGeometry padding;
  final Widget Function(BuildContext, int)? itemBuilder;
  final bool enabled;

  @override
  Widget build(BuildContext context) {
    if (!enabled) {
      return const SizedBox.shrink();
    }

    return Padding(
      padding: padding,
      child: GridView.builder(
        shrinkWrap: true,
        physics: const NeverScrollableScrollPhysics(),
        gridDelegate: SliverGridDelegateWithFixedCrossAxisCount(
          crossAxisCount: crossAxisCount,
          childAspectRatio: itemAspectRatio,
          crossAxisSpacing: spacing,
          mainAxisSpacing: spacing,
        ),
        itemCount: itemCount,
        itemBuilder: (context, index) {
          if (itemBuilder != null) {
            return itemBuilder!(context, index);
          }
          return AppSkeleton(
            borderRadius: AppBorderRadius.lg,
          );
        },
      ),
    );
  }
}

class AppLoadingOverlay extends StatelessWidget {
  const AppLoadingOverlay({
    super.key,
    required this.isLoading,
    required this.child,
    this.progress,
    this.message,
    this.barrierColor,
    this.barrierDismissible = false,
  });

  final bool isLoading;
  final Widget child;
  final double? progress;
  final String? message;
  final Color? barrierColor;
  final bool barrierDismissible;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final isDark = theme.brightness == Brightness.dark;

    return Stack(
      children: [
        child,
        if (isLoading)
          ModalBarrier(
            dismissible: barrierDismissible,
            color: barrierColor ??
                (isDark
                    ? AppColors.overlayDark.withOpacity(0.5)
                    : AppColors.overlayLight.withOpacity(0.5)),
          ),
        if (isLoading)
          Center(
            child: AppCard(
              padding: const EdgeInsets.all(AppSpacing.xl),
              child: Column(
                mainAxisSize: MainAxisSize.min,
                children: [
                  if (progress != null)
                    AppProgressRing(
                      progress: progress!,
                      size: 64,
                      strokeWidth: 6,
                    )
                  else
                    const AppProgressIndicator(),
                  if (message != null) ...[
                    const SizedBox(height: AppSpacing.lg),
                    Text(
                      message!,
                      style: AppTypography.bodyMedium.copyWith(
                        color: isDark
                            ? AppColors.textSecondaryDark
                            : AppColors.textSecondaryLight,
                      ),
                      textAlign: TextAlign.center,
                    ),
                  ],
                ],
              ),
            ),
          ),
      ],
    );
  }
}

class AppEmptyState extends StatelessWidget {
  const AppEmptyState({
    super.key,
    required this.icon,
    required this.title,
    this.message,
    this.action,
    this.iconSize = 64,
    this.iconColor,
    this.spacing = AppSpacing.lg,
  });

  final Widget icon;
  final Widget title;
  final Widget? message;
  final Widget? action;
  final double iconSize;
  final Color? iconColor;
  final double spacing;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final isDark = theme.brightness == Brightness.dark;

    return Center(
      child: Padding(
        padding: const EdgeInsets.all(AppSpacing.xl),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            IconTheme(
              data: IconThemeData(
                size: iconSize,
                color: iconColor ??
                    (isDark ? AppColors.textSecondaryDark : AppColors.textSecondaryLight),
              ),
              child: icon,
            ),
            SizedBox(height: spacing),
            DefaultTextStyle(
              style: AppTypography.headlineSmall.copyWith(
                color: isDark ? AppColors.textPrimaryDark : AppColors.textPrimaryLight,
              ),
              child: title,
            ),
            if (message != null) ...[
              SizedBox(height: AppSpacing.sm),
              DefaultTextStyle(
                style: AppTypography.bodyMedium.copyWith(
                  color: isDark ? AppColors.textSecondaryDark : AppColors.textSecondaryLight,
                ),
                child: message!,
              ),
            ],
            if (action != null) ...[
              SizedBox(height: spacing),
              action!,
            ],
          ],
        ),
      ),
    );
  }
}

class AppErrorState extends StatelessWidget {
  const AppErrorState({
    super.key,
    this.title = 'Something went wrong',
    this.message = 'Please try again later.',
    this.icon = const Icon(Icons.error_outline),
    this.onRetry,
    this.retryLabel = 'Try again',
    this.iconSize = 64,
  });

  final String title;
  final String message;
  final Widget icon;
  final VoidCallback? onRetry;
  final String retryLabel;
  final double iconSize;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final isDark = theme.brightness == Brightness.dark;

    return AppEmptyState(
      icon: IconTheme(
        data: IconThemeData(
          size: iconSize,
          color: isDark ? AppColors.error : AppColors.error,
        ),
        child: icon,
      ),
      title: Text(title),
      message: Text(message),
      action: onRetry != null
          ? AppButton(
              onPressed: onRetry,
              variant: AppButtonVariant.filled,
              child: Text(retryLabel),
            )
          : null,
    );
  }
}