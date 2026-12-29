import 'package:flutter/material.dart';
import 'tokens.dart';

class ResponsiveBreakpoints {
  static const mobile = AppBreakpoints.mobile;
  static const tablet = AppBreakpoints.tablet;
  static const desktop = AppBreakpoints.desktop;
  static const wideDesktop = AppBreakpoints.wideDesktop;
  static const ultraWide = AppBreakpoints.ultraWide;
}

class ResponsiveSpacing {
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
}

class ResponsiveData {
  const ResponsiveData({
    required this.isMobile,
    required this.isTablet,
    required this.isDesktop,
    required this.isWideDesktop,
    required this.isUltraWide,
    required this.maxContentWidth,
    required this.contentPadding,
    this.scale = 1.0,
  });

  final bool isMobile;
  final bool isTablet;
  final bool isDesktop;
  final bool isWideDesktop;
  final bool isUltraWide;
  final double maxContentWidth;
  final EdgeInsetsGeometry contentPadding;
  final double scale;

  bool get isAnyDesktop => isDesktop || isWideDesktop || isUltraWide;
  bool get isTabletOrLarger => isTablet || isAnyDesktop;
}

extension ResponsiveContext on BuildContext {
  ResponsiveData get responsive {
    final width = MediaQuery.of(this).size.width;
    final shortestSide = MediaQuery.of(this).size.shortestSide;

    final isMobile = shortestSide < ResponsiveBreakpoints.mobile;
    final isTablet = shortestSide >= ResponsiveBreakpoints.mobile &&
        shortestSide < ResponsiveBreakpoints.desktop;
    final isDesktop = shortestSide >= ResponsiveBreakpoints.desktop &&
        shortestSide < ResponsiveBreakpoints.wideDesktop;
    final isWideDesktop = shortestSide >= ResponsiveBreakpoints.wideDesktop &&
        shortestSide < ResponsiveBreakpoints.ultraWide;
    final isUltraWide = shortestSide >= ResponsiveBreakpoints.ultraWide;

    double maxContentWidth;
    EdgeInsetsGeometry contentPadding;
    double scale = 1.0;

    if (isMobile) {
      maxContentWidth = double.infinity;
      contentPadding = const EdgeInsets.symmetric(
        horizontal: ResponsiveSpacing.insetMd,
        vertical: ResponsiveSpacing.insetMd,
      );
    } else if (isTablet) {
      maxContentWidth = ResponsiveBreakpoints.tablet;
      contentPadding = const EdgeInsets.symmetric(
        horizontal: ResponsiveSpacing.insetLg,
        vertical: ResponsiveSpacing.insetLg,
      );
      scale = 0.9;
    } else if (isDesktop) {
      maxContentWidth = width.clamp(
        ResponsiveBreakpoints.desktop,
        ResponsiveBreakpoints.wideDesktop,
      );
      contentPadding = const EdgeInsets.symmetric(
        horizontal: ResponsiveSpacing.insetXl,
        vertical: ResponsiveSpacing.insetXl,
      );
      scale = 0.85;
    } else if (isWideDesktop) {
      maxContentWidth = ResponsiveBreakpoints.wideDesktop;
      contentPadding = const EdgeInsets.symmetric(
        horizontal: ResponsiveSpacing.insetXl,
        vertical: ResponsiveSpacing.insetXl,
      );
      scale = 0.8;
    } else {
      maxContentWidth = ResponsiveBreakpoints.ultraWide;
      contentPadding = const EdgeInsets.symmetric(
        horizontal: ResponsiveSpacing.insetXl * 2,
        vertical: ResponsiveSpacing.insetXl,
      );
      scale = 0.75;
    }

    return ResponsiveData(
      isMobile: isMobile,
      isTablet: isTablet,
      isDesktop: isDesktop,
      isWideDesktop: isWideDesktop,
      isUltraWide: isUltraWide,
      maxContentWidth: maxContentWidth,
      contentPadding: contentPadding,
      scale: scale,
    );
  }

  bool get isMobile => responsive.isMobile;
  bool get isTablet => responsive.isTablet;
  bool get isDesktop => responsive.isDesktop;
  bool get isWideDesktop => responsive.isWideDesktop;
  bool get isUltraWide => responsive.isUltraWide;
  bool get isAnyDesktop => responsive.isAnyDesktop;
  bool get isTabletOrLarger => responsive.isTabletOrLarger;

  double get maxContentWidth => responsive.maxContentWidth;
  EdgeInsetsGeometry get contentPadding => responsive.contentPadding;
  double get responsiveScale => responsive.scale;
}

class ResponsiveLayout extends StatelessWidget {
  const ResponsiveLayout({
    super.key,
    required this.mobile,
    this.tablet,
    this.desktop,
    this.wideDesktop,
    this.ultraWide,
    this.padding,
    this.alignment = Alignment.topCenter,
  });

  final Widget mobile;
  final Widget? tablet;
  final Widget? desktop;
  final Widget? wideDesktop;
  final Widget? ultraWide;
  final EdgeInsetsGeometry? padding;
  final Alignment alignment;

  @override
  Widget build(BuildContext context) {
    final data = context.responsive;

    Widget child;
    if (data.isUltraWide && ultraWide != null) {
      child = ultraWide!;
    } else if (data.isWideDesktop && wideDesktop != null) {
      child = wideDesktop!;
    } else if (data.isDesktop && desktop != null) {
      child = desktop!;
    } else if (data.isTablet && tablet != null) {
      child = tablet!;
    } else {
      child = mobile;
    }

    return Center(
      child: ConstrainedBox(
        constraints: BoxConstraints(maxWidth: data.maxContentWidth),
        child: Padding(
          padding: padding ?? data.contentPadding,
          child: child,
        ),
      ),
    );
  }
}

class ResponsiveBuilder extends StatelessWidget {
  const ResponsiveBuilder({
    super.key,
    required this.builder,
  });

  final Widget Function(BuildContext, ResponsiveData) builder;

  @override
  Widget build(BuildContext context) {
    return builder(context, context.responsive);
  }
}

class ResponsiveValue<T> {
  const ResponsiveValue({
    required this.mobile,
    this.tablet,
    this.desktop,
    this.wideDesktop,
    this.ultraWide,
  });

  final T mobile;
  final T? tablet;
  final T? desktop;
  final T? wideDesktop;
  final T? ultraWide;

  T resolve(BuildContext context) {
    final data = context.responsive;

    if (data.isUltraWide && ultraWide != null) return ultraWide!;
    if (data.isWideDesktop && wideDesktop != null) return wideDesktop!;
    if (data.isDesktop && desktop != null) return desktop!;
    if (data.isTablet && tablet != null) return tablet!;
    return mobile;
  }
}

extension ResponsiveValueExtension<T> on ResponsiveValue<T> {
  T get value => resolve;
}

class ResponsiveGridDelegate extends SliverGridDelegate {
  const ResponsiveGridDelegate({
    this.mobileCrossAxisCount = 1,
    this.tabletCrossAxisCount = 2,
    this.desktopCrossAxisCount = 3,
    this.wideDesktopCrossAxisCount = 4,
    this.ultraWideCrossAxisCount = 5,
    this.childAspectRatio = 1.0,
    this.crossAxisSpacing = ResponsiveSpacing.md,
    this.mainAxisSpacing = ResponsiveSpacing.md,
  });

  final int mobileCrossAxisCount;
  final int tabletCrossAxisCount;
  final int desktopCrossAxisCount;
  final int wideDesktopCrossAxisCount;
  final int ultraWideCrossAxisCount;
  final double childAspectRatio;
  final double crossAxisSpacing;
  final double mainAxisSpacing;

  @override
  SliverGridLayout getLayout(SliverConstraints constraints) {
    final width = constraints.crossAxisExtent;
    int crossAxisCount;

    if (width >= ResponsiveBreakpoints.ultraWide) {
      crossAxisCount = ultraWideCrossAxisCount;
    } else if (width >= ResponsiveBreakpoints.wideDesktop) {
      crossAxisCount = wideDesktopCrossAxisCount;
    } else if (width >= ResponsiveBreakpoints.desktop) {
      crossAxisCount = desktopCrossAxisCount;
    } else if (width >= ResponsiveBreakpoints.tablet) {
      crossAxisCount = tabletCrossAxisCount;
    } else {
      crossAxisCount = mobileCrossAxisCount;
    }

    final usableWidth = width - (crossAxisCount - 1) * crossAxisSpacing;
    final childWidth = usableWidth / crossAxisCount;
    final childHeight = childWidth / childAspectRatio;

    return SliverGridRegularTileLayout(
      crossAxisCount: crossAxisCount,
      mainAxisStride: childHeight + mainAxisSpacing,
      crossAxisStride: childWidth + crossAxisSpacing,
      childMainAxisExtent: childHeight,
      childCrossAxisExtent: childWidth,
      mainAxisSpacing: mainAxisSpacing,
      crossAxisSpacing: crossAxisSpacing,
    );
  }

  @override
  bool shouldRelayout(covariant SliverGridDelegate oldDelegate) {
    return oldDelegate is ResponsiveGridDelegate &&
        (oldDelegate.mobileCrossAxisCount != mobileCrossAxisCount ||
            oldDelegate.tabletCrossAxisCount != tabletCrossAxisCount ||
            oldDelegate.desktopCrossAxisCount != desktopCrossAxisCount ||
            oldDelegate.wideDesktopCrossAxisCount != wideDesktopCrossAxisCount ||
            oldDelegate.ultraWideCrossAxisCount != ultraWideCrossAxisCount ||
            oldDelegate.childAspectRatio != childAspectRatio ||
            oldDelegate.crossAxisSpacing != crossAxisSpacing ||
            oldDelegate.mainAxisSpacing != mainAxisSpacing);
  }
}

class ResponsiveWrap extends StatelessWidget {
  const ResponsiveWrap({
    super.key,
    required this.children,
    this.spacing = ResponsiveSpacing.md,
    this.runSpacing = ResponsiveSpacing.md,
    this.alignment = WrapAlignment.start,
    this.runAlignment = WrapAlignment.start,
    this.crossAxisAlignment = WrapCrossAlignment.start,
    this.direction = Axis.horizontal,
    this.textDirection,
    this.verticalDirection = VerticalDirection.down,
    this.clipBehavior = Clip.none,
  });

  final List<Widget> children;
  final double spacing;
  final double runSpacing;
  final WrapAlignment alignment;
  final WrapAlignment runAlignment;
  final WrapCrossAlignment crossAxisAlignment;
  final Axis direction;
  final TextDirection? textDirection;
  final VerticalDirection verticalDirection;
  final Clip clipBehavior;

  @override
  Widget build(BuildContext context) {
    return Wrap(
      spacing: spacing,
      runSpacing: runSpacing,
      alignment: alignment,
      runAlignment: runAlignment,
      crossAxisAlignment: crossAxisAlignment,
      direction: direction,
      textDirection: textDirection,
      verticalDirection: verticalDirection,
      clipBehavior: clipBehavior,
      children: children,
    );
  }
}

class ResponsiveVisibility extends StatelessWidget {
  const ResponsiveVisibility({
    super.key,
    required this.child,
    this.visibleOnMobile = true,
    this.visibleOnTablet = true,
    this.visibleOnDesktop = true,
    this.visibleOnWideDesktop = true,
    this.visibleOnUltraWide = true,
    this.replacement = const SizedBox.shrink(),
  });

  final Widget child;
  final bool visibleOnMobile;
  final bool visibleOnTablet;
  final bool visibleOnDesktop;
  final bool visibleOnWideDesktop;
  final bool visibleOnUltraWide;
  final Widget replacement;

  @override
  Widget build(BuildContext context) {
    final data = context.responsive;

    bool visible = false;
    if (data.isMobile && visibleOnMobile) visible = true;
    if (data.isTablet && visibleOnTablet) visible = true;
    if (data.isDesktop && visibleOnDesktop) visible = true;
    if (data.isWideDesktop && visibleOnWideDesktop) visible = true;
    if (data.isUltraWide && visibleOnUltraWide) visible = true;

    return visible ? child : replacement;
  }
}

class ResponsivePadding extends StatelessWidget {
  const ResponsivePadding({
    super.key,
    required this.child,
    this.mobile = const EdgeInsets.all(ResponsiveSpacing.insetMd),
    this.tablet,
    this.desktop,
    this.wideDesktop,
    this.ultraWide,
  });

  final Widget child;
  final EdgeInsetsGeometry mobile;
  final EdgeInsetsGeometry? tablet;
  final EdgeInsetsGeometry? desktop;
  final EdgeInsetsGeometry? wideDesktop;
  final EdgeInsetsGeometry? ultraWide;

  @override
  Widget build(BuildContext context) {
    final data = context.responsive;

    EdgeInsetsGeometry padding;
    if (data.isUltraWide && ultraWide != null) {
      padding = ultraWide!;
    } else if (data.isWideDesktop && wideDesktop != null) {
      padding = wideDesktop!;
    } else if (data.isDesktop && desktop != null) {
      padding = desktop!;
    } else if (data.isTablet && tablet != null) {
      padding = tablet!;
    } else {
      padding = mobile;
    }

    return Padding(padding: padding, child: child);
  }
}