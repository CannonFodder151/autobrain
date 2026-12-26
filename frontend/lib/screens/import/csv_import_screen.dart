import 'package:file_picker/file_picker.dart';
import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../../core/auth_state.dart';
import '../../core/connectivity_service.dart';
import '../../core/download.dart';
import '../../core/models.dart';
import '../../services/ingestion_api.dart';
import '../../widgets/stale_hint.dart';

class PickedCsv {
  const PickedCsv({required this.name, required this.bytes});
  final String name;
  final List<int> bytes;
}

typedef CsvFilePicker = Future<PickedCsv?> Function();

class CsvImportScreen extends StatefulWidget {
  const CsvImportScreen({
    super.key,
    required this.vehicleId,
    this.initialKind = 'service',
    this.pickFile,
  });

  final String vehicleId;
  final String initialKind;
  final CsvFilePicker? pickFile;

  @override
  State<CsvImportScreen> createState() => _CsvImportScreenState();
}

class _CsvImportScreenState extends State<CsvImportScreen> {
  late String _kind;
  PickedCsv? _file;
  CsvImportPreview? _preview;
  CsvImportSummary? _summary;
  bool _previewing = false;
  bool _committing = false;
  String? _error;

  @override
  void initState() {
    super.initState();
    _kind = widget.initialKind == 'fuel' ? 'fuel' : 'service';
  }

  String get _defaultHeaders => _kind == 'fuel'
      ? 'fill_date,odometer_km,litres,price_per_litre,total_cost,is_full_tank,notes'
      : 'service_date,odometer_km,service_type,description,workshop,cost,currency,notes';

  String get _activeHeaders {
    final p = _preview;
    if (p != null) {
      if (p.headers.isNotEmpty) return p.headers.join(',');
      if (p.template != null && p.template!.trim().isNotEmpty) {
        return p.template!;
      }
    }
    return _defaultHeaders;
  }

  Future<PickedCsv?> _pickFromDevice() async {
    final result = await FilePicker.platform.pickFiles(
      type: FileType.custom,
      allowedExtensions: ['csv'],
      withData: true,
    );
    if (result == null || result.files.isEmpty) return null;
    final picked = result.files.single;
    List<int>? bytes = picked.bytes;
    if (bytes == null && picked.path != null) {
      bytes = await readLocalFile(picked.path!);
    }
    if (bytes == null) return null;
    return PickedCsv(name: picked.name, bytes: bytes);
  }

  void _setKind(String kind) {
    if (_kind == kind) return;
    setState(() {
      _kind = kind;
      _file = null;
      _preview = null;
      _summary = null;
      _error = null;
    });
  }

  Future<void> _chooseAndPreview() async {
    if (!ConnectivityService.instance.isOnline) {
      setState(
          () => _error = 'You are offline. Connect to preview a CSV file.');
      return;
    }
    final picker = widget.pickFile ?? _pickFromDevice;
    PickedCsv? picked;
    try {
      picked = await picker();
    } catch (e) {
      if (mounted) setState(() => _error = 'Could not open file picker: $e');
      return;
    }
    if (picked == null || !mounted) return;
    setState(() {
      _file = picked;
      _preview = null;
      _summary = null;
      _error = null;
    });
    await _previewFile();
  }

  Future<void> _previewFile() async {
    final file = _file;
    if (file == null) return;
    setState(() {
      _previewing = true;
      _summary = null;
      _error = null;
    });
    try {
      final api = context.read<AuthState>().api;
      final preview = await IngestionApi(api)
          .previewCsv(widget.vehicleId, _kind, file.bytes, file.name);
      if (!mounted) return;
      setState(() {
        _preview = preview;
        _previewing = false;
      });
    } catch (e) {
      if (!mounted) return;
      setState(() {
        _previewing = false;
        _error = 'Preview failed: $e';
      });
      ScaffoldMessenger.of(context)
          .showSnackBar(SnackBar(content: Text('Preview failed: $e')));
    }
  }

  Future<void> _commit() async {
    final file = _file;
    if (file == null) return;
    setState(() {
      _committing = true;
      _error = null;
    });
    try {
      final api = context.read<AuthState>().api;
      final summary = await IngestionApi(api)
          .commitCsv(widget.vehicleId, _kind, file.bytes, file.name);
      if (!mounted) return;
      setState(() {
        _summary = summary;
        _committing = false;
      });
      ScaffoldMessenger.of(context).showSnackBar(SnackBar(
        content: Text(
            'Import complete — ${summary.created} created, ${summary.skipped} skipped, ${summary.failed} failed'),
      ));
    } catch (e) {
      if (!mounted) return;
      setState(() {
        _committing = false;
        _error = 'Import failed: $e';
      });
      ScaffoldMessenger.of(context)
          .showSnackBar(SnackBar(content: Text('Import failed: $e')));
    }
  }

  void _reset() {
    setState(() {
      _file = null;
      _preview = null;
      _summary = null;
      _error = null;
    });
  }

  @override
  Widget build(BuildContext context) {
    final preview = _preview;
    final summary = _summary;
    return Scaffold(
      appBar: AppBar(title: const Text('Import CSV')),
      body: ListView(
        padding: const EdgeInsets.fromLTRB(16, 8, 16, 32),
        children: [
          StaleHint(
            isStale: _error != null,
            isOffline: !ConnectivityService.instance.isOnline,
          ),
          Card(
            child: Padding(
              padding: const EdgeInsets.all(12),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  Text('What are you importing?',
                      style: Theme.of(context)
                          .textTheme
                          .titleMedium
                          ?.copyWith(fontWeight: FontWeight.w700)),
                  const SizedBox(height: 10),
                  SegmentedButton<String>(
                    segments: const [
                      ButtonSegment(
                        value: 'service',
                        label: Text('Service'),
                        icon: Icon(Icons.build_outlined),
                      ),
                      ButtonSegment(
                        value: 'fuel',
                        label: Text('Fuel'),
                        icon: Icon(Icons.local_gas_station_outlined),
                      ),
                    ],
                    selected: {_kind},
                    onSelectionChanged: (s) => _setKind(s.first),
                  ),
                  const SizedBox(height: 12),
                  const Text('Expected CSV headers',
                      style: TextStyle(fontWeight: FontWeight.w600)),
                  const SizedBox(height: 4),
                  Container(
                    padding: const EdgeInsets.all(8),
                    decoration: BoxDecoration(
                      color: Theme.of(context)
                          .colorScheme
                          .surfaceContainerHighest
                          .withValues(alpha: 0.5),
                      borderRadius: BorderRadius.circular(6),
                    ),
                    child: SelectableText(
                      _activeHeaders,
                      style: const TextStyle(
                          fontFamily: 'monospace', fontSize: 12),
                    ),
                  ),
                  const SizedBox(height: 6),
                  Text(
                    'First row must be headers. Use YYYY-MM-DD dates and plain numbers (no currency symbols). '
                    'Invalid rows are listed with their row number before you confirm.',
                    style: Theme.of(context).textTheme.bodySmall,
                  ),
                ],
              ),
            ),
          ),
          const SizedBox(height: 12),
          FilledButton.icon(
            onPressed: (_previewing || _committing) ? null : _chooseAndPreview,
            icon: const Icon(Icons.file_open_outlined),
            label:
                Text(_file == null ? 'Choose CSV file' : 'Choose another file'),
          ),
          if (_file != null)
            Padding(
              padding: const EdgeInsets.only(top: 8),
              child: Row(
                children: [
                  const Icon(Icons.description_outlined, size: 18),
                  const SizedBox(width: 6),
                  Expanded(
                    child: Text(
                      _file!.name,
                      style: const TextStyle(fontWeight: FontWeight.w600),
                      overflow: TextOverflow.ellipsis,
                    ),
                  ),
                  Text('${_file!.bytes.length} bytes',
                      style: Theme.of(context).textTheme.bodySmall),
                ],
              ),
            ),
          if (_previewing) ...[
            const SizedBox(height: 12),
            const LinearProgressIndicator(),
            const SizedBox(height: 6),
            const Text('Parsing CSV…', textAlign: TextAlign.center),
          ],
          if (_error != null) ...[
            const SizedBox(height: 12),
            _ErrorPanel(
              message: _error!,
              onRetry: _file != null && !_previewing ? _previewFile : null,
            ),
          ],
          if (_file != null &&
              _preview == null &&
              !_previewing &&
              _error == null) ...[
            const SizedBox(height: 8),
            OutlinedButton.icon(
              onPressed: _previewFile,
              icon: const Icon(Icons.visibility_outlined),
              label: const Text('Preview file'),
            ),
          ],
          if (preview != null) ...[
            const SizedBox(height: 16),
            Text('Preview',
                style: Theme.of(context)
                    .textTheme
                    .titleMedium
                    ?.copyWith(fontWeight: FontWeight.w700)),
            const SizedBox(height: 8),
            Wrap(
              spacing: 8,
              runSpacing: 6,
              children: [
                _CountChip(
                    label: '${preview.rows.length} rows',
                    color: Colors.blueGrey),
                _CountChip(
                    label: '${preview.importableCount} ready',
                    color: Colors.green),
                if (preview.errorRowCount > 0)
                  _CountChip(
                      label: '${preview.errorRowCount} with errors',
                      color: Colors.red),
                if (preview.duplicateRowCount > 0)
                  _CountChip(
                      label: '${preview.duplicateRowCount} duplicate warnings',
                      color: Colors.orange),
              ],
            ),
            if (preview.errors.isNotEmpty) ...[
              const SizedBox(height: 8),
              _ErrorPanel(
                title: 'CSV errors',
                message: preview.errors.map((e) => e.toString()).join('\n'),
              ),
            ],
            const SizedBox(height: 8),
            if (preview.rows.isEmpty)
              const Padding(
                padding: EdgeInsets.symmetric(vertical: 12),
                child: Text('No data rows were found in this CSV.'),
              ),
            for (final row in preview.rows) _PreviewRowCard(row: row),
            const SizedBox(height: 8),
            if (preview.importableCount == 0 && preview.rows.isNotEmpty)
              const Padding(
                padding: EdgeInsets.only(bottom: 8),
                child: Text(
                  'No rows can be imported. Fix the errors in your CSV and preview again.',
                  style: TextStyle(color: Colors.red),
                ),
              ),
            FilledButton.icon(
              onPressed: (_committing ||
                      _previewing ||
                      preview.importableCount == 0 ||
                      summary != null)
                  ? null
                  : _commit,
              icon: _committing
                  ? const SizedBox(
                      width: 16,
                      height: 16,
                      child: CircularProgressIndicator(strokeWidth: 2))
                  : const Icon(Icons.check_circle_outline),
              label: Text(_committing
                  ? 'Importing…'
                  : 'Confirm import (${preview.importableCount})'),
            ),
          ],
          if (summary != null) ...[
            const SizedBox(height: 16),
            Card(
              child: Padding(
                padding: const EdgeInsets.all(12),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.stretch,
                  children: [
                    Text('Import summary',
                        style: Theme.of(context)
                            .textTheme
                            .titleMedium
                            ?.copyWith(fontWeight: FontWeight.w700)),
                    const SizedBox(height: 8),
                    Wrap(
                      spacing: 8,
                      runSpacing: 6,
                      children: [
                        _CountChip(
                            label: '${summary.created} created',
                            color: Colors.green),
                        _CountChip(
                            label: '${summary.skipped} skipped',
                            color: Colors.orange),
                        _CountChip(
                            label: '${summary.failed} failed',
                            color: Colors.red),
                      ],
                    ),
                    if (summary.errors.isNotEmpty) ...[
                      const SizedBox(height: 12),
                      const Text('Error details',
                          style: TextStyle(fontWeight: FontWeight.w600)),
                      const SizedBox(height: 4),
                      for (final err in summary.errors)
                        Padding(
                          padding: const EdgeInsets.symmetric(vertical: 2),
                          child: Row(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              const Icon(Icons.error_outline,
                                  color: Colors.red, size: 16),
                              const SizedBox(width: 6),
                              Expanded(
                                child: Text(
                                  err.toString(),
                                  style: const TextStyle(color: Colors.red),
                                ),
                              ),
                            ],
                          ),
                        ),
                    ],
                    if (summary.errors.isEmpty &&
                        summary.skipped > 0 &&
                        summary.failed == 0)
                      const Padding(
                        padding: EdgeInsets.only(top: 8),
                        child: Text(
                          'Duplicate rows were skipped. Import another file if you need to add more records.',
                        ),
                      ),
                    const SizedBox(height: 12),
                    if (summary.created > 0)
                      FilledButton(
                        onPressed: () => Navigator.pop(context, true),
                        child: const Text('Done'),
                      ),
                    const SizedBox(height: 8),
                    OutlinedButton(
                      onPressed: _committing ? null : _reset,
                      child: const Text('Import another file'),
                    ),
                  ],
                ),
              ),
            ),
          ],
        ],
      ),
    );
  }
}

class _CountChip extends StatelessWidget {
  const _CountChip({required this.label, required this.color});
  final String label;
  final Color color;

  @override
  Widget build(BuildContext context) {
    return Chip(
      label: Text(label,
          style: TextStyle(color: color, fontWeight: FontWeight.w600)),
      backgroundColor: color.withValues(alpha: 0.10),
      side: BorderSide(color: color.withValues(alpha: 0.35)),
      visualDensity: VisualDensity.compact,
    );
  }
}

class _ErrorPanel extends StatelessWidget {
  const _ErrorPanel({required this.message, this.title, this.onRetry});
  final String message;
  final String? title;
  final VoidCallback? onRetry;

  @override
  Widget build(BuildContext context) {
    final color = Theme.of(context).colorScheme.error;
    return Container(
      padding: const EdgeInsets.all(10),
      decoration: BoxDecoration(
        color: color.withValues(alpha: 0.08),
        borderRadius: BorderRadius.circular(8),
        border: Border.all(color: color.withValues(alpha: 0.4)),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Icon(Icons.error_outline, color: color, size: 18),
              const SizedBox(width: 6),
              Expanded(
                child: Text(
                  title == null ? message : '$title\n$message',
                  style: TextStyle(color: color),
                ),
              ),
            ],
          ),
          if (onRetry != null)
            Align(
              alignment: Alignment.centerRight,
              child: TextButton(onPressed: onRetry, child: const Text('Retry')),
            ),
        ],
      ),
    );
  }
}

class _PreviewRowCard extends StatelessWidget {
  const _PreviewRowCard({required this.row});
  final CsvImportRow row;

  @override
  Widget build(BuildContext context) {
    final hasErr = row.hasErrors;
    final hasDup = row.hasDuplicates;
    final (String status, Color color, IconData icon) = hasErr
        ? ('Row ${row.row} — error', Colors.red, Icons.error_outline)
        : hasDup
            ? (
                'Row ${row.row} — duplicate warning',
                Colors.orange,
                Icons.warning_amber_rounded
              )
            : (
                'Row ${row.row} — ready',
                Colors.green,
                Icons.check_circle_outline
              );
    return Card(
      margin: const EdgeInsets.only(bottom: 8),
      child: Padding(
        padding: const EdgeInsets.all(10),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(
              children: [
                Icon(icon, color: color, size: 18),
                const SizedBox(width: 6),
                Expanded(
                  child: Text(status,
                      style:
                          TextStyle(color: color, fontWeight: FontWeight.w700)),
                ),
              ],
            ),
            if (row.data.isNotEmpty) ...[
              const SizedBox(height: 6),
              Wrap(
                spacing: 10,
                runSpacing: 4,
                children: [
                  for (final e in row.data.entries)
                    Text(
                      '${e.key}: ${e.value ?? ''}',
                      style: Theme.of(context).textTheme.bodySmall,
                    ),
                ],
              ),
            ],
            for (final err in row.errors)
              Padding(
                padding: const EdgeInsets.only(top: 4),
                child: Row(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    const Icon(Icons.error_outline,
                        color: Colors.red, size: 14),
                    const SizedBox(width: 4),
                    Expanded(
                      child: Text(
                        err.row == null || err.row == row.row
                            ? err.message
                            : 'Row ${err.row}: ${err.message}',
                        style: const TextStyle(color: Colors.red),
                      ),
                    ),
                  ],
                ),
              ),
            for (final dup in row.duplicates)
              Padding(
                padding: const EdgeInsets.only(top: 4),
                child: Row(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    const Icon(Icons.warning_amber_rounded,
                        color: Colors.orange, size: 14),
                    const SizedBox(width: 4),
                    Expanded(
                      child: Text(
                        'Possible duplicate: ${dup.summary.isEmpty ? dup.id : dup.summary}'
                        '${dup.detailLine.isEmpty ? '' : ' (${dup.detailLine})'}',
                        style: const TextStyle(color: Colors.orange),
                      ),
                    ),
                  ],
                ),
              ),
          ],
        ),
      ),
    );
  }
}
