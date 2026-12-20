import 'dart:async';
import 'dart:math' as math;

import 'package:fl_chart/fl_chart.dart';
import 'package:flutter/material.dart';

import '../../services/dongle/dongle_settings.dart';
import '../../services/obd/obd_live.dart';
import '../../services/obd/obd_live_controller.dart';

String _durationLabel(Duration? d) {
  if (d == null) return '0s';
  final s = d.inSeconds;
  if (s < 60) return '${s}s';
  return '${s ~/ 60}m ${s % 60}s';
}

/// AUT-422 mobile live OBD dashboard: live gauges/graph, freeze frame,
/// readiness monitors, Mode 6, session recording and CSV/KML share.
class ObdLiveScreen extends StatefulWidget {
  const ObdLiveScreen({
    super.key,
    required this.vehicleId,
    this.controller,
    this.autoStart = true,
  });

  final String vehicleId;
  final ObdLiveController? controller;
  final bool autoStart;

  @override
  State<ObdLiveScreen> createState() => _ObdLiveScreenState();
}

class _ObdLiveScreenState extends State<ObdLiveScreen> {
  ObdLiveController? _controller;
  bool _ownsController = false;
  ObdPid _graphPid = ObdPid.rpm;

  @override
  void initState() {
    super.initState();
    final injected = widget.controller;
    if (injected != null) {
      _controller = injected;
      _afterReady(injected);
    } else {
      _ownsController = true;
      unawaited(_initOwned());
    }
  }

  Future<void> _initOwned() async {
    String? bleId;
    try {
      bleId = await DongleSettings.loadBleId();
    } catch (_) {
      bleId = null;
    }
    if (!mounted) return;
    final c = ObdLiveController(vehicleId: widget.vehicleId, bleId: bleId);
    setState(() => _controller = c);
    _afterReady(c);
  }

  void _afterReady(ObdLiveController c) {
    unawaited(c.loadConfig());
    if (widget.autoStart) c.startLive();
    unawaited(c.refreshDiagnostics());
  }

  @override
  void dispose() {
    if (_ownsController) _controller?.dispose();
    super.dispose();
  }

  Future<void> _openCustomize(ObdLiveController c) async {
    await showModalBottomSheet<void>(
      context: context,
      showDragHandle: true,
      builder: (ctx) => ListenableBuilder(
        listenable: c,
        builder: (ctx, _) => SafeArea(
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              Padding(
                padding: const EdgeInsets.fromLTRB(16, 0, 16, 8),
                child: Row(
                  children: [
                    Text('Dashboard widgets',
                        style: Theme.of(ctx).textTheme.titleMedium),
                    const Spacer(),
                    TextButton(
                      onPressed: () => Navigator.of(ctx).pop(),
                      child: const Text('Done'),
                    ),
                  ],
                ),
              ),
              Flexible(
                child: ListView(
                  shrinkWrap: true,
                  children: [
                    for (final pid in ObdPid.values)
                      CheckboxListTile(
                        key: Key('metric-${pid.key}'),
                        title: Text(pid.label),
                        subtitle: Text(pid.unit),
                        value: c.config.contains(pid),
                        onChanged: (_) => c.toggleMetric(pid),
                      ),
                  ],
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final c = _controller;
    return Scaffold(
      appBar: AppBar(
        title: const Text('Live data'),
        actions: [
          if (c != null) ...[
            IconButton(
              tooltip: 'Refresh diagnostics',
              icon: const Icon(Icons.refresh),
              onPressed:
                  c.loadingDiagnostics ? null : () => c.refreshDiagnostics(),
            ),
            IconButton(
              tooltip: 'Customize dashboard',
              icon: const Icon(Icons.tune),
              onPressed: () => _openCustomize(c),
            ),
          ],
        ],
      ),
      body: c == null
          ? const Center(child: CircularProgressIndicator())
          : ListenableBuilder(
              listenable: c,
              builder: (context, _) => DefaultTabController(
                length: 4,
                child: Column(
                  children: [
                    const TabBar(
                      isScrollable: true,
                      tabs: [
                        Tab(text: 'Live'),
                        Tab(text: 'Freeze'),
                        Tab(text: 'Readiness'),
                        Tab(text: 'Mode 6'),
                      ],
                    ),
                    Expanded(
                      child: TabBarView(
                        children: [
                          _LiveTab(
                            controller: c,
                            graphPid: _graphPid,
                            onGraphPid: (p) => setState(() => _graphPid = p),
                          ),
                          _FreezeTab(controller: c),
                          _ReadinessTab(controller: c),
                          _Mode6Tab(controller: c),
                        ],
                      ),
                    ),
                  ],
                ),
              ),
            ),
    );
  }
}

class _LiveTab extends StatelessWidget {
  const _LiveTab({
    required this.controller,
    required this.graphPid,
    required this.onGraphPid,
  });

  final ObdLiveController controller;
  final ObdPid graphPid;
  final ValueChanged<ObdPid> onGraphPid;

  @override
  Widget build(BuildContext context) {
    final c = controller;
    final latest = c.latest;
    final selected =
        c.config.contains(graphPid) ? graphPid : c.config.metrics.first;
    return ListView(
      padding: const EdgeInsets.all(16),
      children: [
        Card(
          child: Padding(
            padding: const EdgeInsets.all(12),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Row(
                  children: [
                    Icon(
                      c.streaming
                          ? Icons.bluetooth_connected
                          : Icons.bluetooth_disabled,
                      color: c.streaming
                          ? Colors.green
                          : Theme.of(context).colorScheme.outline,
                    ),
                    const SizedBox(width: 8),
                    Expanded(
                      child: Text(
                        c.streaming
                            ? 'Live stream connected'
                            : 'Live stream stopped',
                        style: Theme.of(context).textTheme.titleMedium,
                      ),
                    ),
                    FilledButton.tonalIcon(
                      key: const Key('live-toggle'),
                      onPressed: () =>
                          c.streaming ? unawaited(c.stopLive()) : c.startLive(),
                      icon: Icon(c.streaming ? Icons.stop : Icons.play_arrow),
                      label: Text(c.streaming ? 'Stop' : 'Start'),
                    ),
                  ],
                ),
                const SizedBox(height: 6),
                Text(
                  c.bleId == null
                      ? 'No adaptor paired. Pair one in the OBD tab first.'
                      : 'Adaptor: ${c.bleId}',
                  style: Theme.of(context).textTheme.bodySmall,
                ),
                if (latest != null) ...[
                  const SizedBox(height: 4),
                  Text(
                    'Last sample: ${formatSampleCount(c.history.length)}'
                    '${c.malformedCount > 0 ? ' · ${c.malformedCount} invalid' : ''}',
                    style: Theme.of(context).textTheme.bodySmall,
                  ),
                ],
                if (c.error != null) ...[
                  const SizedBox(height: 8),
                  Text(c.error!,
                      style: TextStyle(
                          color: Theme.of(context).colorScheme.error)),
                ],
              ],
            ),
          ),
        ),
        const SizedBox(height: 8),
        Card(
          child: Padding(
            padding: const EdgeInsets.all(12),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Row(
                  children: [
                    Expanded(
                      child: Text(
                        c.recording
                            ? 'Recording · ${formatSampleCount(c.recorder.sampleCount)} · ${_durationLabel(c.duration)}'
                            : c.hasRecording
                                ? 'Recorded ${formatSampleCount(c.recorder.sampleCount)} · ${_durationLabel(c.duration)}'
                                : 'No recording yet',
                        style: Theme.of(context).textTheme.titleSmall,
                      ),
                    ),
                    FilledButton.tonalIcon(
                      key: const Key('record-toggle'),
                      onPressed: () =>
                          c.recording ? c.stopRecording() : c.startRecording(),
                      icon: Icon(
                          c.recording ? Icons.stop : Icons.fiber_manual_record),
                      label: Text(c.recording ? 'Stop' : 'Record'),
                    ),
                  ],
                ),
                SwitchListTile.adaptive(
                  key: const Key('gps-opt-in'),
                  contentPadding: EdgeInsets.zero,
                  dense: true,
                  title: const Text('Record GPS location'),
                  subtitle: const Text(
                      'Off by default. When enabled, precise GPS coordinates are attached to this recording.'),
                  value: c.recordLocation,
                  onChanged: c.setRecordLocation,
                ),
                if (c.recording && c.recordLocation)
                  Padding(
                    padding: const EdgeInsets.only(bottom: 6),
                    child: Row(
                      key: const Key('gps-recording-indicator'),
                      children: [
                        Icon(Icons.location_on,
                            size: 16,
                            color: Theme.of(context).colorScheme.primary),
                        const SizedBox(width: 4),
                        Text(
                          c.latitude == null
                              ? 'GPS recording · waiting for fix'
                              : 'GPS recording active',
                          style: Theme.of(context).textTheme.bodySmall,
                        ),
                      ],
                    ),
                  ),
                const SizedBox(height: 8),
                Wrap(
                  spacing: 8,
                  runSpacing: 4,
                  children: [
                    OutlinedButton.icon(
                      key: const Key('export-csv'),
                      onPressed:
                          c.hasRecording ? () => c.shareRecording('csv') : null,
                      icon: const Icon(Icons.table_chart),
                      label: const Text('CSV'),
                    ),
                    OutlinedButton.icon(
                      key: const Key('export-kml'),
                      onPressed:
                          c.hasRecording ? () => c.shareRecording('kml') : null,
                      icon: const Icon(Icons.map),
                      label: const Text('KML'),
                    ),
                  ],
                ),
                SwitchListTile.adaptive(
                  key: const Key('export-location-toggle'),
                  contentPadding: EdgeInsets.zero,
                  dense: true,
                  title: const Text('Include GPS in export'),
                  subtitle: const Text(
                      'Off exports CSV/KML without coordinates.'),
                  value: c.exportLocation,
                  onChanged: c.setExportLocation,
                ),
                if (c.exportStatus != null) ...[
                  const SizedBox(height: 6),
                  Text(c.exportStatus!,
                      style: Theme.of(context).textTheme.bodySmall),
                ],
              ],
            ),
          ),
        ),
        const SizedBox(height: 12),
        Row(
          children: [
            Text('Dashboard', style: Theme.of(context).textTheme.titleMedium),
            const Spacer(),
            TextButton.icon(
              onPressed: () => _openCustomizeFromContext(context),
              icon: const Icon(Icons.tune),
              label: const Text('Customize'),
            ),
          ],
        ),
        const SizedBox(height: 4),
        Wrap(
          spacing: 12,
          runSpacing: 12,
          children: [
            for (final pid in c.config.metrics)
              ObdGaugeCard(
                key: Key('gauge-${pid.key}'),
                metric: pid,
                value: latest == null ? null : pid.valueOf(latest),
              ),
          ],
        ),
        const SizedBox(height: 16),
        Card(
          child: Padding(
            padding: const EdgeInsets.all(12),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Row(
                  children: [
                    Expanded(
                      child: Text('Real-time graph',
                          style: Theme.of(context).textTheme.titleMedium),
                    ),
                    DropdownButton<ObdPid>(
                      key: const Key('graph-pid'),
                      value: selected,
                      items: [
                        for (final pid in c.config.metrics)
                          DropdownMenuItem(
                            value: pid,
                            child: Text(pid.label),
                          ),
                      ],
                      onChanged: (p) {
                        if (p != null) onGraphPid(p);
                      },
                    ),
                  ],
                ),
                const SizedBox(height: 8),
                if (c.history.isEmpty)
                  const SizedBox(
                    height: 140,
                    child: Center(
                      child: Text('Waiting for live samples…'),
                    ),
                  )
                else
                  ObdLiveGraph(
                    key: const Key('live-graph'),
                    metric: selected,
                    samples: c.history,
                  ),
              ],
            ),
          ),
        ),
      ],
    );
  }

  void _openCustomizeFromContext(BuildContext context) {
    final state = context.findAncestorStateOfType<_ObdLiveScreenState>();
    if (state != null && state._controller != null) {
      unawaited(state._openCustomize(state._controller!));
    }
  }
}

/// Configurable gauge card for one PID.
class ObdGaugeCard extends StatelessWidget {
  const ObdGaugeCard({super.key, required this.metric, required this.value});

  final ObdPid metric;
  final double? value;

  @override
  Widget build(BuildContext context) {
    final v = value;
    final fraction = v == null ? 0.0 : metric.fraction(v);
    final scheme = Theme.of(context).colorScheme;
    final display = v == null ? '--' : metric.display(v);
    return Semantics(
      label: v == null
          ? '${metric.label} no data'
          : '${metric.label} $display ${metric.unit}',
      child: SizedBox(
        width: 136,
        child: Card(
          child: Padding(
            padding: const EdgeInsets.symmetric(vertical: 12, horizontal: 8),
            child: Column(
              children: [
                Stack(
                  alignment: Alignment.center,
                  children: [
                    SizedBox(
                      width: 72,
                      height: 72,
                      child: CircularProgressIndicator(
                        value: fraction,
                        strokeWidth: 8,
                        backgroundColor: scheme.surfaceContainerHighest,
                      ),
                    ),
                    Text(
                      display,
                      style: Theme.of(context).textTheme.titleMedium,
                    ),
                  ],
                ),
                const SizedBox(height: 8),
                Text(metric.label,
                    style: Theme.of(context).textTheme.labelMedium),
                Text(metric.unit, style: Theme.of(context).textTheme.bodySmall),
              ],
            ),
          ),
        ),
      ),
    );
  }
}

/// Real-time line graph for one PID over the rolling history window.
class ObdLiveGraph extends StatelessWidget {
  const ObdLiveGraph({
    super.key,
    required this.metric,
    required this.samples,
  });

  final ObdPid metric;
  final List<LivePidSample> samples;

  @override
  Widget build(BuildContext context) {
    if (samples.isEmpty) {
      return const SizedBox(height: 140);
    }
    final first = samples.first.timestamp.millisecondsSinceEpoch;
    final spots = <FlSpot>[];
    var minY = double.infinity;
    var maxY = double.negativeInfinity;
    for (final s in samples) {
      final y = metric.valueOf(s);
      minY = math.min(minY, y);
      maxY = math.max(maxY, y);
      spots.add(FlSpot(
        (s.timestamp.millisecondsSinceEpoch - first) / 1000.0,
        y,
      ));
    }
    final lastX = spots.last.x;
    final maxX = lastX <= 0 ? 1.0 : lastX;
    if (minY == maxY) {
      minY -= 1;
      maxY += 1;
    } else {
      final pad = (maxY - minY) * 0.1;
      minY -= pad;
      maxY += pad;
    }
    final color = Theme.of(context).colorScheme.primary;
    return SizedBox(
      height: 180,
      child: LineChart(
        LineChartData(
          minX: 0,
          maxX: maxX,
          minY: minY,
          maxY: maxY,
          gridData: const FlGridData(show: true, drawVerticalLine: false),
          borderData: FlBorderData(show: false),
          titlesData: FlTitlesData(
            topTitles:
                const AxisTitles(sideTitles: SideTitles(showTitles: false)),
            rightTitles:
                const AxisTitles(sideTitles: SideTitles(showTitles: false)),
            bottomTitles: AxisTitles(
              sideTitles: SideTitles(
                showTitles: true,
                reservedSize: 22,
                getTitlesWidget: (value, meta) => Text(
                  '${value.toStringAsFixed(0)}s',
                  style: const TextStyle(fontSize: 10),
                ),
              ),
            ),
            leftTitles: AxisTitles(
              sideTitles: SideTitles(
                showTitles: true,
                reservedSize: 42,
                getTitlesWidget: (value, meta) => Text(
                  value.toStringAsFixed(0),
                  style: const TextStyle(fontSize: 10),
                ),
              ),
            ),
          ),
          lineBarsData: [
            LineChartBarData(
              spots: spots,
              color: color,
              barWidth: 2,
              dotData: const FlDotData(show: false),
              belowBarData: BarAreaData(
                show: true,
                color: color.withValues(alpha: 0.12),
              ),
            ),
          ],
        ),
      ),
    );
  }
}

class _DiagScaffold extends StatelessWidget {
  const _DiagScaffold({required this.controller, required this.child});

  final ObdLiveController controller;
  final Widget child;

  @override
  Widget build(BuildContext context) {
    if (controller.loadingDiagnostics && controller.diagnostics == null) {
      return const Center(child: CircularProgressIndicator());
    }
    return Column(
      children: [
        if (controller.diagnosticsError != null)
          Padding(
            padding: const EdgeInsets.all(12),
            child: Card(
              color: Theme.of(context).colorScheme.errorContainer,
              child: ListTile(
                leading: const Icon(Icons.error_outline),
                title: Text(controller.diagnosticsError!),
                trailing: TextButton(
                  onPressed: controller.refreshDiagnostics,
                  child: const Text('Retry'),
                ),
              ),
            ),
          ),
        Expanded(child: child),
      ],
    );
  }
}

class _FreezeTab extends StatelessWidget {
  const _FreezeTab({required this.controller});
  final ObdLiveController controller;

  @override
  Widget build(BuildContext context) {
    final freeze = controller.diagnostics?.freeze;
    return _DiagScaffold(
      controller: controller,
      child: RefreshIndicator(
        onRefresh: controller.refreshDiagnostics,
        child: ListView(
          padding: const EdgeInsets.all(16),
          physics: const AlwaysScrollableScrollPhysics(),
          children: [
            if (freeze == null || !freeze.valid)
              const _EmptyBlock(
                icon: Icons.ac_unit,
                title: 'No freeze frame stored',
                subtitle:
                    'A freeze frame is captured when the ECU stores an emissions-related fault. Tap refresh after connecting.',
              )
            else ...[
              Card(
                child: ListTile(
                  leading: const Icon(Icons.warning_amber),
                  title: Text(freeze.dtc.isEmpty ? 'Freeze frame' : freeze.dtc),
                  subtitle: const Text(
                      'Fault code captured at the time of the fault'),
                ),
              ),
              const SizedBox(height: 8),
              Card(
                child: Padding(
                  padding: const EdgeInsets.all(12),
                  child: Column(
                    children: [
                      for (final pid in ObdPid.values)
                        _MetricRow(
                          label: pid.label,
                          value: pid.display(freeze.valueOf(pid)),
                          unit: pid.unit,
                        ),
                    ],
                  ),
                ),
              ),
            ],
          ],
        ),
      ),
    );
  }
}

class _ReadinessTab extends StatelessWidget {
  const _ReadinessTab({required this.controller});
  final ObdLiveController controller;

  @override
  Widget build(BuildContext context) {
    final r = controller.diagnostics?.readiness;
    return _DiagScaffold(
      controller: controller,
      child: RefreshIndicator(
        onRefresh: controller.refreshDiagnostics,
        child: ListView(
          padding: const EdgeInsets.all(16),
          physics: const AlwaysScrollableScrollPhysics(),
          children: [
            if (r == null)
              const _EmptyBlock(
                icon: Icons.fact_check_outlined,
                title: 'No readiness data',
                subtitle:
                    'Readiness monitors (Mode 01 PID 01) show whether the car is ready for an emissions/smog check. Tap refresh after connecting.',
              )
            else ...[
              Card(
                child: Padding(
                  padding: const EdgeInsets.all(12),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Row(
                        children: [
                          Icon(
                            r.smogReady ? Icons.verified : Icons.warning_amber,
                            color: r.smogReady ? Colors.green : Colors.orange,
                          ),
                          const SizedBox(width: 8),
                          Expanded(
                            child: Text(
                              r.smogReady ? 'Smog ready' : 'Not smog ready',
                              style: Theme.of(context).textTheme.titleMedium,
                            ),
                          ),
                        ],
                      ),
                      const SizedBox(height: 8),
                      Wrap(
                        spacing: 8,
                        runSpacing: 4,
                        children: [
                          Chip(
                            avatar: Icon(
                              r.mil
                                  ? Icons.error_outline
                                  : Icons.check_circle_outline,
                              size: 18,
                            ),
                            label: Text(r.mil ? 'MIL ON' : 'MIL OFF'),
                          ),
                          Chip(label: Text('Stored codes: ${r.dtcCount}')),
                          Chip(
                            label: Text(
                                'Monitors incomplete: ${r.incompleteCount}'),
                          ),
                        ],
                      ),
                    ],
                  ),
                ),
              ),
              const SizedBox(height: 8),
              _MonitorGroup(
                title: 'Continuous monitors',
                monitors: r.continuous,
                labels: ReadinessMonitors.continuousLabels,
              ),
              const SizedBox(height: 8),
              _MonitorGroup(
                title: 'Non-continuous monitors',
                monitors: r.nonContinuous,
                labels: ReadinessMonitors.nonContinuousLabels,
              ),
            ],
          ],
        ),
      ),
    );
  }
}

class _MonitorGroup extends StatelessWidget {
  const _MonitorGroup({
    required this.title,
    required this.monitors,
    required this.labels,
  });

  final String title;
  final Map<String, String> monitors;
  final Map<String, String> labels;

  @override
  Widget build(BuildContext context) {
    final keys = <String>[
      ...labels.keys.where(monitors.containsKey),
      ...monitors.keys.where((k) => !labels.containsKey(k)),
    ];
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(12),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(title, style: Theme.of(context).textTheme.titleSmall),
            const SizedBox(height: 4),
            if (keys.isEmpty)
              const Text('Not reported by this vehicle.')
            else
              for (final k in keys)
                Padding(
                  padding: const EdgeInsets.symmetric(vertical: 4),
                  child: Row(
                    children: [
                      Expanded(child: Text(labels[k] ?? k)),
                      _MonitorBadge(status: monitors[k] ?? 'unsupported'),
                    ],
                  ),
                ),
          ],
        ),
      ),
    );
  }
}

class _MonitorBadge extends StatelessWidget {
  const _MonitorBadge({required this.status});
  final String status;

  @override
  Widget build(BuildContext context) {
    final (label, color) = switch (status) {
      'complete' => ('Complete', Colors.green),
      'incomplete' => ('Incomplete', Colors.orange),
      _ => ('Unsupported', Colors.grey),
    };
    return Chip(
      label: Text(label, style: const TextStyle(fontSize: 11)),
      backgroundColor: color.withValues(alpha: 0.15),
      side: BorderSide(color: color.withValues(alpha: 0.4)),
      visualDensity: VisualDensity.compact,
    );
  }
}

class _Mode6Tab extends StatelessWidget {
  const _Mode6Tab({required this.controller});
  final ObdLiveController controller;

  @override
  Widget build(BuildContext context) {
    final tests = controller.diagnostics?.mode6 ?? const <Mode6Test>[];
    return _DiagScaffold(
      controller: controller,
      child: RefreshIndicator(
        onRefresh: controller.refreshDiagnostics,
        child: ListView(
          padding: const EdgeInsets.all(16),
          physics: const AlwaysScrollableScrollPhysics(),
          children: [
            if (tests.isEmpty)
              const _EmptyBlock(
                icon: Icons.science_outlined,
                title: 'No Mode 6 test results',
                subtitle:
                    'Mode 6 on-board monitoring results are only reported by some ECUs. Tap refresh after connecting.',
              )
            else
              for (final t in tests)
                Card(
                  child: ListTile(
                    leading: CircleAvatar(
                      child:
                          Text(t.midHex, style: const TextStyle(fontSize: 12)),
                    ),
                    title: Text('MID ${t.midHex} · TID ${t.tidHex}'),
                    subtitle: Text(
                      'Value ${t.value}'
                      '${t.raw.isEmpty ? '' : ' · Raw ${t.raw}'}',
                    ),
                  ),
                ),
          ],
        ),
      ),
    );
  }
}

class _MetricRow extends StatelessWidget {
  const _MetricRow({
    required this.label,
    required this.value,
    required this.unit,
  });
  final String label, value, unit;

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 4),
      child: Row(
        children: [
          Expanded(child: Text(label)),
          Text('$value $unit',
              style: const TextStyle(fontWeight: FontWeight.w600)),
        ],
      ),
    );
  }
}

class _EmptyBlock extends StatelessWidget {
  const _EmptyBlock({
    required this.icon,
    required this.title,
    required this.subtitle,
  });

  final IconData icon;
  final String title, subtitle;

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 48, horizontal: 16),
      child: Column(
        children: [
          Icon(icon, size: 48, color: Theme.of(context).colorScheme.outline),
          const SizedBox(height: 12),
          Text(title, style: Theme.of(context).textTheme.titleMedium),
          const SizedBox(height: 6),
          Text(
            subtitle,
            textAlign: TextAlign.center,
            style: Theme.of(context).textTheme.bodySmall,
          ),
        ],
      ),
    );
  }
}
