import 'package:file_picker/file_picker.dart';
import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../../core/api_client.dart';
import '../../core/auth_state.dart';
import '../../core/connectivity_service.dart';
import '../../core/download.dart';
import '../../core/models.dart';
import '../../widgets/stale_hint.dart';
import '../import/csv_import_screen.dart';
import 'receipt_review_screen.dart';

class ReceiptsScreen extends StatefulWidget {
  const ReceiptsScreen({super.key, required this.vehicleId});
  final String vehicleId;

  @override
  State<ReceiptsScreen> createState() => _ReceiptsScreenState();
}

class _ReceiptsScreenState extends State<ReceiptsScreen> {
  List<Receipt> _receipts = const [];
  bool _loading = true;
  bool _stale = false;

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    final api = context.read<AuthState>().api;
    final path = '/vehicles/${widget.vehicleId}/receipts';
    final q = <String, String>{};
    final cached = await api.getCachedDecoded(path, q);
    if (cached != null) {
      _receipts = (cached as List)
          .map((e) => Receipt.fromJson(e as Map<String, dynamic>))
          .toList();
      _stale = true;
      if (!mounted) return;
      setState(() => _loading = false);
    }
    if (!mounted) return;
    if (!ConnectivityService.instance.isOnline) return;
    try {
      final data = await api.get(path) as List;
      _receipts = data
          .map((e) => Receipt.fromJson(e as Map<String, dynamic>))
          .toList();
      _stale = false;
    } catch (_) {
      if (_receipts.isEmpty) _stale = true;
    }
    if (mounted) setState(() => _loading = false);
  }

  Future<void> _pickAndUpload() async {
    final result = await FilePicker.platform.pickFiles(
      type: FileType.custom,
      allowedExtensions: ['pdf', 'jpg', 'jpeg', 'png', 'webp'],
    );
    if (result == null || result.files.isEmpty) return;
    final picked = result.files.single;
    final filename = picked.name;
    final List<int> bytes;
    if (picked.bytes != null) {
      bytes = picked.bytes!;
    } else if (picked.path != null) {
      bytes = await readLocalFile(picked.path!);
    } else {
      return;
    }
    if (!mounted) return;
    final api = context.read<AuthState>().api;
    try {
      await api.upload(
        '/vehicles/${widget.vehicleId}/receipts',
        bytes,
        filename,
        mimeForFile(filename),
      );
      _load();
    } catch (e) {
      if (mounted) {
        ScaffoldMessenger.of(context)
            .showSnackBar(SnackBar(content: Text('Upload failed: $e')));
      }
    }
  }

  Future<void> _openReview(Receipt r) async {
    final result = await Navigator.of(context).push<Object?>(
      MaterialPageRoute(
        builder: (_) => ReceiptReviewScreen(
          vehicleId: widget.vehicleId,
          receiptId: r.id,
          receipt: r,
        ),
      ),
    );
    if (!mounted) return;
    if (result is String && result.isNotEmpty) {
      ScaffoldMessenger.of(context)
          .showSnackBar(SnackBar(content: Text(result)));
    }
    _load();
  }

  Future<void> _openImport() async {
    final imported = await Navigator.of(context).push<bool>(
      MaterialPageRoute(
        builder: (_) => CsvImportScreen(vehicleId: widget.vehicleId),
      ),
    );
    if (imported == true) {
      if (mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
            const SnackBar(content: Text('CSV import complete')));
      }
      _load();
    }
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(
        title: const Text('Receipts & parts scan'),
        actions: [
          IconButton(
            tooltip: 'Import CSV',
            onPressed: _openImport,
            icon: const Icon(Icons.upload_file_outlined),
          ),
        ],
      ),
      floatingActionButton: FloatingActionButton.extended(
        onPressed: _pickAndUpload,
        icon: const Icon(Icons.document_scanner),
        label: const Text('Scan receipt'),
      ),
      body: RefreshIndicator(
        onRefresh: _load,
        child: _loading && _receipts.isEmpty
            ? const Center(child: CircularProgressIndicator())
            : _receipts.isEmpty && _stale
                ? const Center(
                    child: Padding(
                      padding: EdgeInsets.all(24),
                      child: Text(
                        'Scan an invoice or parts receipt to auto-extract parts, labour, cost and warranty.',
                        textAlign: TextAlign.center,
                      ),
                    ),
                  )
                : ListView.builder(
                    padding: const EdgeInsets.only(bottom: 96),
                    itemCount: _receipts.length + 1,
                    itemBuilder: (context, i) {
                      if (i == 0) {
                        return StaleHint(
                          isStale: _stale,
                          isOffline: !ConnectivityService.instance.isOnline,
                        );
                      }
                      final r = _receipts[i - 1];
                      final statusColor = switch (r.ocrStatus) {
                        'done' => Colors.green,
                        'failed' => Colors.red,
                        'processing' => Colors.blue,
                        _ => Colors.amber,
                      };
                      final statusLabel = switch (r.ocrStatus) {
                        'done' => 'READY TO REVIEW',
                        'failed' => 'OCR FAILED — TAP TO REVIEW OR DELETE',
                        'processing' => 'PROCESSING — TAP FOR STATUS',
                        _ => 'PENDING — TAP FOR STATUS',
                      };
                      final title = r.vendor ?? r.originalName ?? 'Receipt';
                      return Card(
                        child: Semantics(
                          label: '$title, ${r.ocrStatus}, tap to review',
                          button: true,
                          child: ListTile(
                            leading: const Icon(Icons.receipt_long),
                            title: Text(title),
                            subtitle: Text(
                              statusLabel,
                              style: TextStyle(color: statusColor),
                            ),
                            trailing: r.total != null
                                ? Text('\$${r.total!.toStringAsFixed(2)}')
                                : const Icon(Icons.chevron_right),
                            onTap: () => _openReview(r),
                          ),
                        ),
                      );
                    },
                  ),
      ),
    );
  }
}
