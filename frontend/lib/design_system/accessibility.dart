import 'package:flutter/material.dart';
import 'package:flutter/semantics.dart';

class AppSemantics {
  static SemanticsProperties button({
    required String label,
    bool enabled = true,
    bool selected = false,
    bool toggled = false,
    String? hint,
    String? increasedValue,
    String? decreasedValue,
  }) {
    return SemanticsProperties(
      label: label,
      button: true,
      enabled: enabled,
      selected: selected,
      toggled: toggled,
      hint: hint,
      increasedValue: increasedValue,
      decreasedValue: decreasedValue,
    );
  }

  static SemanticsProperties textField({
    required String label,
    String? hint,
    String? value,
    bool enabled = true,
    bool readOnly = false,
    bool obscureText = false,
    TextCapitalization textCapitalization = TextCapitalization.none,
  }) {
    return SemanticsProperties(
      label: label,
      hint: hint,
      value: value,
      textField: true,
      enabled: enabled,
      readOnly: readOnly,
      obscureText: obscureText,
      textCapitalization: textCapitalization,
    );
  }

  static SemanticsProperties header({
    required String label,
    int level = 1,
  }) {
    return SemanticsProperties(
      label: label,
      header: true,
      headingLevel: level,
    );
  }

  static SemanticsProperties link({
    required String label,
    String? hint,
    bool enabled = true,
  }) {
    return SemanticsProperties(
      label: label,
      link: true,
      enabled: enabled,
      hint: hint,
    );
  }

  static SemanticsProperties image({
    required String label,
    bool isLiveRegion = false,
  }) {
    return SemanticsProperties(
      label: label,
      image: true,
      liveRegion: isLiveRegion,
    );
  }

  static SemanticsProperties alert({
    required String label,
    bool isLiveRegion = true,
  }) {
    return SemanticsProperties(
      label: label,
      liveRegion: isLiveRegion,
    );
  }

  static SemanticsProperties progressIndicator({
    required String label,
    String? value,
    bool isIndeterminate = false,
  }) {
    return SemanticsProperties(
      label: label,
      value: value,
      progressIndicator: true,
    );
  }

  static SemanticsProperties slider({
    required String label,
    required String value,
    double min = 0.0,
    double max = 1.0,
    double? step,
    bool enabled = true,
  }) {
    return SemanticsProperties(
      label: label,
      value: value,
      slider: true,
      enabled: enabled,
      minValue: min,
      maxValue: max,
      step: step,
    );
  }

  static SemanticsProperties checkbox({
    required String label,
    bool checked = false,
    bool enabled = true,
  }) {
    return SemanticsProperties(
      label: label,
      checked: checked,
      enabled: enabled,
      toggled: checked,
    );
  }

  static SemanticsProperties switchControl({
    required String label,
    bool on = false,
    bool enabled = true,
  }) {
    return SemanticsProperties(
      label: label,
      on: on,
      enabled: enabled,
      toggled: on,
    );
  }

  static SemanticsProperties tab({
    required String label,
    bool selected = false,
    int index = 0,
    int count = 1,
  }) {
    return SemanticsProperties(
      label: label,
      selected: selected,
      index: index,
      count: count,
    );
  }

  static SemanticsProperties listItem({
    required String label,
    int index = 0,
    int count = 1,
    bool selected = false,
  }) {
    return SemanticsProperties(
      label: label,
      selected: selected,
      index: index,
      count: count,
    );
  }
}

class AppFocusOrder extends StatelessWidget {
  const AppFocusOrder({
    super.key,
    required this.children,
    this.autoFocus = false,
    this.descendantsAreFocusable = true,
    this.descendantsAreTraversable = true,
  });

  final List<Widget> children;
  final bool autoFocus;
  final bool descendantsAreFocusable;
  final bool descendantsAreTraversable;

  @override
  Widget build(BuildContext context) {
    return FocusTraversalGroup(
      policy: OrderedTraversalPolicy(),
      child: Focus(
        autofocus: autoFocus,
        descendantsAreFocusable: descendantsAreFocusable,
        descendantsAreTraversable: descendantsAreTraversable,
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: children.asMap().entries.map((entry) {
            return FocusOrder(entry.key, child: entry.value);
          }).toList(),
        ),
      ),
    );
  }
}

class AppFocusableWidget extends StatelessWidget {
  const AppFocusableWidget({
    super.key,
    required this.child,
    this.onFocusChange,
    this.canRequestFocus = true,
    this.skipTraversal = false,
    this.descendantsAreFocusable = true,
    this.descendantsAreTraversable = true,
    this.autofocus = false,
  });

  final Widget child;
  final ValueChanged<bool>? onFocusChange;
  final bool canRequestFocus;
  final bool skipTraversal;
  final bool descendantsAreFocusable;
  final bool descendantsAreTraversable;
  final bool autofocus;

  @override
  Widget build(BuildContext context) {
    return Focus(
      canRequestFocus: canRequestFocus,
      skipTraversal: skipTraversal,
      descendantsAreFocusable: descendantsAreFocusable,
      descendantsAreTraversable: descendantsAreTraversable,
      autofocus: autofocus,
      onFocusChange: onFocusChange,
      child: child,
    );
  }
}

class AppSemanticWrapper extends StatelessWidget {
  const AppSemanticWrapper({
    super.key,
    required this.child,
    required this.properties,
    this.merge = false,
    this.explicitChildNodes = false,
  });

  final Widget child;
  final SemanticsProperties properties;
  final bool merge;
  final bool explicitChildNodes;

  @override
  Widget build(BuildContext context) {
    return Semantics.fromProperties(
      properties: properties,
      merge: merge,
      explicitChildNodes: explicitChildNodes,
      child: child,
    );
  }
}

class AppLiveRegion extends StatelessWidget {
  const AppLiveRegion({
    super.key,
    required this.child,
    this.atomic = true,
    this.busy = false,
    this.relevant = SemanticsRelevant.all,
    this.root = false,
  });

  final Widget child;
  final bool atomic;
  final bool busy;
  final SemanticsRelevant relevant;
  final bool root;

  @override
  Widget build(BuildContext context) {
    return Semantics(
      liveRegion: true,
      atomic: atomic,
      busy: busy,
      relevant: relevant,
      root: root,
      child: child,
    );
  }
}

class AppAnnouncer {
  static void announce(BuildContext context, String message, {TextDirection? textDirection}) {
    SemanticsService.announce(message, textDirection ?? Directionality.of(context));
  }

  static void assertive(BuildContext context, String message, {TextDirection? textDirection}) {
    SemanticsService.announce(message, textDirection ?? Directionality.of(context), assertive: true);
  }
}

class AppTooltipAccessibility {
  static String tooltipForButton(String label, {String? shortcut}) {
    return shortcut != null ? '$label ($shortcut)' : label;
  }

  static String tooltipForIconButton(String label, {String? shortcut}) {
    return tooltipForButton(label, shortcut: shortcut);
  }

  static String tooltipForMenuItem(String label, {bool isEnabled = true}) {
    return isEnabled ? label : '$label (disabled)';
  }
}

extension AccessibleWidget on Widget {
  Widget accessible({
    String? label,
    String? hint,
    bool button = false,
    bool enabled = true,
    bool selected = false,
    bool header = false,
    int headingLevel = 1,
    bool liveRegion = false,
    bool image = false,
    bool link = false,
    bool textField = false,
    String? value,
    bool readOnly = false,
    bool obscureText = false,
    Map<String, String>? customProperties,
  }) {
    return Semantics(
      label: label,
      hint: hint,
      button: button,
      enabled: enabled,
      selected: selected,
      header: header,
      headingLevel: headingLevel,
      liveRegion: liveRegion,
      image: image,
      link: link,
      textField: textField,
      value: value,
      readOnly: readOnly,
      obscureText: obscureText,
      child: this,
    );
  }

  Widget accessibleCustom(Map<String, String> properties) {
    return Semantics(
      properties: SemanticsProperties.fromMap(properties),
      child: this,
    );
  }
}

class AppHighContrastColors {
  static const Map<Color, Color> highContrastMap = {
    Color(0xFF00B7FF): Color(0xFF0099CC),
    Color(0xFF1A4DFF): Color(0xFF0033CC),
    Color(0xFFF59E0B): Color(0xFFCC7700),
    Color(0xFF10B981): Color(0xFF009966),
    Color(0xFFEF4444): Color(0xFFCC0000),
    Color(0xFF9CA3AF): Color(0xFF666666),
    Color(0xFF6B7280): Color(0xFF333333),
    Color(0xFF111827): Color(0xFF000000),
    Color(0xFFF5F7FA): Color(0xFFFFFFFF),
    Color(0xFFFFFFFF): Color(0xFFFFFFFF),
    Color(0xFF000000): Color(0xFF000000),
  };

  static Color getHighContrast(Color color, {bool isDark = false}) {
    return highContrastMap[color] ?? color;
  }
}

class AppFontScaling {
  static const double minScale = 0.8;
  static const double maxScale = 2.0;

  static double clampScale(double scale) {
    return scale.clamp(minScale, maxScale);
  }

  static TextStyle scaleTextStyle(TextStyle style, double scale) {
    final clampedScale = clampScale(scale);
    return style.copyWith(
      fontSize: (style.fontSize ?? 14) * clampedScale,
    );
  }
}

class AppAccessibilityHelper {
  static bool isScreenReaderEnabled(BuildContext context) {
    return MediaQuery.of(context).disableAnimations ||
        MediaQuery.of(context).boldText ||
        MediaQuery.of(context).highContrast;
  }

  static bool isHighContrastEnabled(BuildContext context) {
    return MediaQuery.of(context).highContrast;
  }

  static bool isBoldTextEnabled(BuildContext context) {
    return MediaQuery.of(context).boldText;
  }

  static bool isReduceMotionEnabled(BuildContext context) {
    return MediaQuery.of(context).disableAnimations;
  }

  static bool isReduceTransparencyEnabled(BuildContext context) {
    return MediaQuery.of(context).disableAnimations;
  }

  static TextStyle getAccessibleTextStyle(
    BuildContext context,
    TextStyle baseStyle, {
    double scaleFactor = 1.0,
  }) {
    var style = baseStyle;

    if (isBoldTextEnabled(context)) {
      style = style.copyWith(fontWeight: FontWeight.w700);
    }

    if (isHighContrastEnabled(context)) {
      style = style.copyWith(
        color: AppHighContrastColors.getHighContrast(
          style.color ?? (Theme.of(context).brightness == Brightness.dark ? Colors.white : Colors.black),
          isDark: Theme.of(context).brightness == Brightness.dark,
        ),
      );
    }

    final textScale = MediaQuery.of(context).textScaler.scale(1.0) * scaleFactor;
    return AppFontScaling.scaleTextStyle(style, textScale);
  }
}

class AppSemanticRoute extends StatefulWidget {
  const AppSemanticRoute({
    super.key,
    required this.child,
    this.routeName,
    this.onRouteChanged,
  });

  final Widget child;
  final String? routeName;
  final VoidCallback? onRouteChanged;

  @override
  State<AppSemanticRoute> createState() => _AppSemanticRouteState();
}

class _AppSemanticRouteState extends State<AppSemanticRoute> {
  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    if (widget.routeName != null) {
      AppAnnouncer.announce(context, 'Navigated to ${widget.routeName}');
      widget.onRouteChanged?.call();
    }
  }

  @override
  Widget build(BuildContext context) {
    return widget.child;
  }
}