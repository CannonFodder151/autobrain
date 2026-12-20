import 'package:flutter/material.dart';
import 'package:provider/provider.dart';

import '../../core/auth_state.dart';
import '../../core/connectivity_service.dart';
import '../../core/models.dart';
import '../../services/ingestion_api.dart';
import '../../widgets/stale_hint.dart';

enum _ApplyTarget { service, fuel }

class _ItemDraft {
  _ItemDraft({
    this.id,
    required this.kind,
    required String name,
    required int quantity,
    required double unitCost,
    int? warrantyMonths,
  })  : name = TextEditingController(text: name),
        qty = TextEditingController(text: '$quantity'),
        cost = TextEditingController(text: _numText(unitCost)),
        warranty = TextEditingController(
            text: warrantyMonths == null ? '' : '$warrantyMonths');

  final String? id;
  String kind;
  final TextEditingController name;
  final TextEditingController qty;
  final TextEditingController cost;
  final TextEditingController warranty;

  static String _numText(double v) =>
      v == v.roundToDouble() ? v.toStringAsFixed(0) : v.toString();

  void dispose() {
    name.dispose();
    qty.dispose();
    cost.dispose();
    warranty.dispose();
  }
}

class ReceiptReviewScreen extends StatefulWidget {
  const ReceiptReviewScreen({
    super.key,
    required this.vehicleId,
    required this.receiptId,
    this.receipt,
  });

  final String vehicleId;
  final String receiptId;
  final Receipt? receipt;

  @override
  State<ReceiptReviewScreen> createState() => _ReceiptReviewScreenState();
}

class _ReceiptReviewScreenState extends State<ReceiptReviewScreen> {
  final _vendor = TextEditingController();
  final _invoiceDate = TextEditingController();
  final _total = TextEditingController();
  final _tax = TextEditingController();
  final _currency = TextEditingController();
  final _serviceDate = TextEditingController();
  final _serviceOdo = TextEditingController();
  final _serviceWorkshop = TextEditingController();
  final _serviceNotes = TextEditingController();
  final _fuelDate = TextEditingController();
  final _fuelOdo = TextEditingController();
  final _fuelLitres = TextEditingController();
  final _fuelPrice = TextEditingController();
  final _fuelTotal = TextEditingController();
  final _fuelStation = TextEditingController();

  Receipt? _receipt;
  List<_ItemDraft> _items = [];
  bool _loading = true;
  bool _saving = false;
  bool _applying = false;
  bool _deleting = false;
  bool _dirty = false;
  bool _populating = false;
  String? _loadError;
  String? _inlineError;
  String _serviceType = 'scheduled';
  _ApplyTarget _target = _ApplyTarget.service;
  bool _addParts = true;
  bool _fullTank = true;

  bool get _editable => _receipt?.isReviewable ?? false;

  @override
  void initState() {
    super.initState();
    final initial = widget.receipt;
    if (initial != null) {
      _receipt = initial;
      _populate(initial);
      _loading = false;
    }
    for (final c in [
      _vendor,
      _invoiceDate,
      _total,
      _tax,
      _currency,
      _serviceDate,
      _serviceOdo,
      _serviceWorkshop,
      _serviceNotes,
      _fuelDate,
      _fuelOdo,
      _fuelLitres,
      _fuelPrice,
      _fuelTotal,
      _fuelStation,
    ]) {
      c.addListener(_onFieldChanged);
    }
    _load();
  }

  @override
  void dispose() {
    for (final d in _items) {
      d.dispose();
    }
    for (final c in [
      _vendor,
      _invoiceDate,
      _total,
      _tax,
      _currency,
      _serviceDate,
      _serviceOdo,
      _serviceWorkshop,
      _serviceNotes,
      _fuelDate,
      _fuelOdo,
      _fuelLitres,
      _fuelPrice,
      _fuelTotal,
      _fuelStation,
    ]) {
      c.dispose();
    }
    super.dispose();
  }

  void _onFieldChanged() {
    if (_populating || !mounted || _dirty) return;
    setState(() => _dirty = true);
  }

  String _today() => DateTime.now().toString().substring(0, 10);

  String _dateOrToday(String? value) {
    final v = (value ?? '').trim();
    if (v.length >= 10 && _looksLikeDate(v.substring(0, 10))) {
      return v.substring(0, 10);
    }
    return v.isNotEmpty ? v : _today();
  }

  bool _looksLikeDate(String v) =>
      RegExp(r'^\d{4}-\d{2}-\d{2}$').hasMatch(v) &&
      DateTime.tryParse(v) != null;

  void _populate(Receipt r) {
    _populating = true;
    for (final d in _items) {
      d.dispose();
    }
    _items = [
      for (final it in r.items)
        _ItemDraft(
          id: it.id,
          kind: it.kind,
          name: it.name,
          quantity: it.quantity,
          unitCost: it.unitCost,
          warrantyMonths: it.warrantyMonths,
        ),
    ];
    for (final d in _items) {
      for (final c in [d.name, d.qty, d.cost, d.warranty]) {
        c.addListener(_onFieldChanged);
      }
    }
    _vendor.text = r.vendor ?? '';
    _invoiceDate.text = r.invoiceDate ?? '';
    _total.text = r.total == null ? '' : _ItemDraft._numText(r.total!);
    _tax.text = r.tax == null ? '' : _ItemDraft._numText(r.tax!);
    _currency.text = r.currency;
    final date = _dateOrToday(r.invoiceDate);
    _serviceDate.text = date;
    _serviceOdo.text = '';
    _serviceWorkshop.text = r.vendor ?? '';
    _serviceNotes.text = '';
    _fuelDate.text = date;
    _fuelOdo.text = '';
    _fuelLitres.text = '';
    _fuelPrice.text = '';
    _fuelTotal.text = r.total == null ? '' : r.total!.toStringAsFixed(2);
    _fuelStation.text = r.vendor ?? '';
    _populating = false;
    _dirty = false;
  }

  Future<void> _load() async {
    final api = context.read<AuthState>().api;
    if (mounted) {
      setState(() {
        _loading = _receipt == null;
        _loadError = null;
      });
    }
    try {
      final fresh = await IngestionApi(api)
          .getReceipt(widget.vehicleId, widget.receiptId);
      if (!mounted) return;
      setState(() {
        final wasDirty = _dirty;
        _receipt = fresh;
        if (!wasDirty) _populate(fresh);
        _loading = false;
        _loadError = null;
      });
    } catch (e) {
      if (!mounted) return;
      setState(() {
        _loading = false;
        _loadError = '$e';
      });
    }
  }

  void _showError(String message) {
    if (!mounted) return;
    setState(() => _inlineError = message);
    ScaffoldMessenger.of(context)
        .showSnackBar(SnackBar(content: Text(message)));
  }

  void _addItem() {
    final d = _ItemDraft(
      kind: 'part',
      name: '',
      quantity: 1,
      unitCost: 0,
    );
    for (final c in [d.name, d.qty, d.cost, d.warranty]) {
      c.addListener(_onFieldChanged);
    }
    setState(() {
      _items.add(d);
      _dirty = true;
    });
  }

  void _removeItem(int index) {
    final d = _items.removeAt(index);
    d.dispose();
    setState(() => _dirty = true);
  }

  Future<Receipt?> _save() async {
    final items = <ReceiptItem>[];
    for (var i = 0; i < _items.length; i++) {
      final d = _items[i];
      final name = d.name.text.trim();
      if (name.isEmpty) {
        _showError('Line ${i + 1}: item name is required.');
        return null;
      }
      final qty = int.tryParse(d.qty.text.trim());
      if (qty == null || qty < 1) {
        _showError(
            'Line ${i + 1}: quantity must be a whole number of at least 1.');
        return null;
      }
      final cost = double.tryParse(d.cost.text.trim());
      if (cost == null || cost < 0) {
        _showError('Line ${i + 1}: unit cost must be a valid number.');
        return null;
      }
      final warrantyText = d.warranty.text.trim();
      final warranty = warrantyText.isEmpty ? null : int.tryParse(warrantyText);
      if (warrantyText.isNotEmpty && (warranty == null || warranty < 0)) {
        _showError('Line ${i + 1}: warranty months must be a whole number.');
        return null;
      }
      items.add(ReceiptItem(
        id: d.id,
        kind: d.kind,
        name: name,
        quantity: qty,
        unitCost: cost,
        warrantyMonths: warranty,
      ));
    }

    final totalText = _total.text.trim();
    final total = totalText.isEmpty ? null : double.tryParse(totalText);
    if (totalText.isNotEmpty && total == null) {
      _showError('Total must be a valid number.');
      return null;
    }
    final taxText = _tax.text.trim();
    final tax = taxText.isEmpty ? null : double.tryParse(taxText);
    if (taxText.isNotEmpty && tax == null) {
      _showError('Tax must be a valid number.');
      return null;
    }
    final invoiceDate = _invoiceDate.text.trim();
    if (invoiceDate.isNotEmpty && !_looksLikeDate(invoiceDate)) {
      _showError('Invoice date must be in YYYY-MM-DD format.');
      return null;
    }

    setState(() {
      _saving = true;
      _inlineError = null;
    });
    try {
      final api = context.read<AuthState>().api;
      final updated = await IngestionApi(api).updateReceipt(
        widget.vehicleId,
        widget.receiptId,
        vendor: _vendor.text.trim().isEmpty ? null : _vendor.text.trim(),
        invoiceDate: invoiceDate.isEmpty ? null : invoiceDate,
        total: total,
        tax: tax,
        currency: _currency.text.trim().isEmpty ? 'AUD' : _currency.text.trim(),
        items: items,
      );
      if (!mounted) return updated;
      setState(() {
        _receipt = updated;
        _saving = false;
        _dirty = false;
      });
      ScaffoldMessenger.of(context)
          .showSnackBar(const SnackBar(content: Text('Corrections saved')));
      return updated;
    } catch (e) {
      if (mounted) {
        setState(() => _saving = false);
        _showError('Save failed: $e');
      }
      return null;
    }
  }

  Future<void> _apply() async {
    if (!_editable) {
      _showError('This receipt is still being processed.');
      return;
    }
    if (_dirty) {
      _showError('Save corrections before creating a record.');
      return;
    }
    final api = context.read<AuthState>().api;
    final ingestion = IngestionApi(api);
    setState(() {
      _applying = true;
      _inlineError = null;
    });
    try {
      if (_target == _ApplyTarget.service) {
        final date = _serviceDate.text.trim();
        if (!_looksLikeDate(date)) {
          setState(() => _applying = false);
          _showError('Service date must be in YYYY-MM-DD format.');
          return;
        }
        final odo = int.tryParse(_serviceOdo.text.trim());
        if (odo == null || odo < 0) {
          setState(() => _applying = false);
          _showError('Enter a valid odometer reading (km).');
          return;
        }
        await ingestion.applyReceiptToService(
          widget.vehicleId,
          widget.receiptId,
          serviceType: _serviceType,
          serviceDate: date,
          odometerKm: odo,
          workshop: _serviceWorkshop.text.trim().isEmpty
              ? null
              : _serviceWorkshop.text.trim(),
          notes: _serviceNotes.text.trim().isEmpty
              ? null
              : _serviceNotes.text.trim(),
          addPartsToInventory: _addParts,
        );
        if (!mounted) return;
        Navigator.pop(context, 'Added to service history');
      } else {
        final date = _fuelDate.text.trim();
        if (!_looksLikeDate(date)) {
          setState(() => _applying = false);
          _showError('Fill-up date must be in YYYY-MM-DD format.');
          return;
        }
        final odo = int.tryParse(_fuelOdo.text.trim());
        if (odo == null || odo <= 0) {
          setState(() => _applying = false);
          _showError('Enter a valid odometer reading (km).');
          return;
        }
        final litres = double.tryParse(_fuelLitres.text.trim());
        if (litres == null || litres <= 0) {
          setState(() => _applying = false);
          _showError('Enter litres pumped.');
          return;
        }
        final price = double.tryParse(_fuelPrice.text.trim());
        if (price == null || price <= 0) {
          setState(() => _applying = false);
          _showError('Enter price per litre.');
          return;
        }
        final totalTyped = double.tryParse(_fuelTotal.text.trim());
        final total =
            totalTyped ?? double.parse((litres * price).toStringAsFixed(2));
        if (total <= 0) {
          setState(() => _applying = false);
          _showError('Enter a valid total cost.');
          return;
        }
        await ingestion.applyReceiptToFuel(
          widget.vehicleId,
          widget.receiptId,
          date: date,
          odometerKm: odo,
          litres: litres,
          pricePerLitre: price,
          totalCost: total,
          station: _fuelStation.text.trim().isEmpty
              ? null
              : _fuelStation.text.trim(),
          isFullTank: _fullTank,
        );
        if (!mounted) return;
        Navigator.pop(context, 'Added to fuel history');
      }
    } catch (e) {
      if (mounted) {
        setState(() => _applying = false);
        _showError('Import failed: $e');
      }
    }
  }

  Future<void> _delete() async {
    final ok = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: const Text('Delete receipt?'),
        content: Text(
            '${_receipt?.originalName ?? 'This receipt'} will be permanently removed.'),
        actions: [
          TextButton(
              onPressed: () => Navigator.pop(ctx, false),
              child: const Text('Cancel')),
          FilledButton(
            onPressed: () => Navigator.pop(ctx, true),
            child: const Text('Delete'),
          ),
        ],
      ),
    );
    if (ok != true || !mounted) return;
    setState(() => _deleting = true);
    try {
      final api = context.read<AuthState>().api;
      await api
          .delete('/vehicles/${widget.vehicleId}/receipts/${widget.receiptId}');
      if (mounted) Navigator.pop(context, 'Receipt deleted');
    } catch (e) {
      if (mounted) {
        setState(() => _deleting = false);
        _showError('Delete failed: $e');
      }
    }
  }

  @override
  Widget build(BuildContext context) {
    final r = _receipt;
    return Scaffold(
      appBar: AppBar(
        title: const Text('Review receipt'),
        actions: [
          IconButton(
            tooltip: 'Refresh OCR status',
            onPressed: _loading ? null : _load,
            icon: const Icon(Icons.refresh),
          ),
          IconButton(
            tooltip: 'Delete receipt',
            onPressed: _deleting ? null : _delete,
            icon: const Icon(Icons.delete_outline),
          ),
        ],
      ),
      body: RefreshIndicator(
        onRefresh: _load,
        child: ListView(
          padding: const EdgeInsets.fromLTRB(16, 8, 16, 32),
          children: [
            StaleHint(
              isStale: _loadError != null,
              isOffline: !ConnectivityService.instance.isOnline,
            ),
            if (_loading && r == null)
              const Padding(
                padding: EdgeInsets.all(48),
                child: Center(child: CircularProgressIndicator()),
              )
            else if (r == null)
              _ErrorCard(
                message: _loadError ?? 'Receipt unavailable',
                onRetry: _load,
              )
            else ...[
              _StatusBanner(receipt: r, loading: _loading, onRefresh: _load),
              if (_loadError != null)
                Padding(
                  padding: const EdgeInsets.only(top: 8),
                  child: _InlineBanner(
                    icon: Icons.cloud_off_outlined,
                    color: Colors.orange,
                    message: 'Could not refresh receipt: $_loadError',
                    actionLabel: 'Retry',
                    onAction: _load,
                  ),
                ),
              if (_inlineError != null)
                Padding(
                  padding: const EdgeInsets.only(top: 8),
                  child: _InlineBanner(
                    icon: Icons.error_outline,
                    color: Theme.of(context).colorScheme.error,
                    message: _inlineError!,
                  ),
                ),
              const SizedBox(height: 12),
              _sectionTitle(context, 'Extracted details'),
              Card(
                child: Padding(
                  padding: const EdgeInsets.all(12),
                  child: Column(
                    children: [
                      TextFormField(
                        controller: _vendor,
                        enabled: _editable,
                        decoration: const InputDecoration(
                          labelText: 'Vendor',
                          prefixIcon: Icon(Icons.storefront_outlined),
                        ),
                      ),
                      const SizedBox(height: 10),
                      TextFormField(
                        controller: _invoiceDate,
                        enabled: _editable,
                        decoration: const InputDecoration(
                          labelText: 'Invoice date (YYYY-MM-DD)',
                          prefixIcon: Icon(Icons.event_outlined),
                        ),
                      ),
                      const SizedBox(height: 10),
                      Row(
                        children: [
                          Expanded(
                            child: TextFormField(
                              controller: _total,
                              enabled: _editable,
                              keyboardType:
                                  const TextInputType.numberWithOptions(
                                      decimal: true),
                              decoration: const InputDecoration(
                                labelText: 'Total',
                                prefixText: '\$ ',
                              ),
                            ),
                          ),
                          const SizedBox(width: 10),
                          Expanded(
                            child: TextFormField(
                              controller: _tax,
                              enabled: _editable,
                              keyboardType:
                                  const TextInputType.numberWithOptions(
                                      decimal: true),
                              decoration: const InputDecoration(
                                labelText: 'Tax',
                                prefixText: '\$ ',
                              ),
                            ),
                          ),
                        ],
                      ),
                      const SizedBox(height: 10),
                      TextFormField(
                        controller: _currency,
                        enabled: _editable,
                        decoration:
                            const InputDecoration(labelText: 'Currency'),
                      ),
                    ],
                  ),
                ),
              ),
              const SizedBox(height: 16),
              Row(
                mainAxisAlignment: MainAxisAlignment.spaceBetween,
                children: [
                  _sectionTitle(context, 'Line items (${_items.length})'),
                  if (_editable)
                    TextButton.icon(
                      onPressed: _addItem,
                      icon: const Icon(Icons.add, size: 18),
                      label: const Text('Add item'),
                    ),
                ],
              ),
              if (!_editable)
                const Padding(
                  padding: EdgeInsets.only(bottom: 8),
                  child: Text('Line items will appear once OCR finishes.'),
                )
              else if (_items.isEmpty)
                const Padding(
                  padding: EdgeInsets.only(bottom: 8),
                  child:
                      Text('No line items extracted yet. Add one if needed.'),
                ),
              for (var i = 0; i < _items.length; i++)
                _ItemEditorCard(
                  key: ValueKey(_items[i]),
                  draft: _items[i],
                  onKindChanged: (v) {
                    setState(() {
                      _items[i].kind = v;
                      _dirty = true;
                    });
                  },
                  onRemove: _editable ? () => _removeItem(i) : null,
                ),
              const SizedBox(height: 12),
              FilledButton.icon(
                onPressed: (_saving || !_editable) ? null : _save,
                icon: _saving
                    ? const SizedBox(
                        width: 16,
                        height: 16,
                        child: CircularProgressIndicator(strokeWidth: 2))
                    : const Icon(Icons.save_outlined),
                label: Text(_saving ? 'Saving…' : 'Save corrections'),
              ),
              if (_dirty)
                const Padding(
                  padding: EdgeInsets.only(top: 6),
                  child: Text(
                    'Unsaved corrections — save before creating a record.',
                    style: TextStyle(color: Colors.orange, fontSize: 12),
                  ),
                ),
              const SizedBox(height: 20),
              _sectionTitle(context, 'Create record from receipt'),
              Card(
                child: Padding(
                  padding: const EdgeInsets.all(12),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.stretch,
                    children: [
                      SegmentedButton<_ApplyTarget>(
                        segments: const [
                          ButtonSegment(
                            value: _ApplyTarget.service,
                            label: Text('Service'),
                            icon: Icon(Icons.build_outlined),
                          ),
                          ButtonSegment(
                            value: _ApplyTarget.fuel,
                            label: Text('Fuel'),
                            icon: Icon(Icons.local_gas_station_outlined),
                          ),
                        ],
                        selected: {_target},
                        onSelectionChanged: (s) =>
                            setState(() => _target = s.first),
                      ),
                      const SizedBox(height: 12),
                      if (_target == _ApplyTarget.service)
                        ..._serviceFields()
                      else
                        ..._fuelFields(),
                      const SizedBox(height: 12),
                      if (!_editable)
                        const Padding(
                          padding: EdgeInsets.only(bottom: 8),
                          child: Text(
                            'Waiting for OCR to finish before a record can be created.',
                            style:
                                TextStyle(color: Colors.orange, fontSize: 12),
                          ),
                        ),
                      if (_dirty)
                        const Padding(
                          padding: EdgeInsets.only(bottom: 8),
                          child: Text(
                            'Save corrections before creating a record.',
                            style:
                                TextStyle(color: Colors.orange, fontSize: 12),
                          ),
                        ),
                      FilledButton.icon(
                        onPressed:
                            (_applying || _saving || _dirty || !_editable)
                                ? null
                                : _apply,
                        icon: _applying
                            ? const SizedBox(
                                width: 16,
                                height: 16,
                                child:
                                    CircularProgressIndicator(strokeWidth: 2))
                            : const Icon(Icons.check_circle_outline),
                        label: Text(_applying
                            ? 'Saving…'
                            : _target == _ApplyTarget.service
                                ? 'Create service record'
                                : 'Create fuel record'),
                      ),
                    ],
                  ),
                ),
              ),
              const SizedBox(height: 12),
              OutlinedButton.icon(
                onPressed: _deleting ? null : _delete,
                icon: const Icon(Icons.delete_outline),
                label: Text(_deleting ? 'Deleting…' : 'Delete receipt'),
              ),
            ],
          ],
        ),
      ),
    );
  }

  Widget _sectionTitle(BuildContext context, String text) => Padding(
        padding: const EdgeInsets.symmetric(vertical: 6),
        child: Text(
          text,
          style: Theme.of(context)
              .textTheme
              .titleMedium
              ?.copyWith(fontWeight: FontWeight.w700),
        ),
      );

  List<Widget> _serviceFields() => [
        DropdownButtonFormField<String>(
          value: _serviceType,
          decoration: const InputDecoration(labelText: 'Service type'),
          items: const [
            DropdownMenuItem(value: 'scheduled', child: Text('Scheduled')),
            DropdownMenuItem(value: 'repair', child: Text('Repair')),
            DropdownMenuItem(value: 'tire', child: Text('Tyres')),
            DropdownMenuItem(value: 'custom', child: Text('Custom')),
          ],
          onChanged: (v) => setState(() => _serviceType = v ?? 'scheduled'),
        ),
        const SizedBox(height: 10),
        Row(
          children: [
            Expanded(
              child: TextFormField(
                controller: _serviceDate,
                decoration: const InputDecoration(
                    labelText: 'Service date', hintText: 'YYYY-MM-DD'),
              ),
            ),
            const SizedBox(width: 8),
            Expanded(
              child: TextFormField(
                controller: _serviceOdo,
                keyboardType: TextInputType.number,
                decoration: const InputDecoration(labelText: 'Odometer (km)'),
              ),
            ),
          ],
        ),
        const SizedBox(height: 10),
        TextFormField(
          controller: _serviceWorkshop,
          decoration: const InputDecoration(labelText: 'Workshop'),
        ),
        const SizedBox(height: 10),
        TextFormField(
          controller: _serviceNotes,
          maxLines: 2,
          decoration: const InputDecoration(labelText: 'Notes'),
        ),
        SwitchListTile(
          contentPadding: EdgeInsets.zero,
          title: const Text('Add parts to inventory'),
          value: _addParts,
          onChanged: (v) => setState(() => _addParts = v),
        ),
      ];

  List<Widget> _fuelFields() => [
        Row(
          children: [
            Expanded(
              child: TextFormField(
                controller: _fuelDate,
                decoration: const InputDecoration(
                    labelText: 'Fill-up date', hintText: 'YYYY-MM-DD'),
              ),
            ),
            const SizedBox(width: 8),
            Expanded(
              child: TextFormField(
                controller: _fuelOdo,
                keyboardType: TextInputType.number,
                decoration: const InputDecoration(labelText: 'Odometer (km)'),
              ),
            ),
          ],
        ),
        const SizedBox(height: 10),
        Row(
          children: [
            Expanded(
              child: TextFormField(
                controller: _fuelLitres,
                keyboardType:
                    const TextInputType.numberWithOptions(decimal: true),
                decoration: const InputDecoration(labelText: 'Litres'),
              ),
            ),
            const SizedBox(width: 8),
            Expanded(
              child: TextFormField(
                controller: _fuelPrice,
                keyboardType:
                    const TextInputType.numberWithOptions(decimal: true),
                decoration: const InputDecoration(
                    labelText: 'Price per litre', prefixText: '\$ '),
              ),
            ),
          ],
        ),
        const SizedBox(height: 10),
        Row(
          children: [
            Expanded(
              child: TextFormField(
                controller: _fuelTotal,
                keyboardType:
                    const TextInputType.numberWithOptions(decimal: true),
                decoration: const InputDecoration(
                    labelText: 'Total cost', prefixText: '\$ '),
              ),
            ),
            const SizedBox(width: 8),
            Expanded(
              child: TextFormField(
                controller: _fuelStation,
                decoration: const InputDecoration(labelText: 'Station'),
              ),
            ),
          ],
        ),
        SwitchListTile(
          contentPadding: EdgeInsets.zero,
          title: const Text('Full tank'),
          value: _fullTank,
          onChanged: (v) => setState(() => _fullTank = v),
        ),
      ];
}

class _StatusBanner extends StatelessWidget {
  const _StatusBanner({
    required this.receipt,
    required this.loading,
    required this.onRefresh,
  });

  final Receipt receipt;
  final bool loading;
  final VoidCallback onRefresh;

  @override
  Widget build(BuildContext context) {
    final (Color color, IconData icon, String title, String body) =
        switch (receipt.ocrStatus) {
      'done' => (
          Colors.green,
          Icons.check_circle_outline,
          'OCR complete',
          'Review the extracted details and correct anything before creating a record.',
        ),
      'failed' => (
          Colors.red,
          Icons.error_outline,
          'OCR failed',
          'Extraction did not finish. You can correct the details manually and save, then create a record or delete the receipt.',
        ),
      'processing' => (
          Colors.blue,
          Icons.autorenew,
          'OCR processing',
          'The receipt is still being processed. Pull to refresh or tap refresh to check again.',
        ),
      _ => (
          Colors.amber.shade800,
          Icons.hourglass_empty,
          'OCR pending',
          'Waiting for OCR to start. Pull to refresh or tap refresh to check again.',
        ),
    };
    return Card(
      color: color.withValues(alpha: 0.08),
      child: Padding(
        padding: const EdgeInsets.all(12),
        child: Row(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Semantics(
              label: 'Receipt status: ${receipt.ocrStatus}',
              child: Icon(icon, color: color),
            ),
            const SizedBox(width: 10),
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(title,
                      style:
                          TextStyle(color: color, fontWeight: FontWeight.w700)),
                  const SizedBox(height: 2),
                  Text(body, style: Theme.of(context).textTheme.bodySmall),
                  if (receipt.originalName != null) ...[
                    const SizedBox(height: 6),
                    Text(
                      receipt.originalName!,
                      style: Theme.of(context).textTheme.bodySmall,
                      overflow: TextOverflow.ellipsis,
                    ),
                  ],
                ],
              ),
            ),
            if (receipt.isOcrPending || receipt.isOcrFailed)
              TextButton(
                onPressed: loading ? null : onRefresh,
                child: Text(loading ? 'Checking…' : 'Refresh'),
              ),
          ],
        ),
      ),
    );
  }
}

class _InlineBanner extends StatelessWidget {
  const _InlineBanner({
    required this.icon,
    required this.color,
    required this.message,
    this.actionLabel,
    this.onAction,
  });

  final IconData icon;
  final Color color;
  final String message;
  final String? actionLabel;
  final VoidCallback? onAction;

  @override
  Widget build(BuildContext context) {
    return Container(
      padding: const EdgeInsets.all(10),
      decoration: BoxDecoration(
        color: color.withValues(alpha: 0.10),
        borderRadius: BorderRadius.circular(8),
        border: Border.all(color: color.withValues(alpha: 0.4)),
      ),
      child: Row(
        children: [
          Icon(icon, color: color, size: 20),
          const SizedBox(width: 8),
          Expanded(child: Text(message, style: TextStyle(color: color))),
          if (actionLabel != null && onAction != null)
            TextButton(onPressed: onAction, child: Text(actionLabel!)),
        ],
      ),
    );
  }
}

class _ErrorCard extends StatelessWidget {
  const _ErrorCard({required this.message, required this.onRetry});
  final String message;
  final VoidCallback onRetry;

  @override
  Widget build(BuildContext context) {
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(20),
        child: Column(
          children: [
            const Icon(Icons.cloud_off_outlined, size: 40),
            const SizedBox(height: 8),
            Text('Could not load receipt',
                style: Theme.of(context).textTheme.titleMedium),
            const SizedBox(height: 4),
            Text(message, textAlign: TextAlign.center),
            const SizedBox(height: 12),
            FilledButton.icon(
              onPressed: onRetry,
              icon: const Icon(Icons.refresh),
              label: const Text('Retry'),
            ),
          ],
        ),
      ),
    );
  }
}

class _ItemEditorCard extends StatelessWidget {
  const _ItemEditorCard({
    super.key,
    required this.draft,
    required this.onKindChanged,
    this.onRemove,
  });

  final _ItemDraft draft;
  final ValueChanged<String> onKindChanged;
  final VoidCallback? onRemove;

  @override
  Widget build(BuildContext context) {
    final kinds = <String>{'part', 'labour', 'item', draft.kind}.toList();
    return Card(
      margin: const EdgeInsets.only(bottom: 8),
      child: Padding(
        padding: const EdgeInsets.fromLTRB(12, 8, 12, 8),
        child: Column(
          children: [
            Row(
              children: [
                Expanded(
                  flex: 2,
                  child: DropdownButtonFormField<String>(
                    value: draft.kind,
                    decoration:
                        const InputDecoration(labelText: 'Kind', isDense: true),
                    items: [
                      for (final k in kinds)
                        DropdownMenuItem(value: k, child: Text(_kindLabel(k))),
                    ],
                    onChanged: (v) => onKindChanged(v ?? draft.kind),
                  ),
                ),
                const SizedBox(width: 8),
                Expanded(
                  flex: 4,
                  child: TextFormField(
                    controller: draft.name,
                    decoration: const InputDecoration(
                        labelText: 'Item name', isDense: true),
                  ),
                ),
                if (onRemove != null)
                  IconButton(
                    tooltip: 'Remove line item',
                    onPressed: onRemove,
                    icon: const Icon(Icons.delete_outline),
                  ),
              ],
            ),
            const SizedBox(height: 6),
            Row(
              children: [
                SizedBox(
                  width: 64,
                  child: TextFormField(
                    controller: draft.qty,
                    keyboardType: TextInputType.number,
                    decoration:
                        const InputDecoration(labelText: 'Qty', isDense: true),
                  ),
                ),
                const SizedBox(width: 8),
                Expanded(
                  child: TextFormField(
                    controller: draft.cost,
                    keyboardType:
                        const TextInputType.numberWithOptions(decimal: true),
                    decoration: const InputDecoration(
                        labelText: 'Unit cost',
                        isDense: true,
                        prefixText: '\$ '),
                  ),
                ),
                const SizedBox(width: 8),
                Expanded(
                  child: TextFormField(
                    controller: draft.warranty,
                    keyboardType: TextInputType.number,
                    decoration: const InputDecoration(
                      labelText: 'Warranty (months)',
                      isDense: true,
                    ),
                  ),
                ),
              ],
            ),
          ],
        ),
      ),
    );
  }

  static String _kindLabel(String kind) => switch (kind) {
        'part' => 'Part',
        'labour' => 'Labour',
        'item' => 'Item',
        _ => kind,
      };
}
