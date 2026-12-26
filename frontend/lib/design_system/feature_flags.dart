import 'package:flutter/material.dart';
import 'package:flutter/foundation.dart';

abstract class FeatureFlag {
  const FeatureFlag();

  String get key;
  bool get defaultValue;
  String? get description;
  FeatureFlagCategory get category;
  FeatureFlagRollout get rollout;

  bool isEnabled(BuildContext context) {
    return FeatureFlags.of(context).isEnabled(this);
  }
}

enum FeatureFlagCategory {
  ui,
  experimental,
  beta,
  premium,
  internal,
  deprecated,
}

enum FeatureFlagRollout {
  off,
  percentage1,
  percentage5,
  percentage10,
  percentage25,
  percentage50,
  percentage75,
  percentage100,
  canary,
}

class FeatureFlags extends InheritedWidget {
  const FeatureFlags({
    super.key,
    required super.child,
    required this.flags,
    this.userId,
    this.userTier = UserTier.free,
    this.environment = Environment.production,
  });

  final Map<String, bool> flags;
  final String? userId;
  final UserTier userTier;
  final Environment environment;

  static FeatureFlags of(BuildContext context) {
    final FeatureFlags? result = context.dependOnInheritedWidgetOfExactType<FeatureFlags>();
    assert(result != null, 'No FeatureFlags found in context');
    return result!;
  }

  static FeatureFlags? maybeOf(BuildContext context) {
    return context.dependOnInheritedWidgetOfExactType<FeatureFlags>();
  }

  bool isEnabled(FeatureFlag flag) {
    final value = flags[flag.key];
    if (value != null) return value;
    return flag.defaultValue;
  }

  bool isEnabledByKey(String key, {bool defaultValue = false}) {
    return flags[key] ?? defaultValue;
  }

  @override
  bool updateShouldNotify(covariant FeatureFlags oldWidget) {
    return flags != oldWidget.flags ||
        userId != oldWidget.userId ||
        userTier != oldWidget.userTier ||
        environment != oldWidget.environment;
  }
}

enum UserTier {
  free,
  premium,
  pro,
  enterprise,
  internal,
}

enum Environment {
  development,
  staging,
  production,
}

class FeatureFlagConfig {
  const FeatureFlagConfig({
    required this.key,
    required this.defaultValue,
    this.description,
    this.category = FeatureFlagCategory.experimental,
    this.rollout = FeatureFlagRollout.off,
    this.minTier = UserTier.free,
    this.environments = const [],
    this.dependencies = const [],
    this.experiments = const [],
  });

  final String key;
  final bool defaultValue;
  final String? description;
  final FeatureFlagCategory category;
  final FeatureFlagRollout rollout;
  final UserTier minTier;
  final List<Environment> environments;
  final List<String> dependencies;
  final List<String> experiments;

  bool shouldEnableForUser({
    required UserTier userTier,
    required Environment environment,
    required String? userId,
    required Map<String, bool> experiments,
  }) {
    if (environments.isNotEmpty && !environments.contains(environment)) {
      return false;
    }

    if (userTier.index < minTier.index) {
      return false;
    }

    for (final dep in dependencies) {
      if (experiments[dep] != true) {
        return false;
      }
    }

    return true;
  }

  double getRolloutPercentage() {
    switch (rollout) {
      case FeatureFlagRollout.off:
        return 0.0;
      case FeatureFlagRollout.percentage1:
        return 0.01;
      case FeatureFlagRollout.percentage5:
        return 0.05;
      case FeatureFlagRollout.percentage10:
        return 0.10;
      case FeatureFlagRollout.percentage25:
        return 0.25;
      case FeatureFlagRollout.percentage50:
        return 0.50;
      case FeatureFlagRollout.percentage75:
        return 0.75;
      case FeatureFlagRollout.percentage100:
        return 1.0;
      case FeatureFlagRollout.canary:
        return 0.05;
    }
  }
}

class FeatureFlagsProvider extends StatefulWidget {
  const FeatureFlagsProvider({
    super.key,
    required this.child,
    required this.configs,
    this.userId,
    this.userTier = UserTier.free,
    this.environment = Environment.production,
    this.remoteConfig,
    this.onFlagsChanged,
  });

  final Widget child;
  final List<FeatureFlagConfig> configs;
  final String? userId;
  final UserTier userTier;
  final Environment environment;
  final Map<String, bool>? remoteConfig;
  final ValueChanged<Map<String, bool>>? onFlagsChanged;

  @override
  State<FeatureFlagsProvider> createState() => _FeatureFlagsProviderState();
}

class _FeatureFlagsProviderState extends State<FeatureFlagsProvider> {
  late Map<String, bool> _flags;

  @override
  void initState() {
    super.initState();
    _flags = _computeFlags();
  }

  @override
  void didUpdateWidget(covariant FeatureFlagsProvider oldWidget) {
    super.didUpdateWidget(oldWidget);
    final newFlags = _computeFlags();
    if (newFlags != _flags) {
      _flags = newFlags;
      widget.onFlagsChanged?.call(_flags);
    }
  }

  Map<String, bool> _computeFlags() {
    final result = <String, bool>{};
    final remoteConfig = widget.remoteConfig ?? {};
    final experiments = <String, bool>{};

    for (final config in widget.configs) {
      bool enabled = config.defaultValue;

      if (remoteConfig.containsKey(config.key)) {
        enabled = remoteConfig[config.key]!;
      } else if (config.shouldEnableForUser(
        userTier: widget.userTier,
        environment: widget.environment,
        userId: widget.userId,
        experiments: experiments,
      )) {
        final percentage = config.getRolloutPercentage();
        if (percentage > 0) {
          if (widget.userId != null) {
            enabled = _hashUserId(widget.userId!, config.key) < percentage;
          } else {
            enabled = _randomHash(config.key) < percentage;
          }
        }
      }

      result[config.key] = enabled;
      experiments[config.key] = enabled;
    }

    return result;
  }

  double _hashUserId(String userId, String flagKey) {
    final combined = '$userId:$flagKey';
    int hash = 0;
    for (int i = 0; i < combined.length; i++) {
      hash = (hash * 31 + combined.codeUnitAt(i)) & 0xFFFFFFFF;
    }
    return (hash & 0xFFFFFFFF) / 0xFFFFFFFF;
  }

  double _randomHash(String flagKey) {
    int hash = 0;
    for (int i = 0; i < flagKey.length; i++) {
      hash = (hash * 31 + flagKey.codeUnitAt(i)) & 0xFFFFFFFF;
    }
    return (hash & 0xFFFFFFFF) / 0xFFFFFFFF;
  }

  @override
  Widget build(BuildContext context) {
    return FeatureFlags(
      flags: _flags,
      userId: widget.userId,
      userTier: widget.userTier,
      environment: widget.environment,
      child: widget.child,
    );
  }
}

class FeatureFlagGate extends StatelessWidget {
  const FeatureFlagGate({
    super.key,
    required this.flag,
    required this.child,
    this.fallback,
    this.showWhenDisabled = false,
  });

  final FeatureFlag flag;
  final Widget child;
  final Widget? fallback;
  final bool showWhenDisabled;

  @override
  Widget build(BuildContext context) {
    final flags = FeatureFlags.maybeOf(context);
    final isEnabled = flags?.isEnabled(flag) ?? flag.defaultValue;

    if (isEnabled || showWhenDisabled) {
      return child;
    }

    return fallback ?? const SizedBox.shrink();
  }
}

class FeatureFlagValue<T> extends StatelessWidget {
  const FeatureFlagValue({
    super.key,
    required this.flag,
    required this.ifEnabled,
    required this.ifDisabled,
  });

  final FeatureFlag flag;
  final T ifEnabled;
  final T ifDisabled;

  @override
  Widget build(BuildContext context) {
    final flags = FeatureFlags.maybeOf(context);
    final isEnabled = flags?.isEnabled(flag) ?? flag.defaultValue;
    return isEnabled ? ifEnabled : ifDisabled;
  }
}

extension FeatureFlagExtension on FeatureFlag {
  bool evaluate(BuildContext context) {
    return isEnabled(context);
  }

  Widget gate({
    required Widget child,
    Widget? fallback,
    bool showWhenDisabled = false,
  }) {
    return FeatureFlagGate(
      flag: this,
      child: child,
      fallback: fallback,
      showWhenDisabled: showWhenDisabled,
    );
  }

  T value<T>({
    required T ifEnabled,
    required T ifDisabled,
  }) {
    return ifEnabled; // Will be evaluated at build time
  }
}

class DebugFeatureFlags extends StatelessWidget {
  const DebugFeatureFlags({
    super.key,
    required this.child,
  });

  final Widget child;

  @override
  Widget build(BuildContext context) {
    if (!kDebugMode) return child;

    return FeatureFlagsDebugWrapper(child: child);
  }
}

class FeatureFlagsDebugWrapper extends StatefulWidget {
  const FeatureFlagsDebugWrapper({
    super.key,
    required this.child,
  });

  final Widget child;

  @override
  State<FeatureFlagsDebugWrapper> createState() => _FeatureFlagsDebugWrapperState();
}

class _FeatureFlagsDebugWrapperState extends State<FeatureFlagsDebugWrapper> {
  bool _showDebug = false;

  @override
  Widget build(BuildContext context) {
    return Stack(
      children: [
        widget.child,
        if (_showDebug)
          Positioned(
            right: 16,
            bottom: 16,
            child: Material(
              elevation: 8,
              borderRadius: BorderRadius.circular(12),
              child: Container(
                constraints: const BoxConstraints(maxWidth: 300, maxHeight: 400),
                padding: const EdgeInsets.all(16),
                decoration: BoxDecoration(
                  color: Theme.of(context).colorScheme.surface,
                  borderRadius: BorderRadius.circular(12),
                  border: Border.all(color: Theme.of(context).colorScheme.outline),
                ),
                child: _FeatureFlagsDebugPanel(onClose: () => setState(() => _showDebug = false)),
              ),
            ),
          ),
        Positioned(
          right: 16,
          bottom: 16,
          child: FloatingActionButton.small(
            onPressed: () => setState(() => _showDebug = !_showDebug),
            child: Icon(_showDebug ? Icons.close : Icons.bug_report),
          ),
        ),
      ],
    );
  }
}

class _FeatureFlagsDebugPanel extends StatelessWidget {
  const _FeatureFlagsDebugPanel({required this.onClose});

  final VoidCallback onClose;

  @override
  Widget build(BuildContext context) {
    final flags = FeatureFlags.of(context);

    return Column(
      mainAxisSize: MainAxisSize.min,
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Row(
          mainAxisAlignment: MainAxisAlignment.spaceBetween,
          children: [
            const Text('Feature Flags', style: TextStyle(fontWeight: FontWeight.bold, fontSize: 16)),
            IconButton(onPressed: onClose, icon: const Icon(Icons.close), padding: EdgeInsets.zero),
          ],
        ),
        const Divider(),
        Flexible(
          child: ListView(
            shrinkWrap: true,
            children: flags.flags.entries.map((entry) {
              return ListTile(
                dense: true,
                title: Text(entry.key, style: const TextStyle(fontFamily: 'monospace', fontSize: 12)),
                trailing: Switch(
                  value: entry.value,
                  onChanged: (value) {
                    // In debug mode, we could allow toggling
                    // For now, just show the state
                  },
                ),
              );
            }).toList(),
          ),
        ),
      ],
    );
  }
}

class FeatureFlagBuilder extends StatelessWidget {
  const FeatureFlagBuilder({
    super.key,
    required this.builder,
  });

  final Widget Function(BuildContext, Map<String, bool>) builder;

  @override
  Widget build(BuildContext context) {
    final flags = FeatureFlags.of(context);
    return builder(context, flags.flags);
  }
}