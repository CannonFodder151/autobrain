part of models;

/// A line item extracted from a receipt (parts/labour/etc.), editable before
/// the receipt is applied to a service or fuel record.
class ReceiptItem {
  final String? id;
  final String kind;
  final String name;
  final int quantity;
  final double unitCost;
  final int? warrantyMonths;

  const ReceiptItem({
    this.id,
    this.kind = 'item',
    required this.name,
    this.quantity = 1,
    this.unitCost = 0,
    this.warrantyMonths,
  });

  double get total => quantity * unitCost;

  factory ReceiptItem.fromJson(Map<String, dynamic> j) => ReceiptItem(
        id: j['id']?.toString(),
        kind: (j['kind']?.toString().isNotEmpty ?? false)
            ? j['kind'].toString()
            : 'item',
        name: (j['name'] ?? j['description'] ?? '').toString(),
        quantity: (j['quantity'] as num?)?.toInt() ?? 1,
        unitCost: (j['unit_cost'] as num?)?.toDouble() ??
            (j['unit_price'] as num?)?.toDouble() ??
            0,
        warrantyMonths: (j['warranty_months'] as num?)?.toInt(),
      );

  Map<String, dynamic> toJson() => {
        if (id != null) 'id': id,
        'kind': kind,
        'name': name,
        'quantity': quantity,
        'unit_cost': unitCost,
        'warranty_months': warrantyMonths,
      };
}

class Receipt {
  final String id;
  final String? vehicleId, originalName, vendor, invoiceDate, createdAt;
  final String ocrStatus;
  final double? total, tax;
  final String currency;
  final List<ReceiptItem> items;

  const Receipt({
    required this.id,
    this.vehicleId,
    this.originalName,
    this.vendor,
    this.ocrStatus = 'pending',
    this.total,
    this.tax,
    this.currency = 'AUD',
    this.invoiceDate,
    this.createdAt,
    this.items = const [],
  });

  bool get isOcrDone => ocrStatus == 'done';
  bool get isOcrFailed => ocrStatus == 'failed';
  bool get isOcrPending => !isOcrDone && !isOcrFailed;
  bool get isReviewable => isOcrDone || isOcrFailed;

  factory Receipt.fromJson(Map<String, dynamic> j) => Receipt(
        id: j['id'] as String,
        vehicleId: j['vehicle_id'] as String?,
        originalName: j['original_name'] as String?,
        vendor: j['vendor'] as String?,
        ocrStatus: j['ocr_status'] as String? ?? 'pending',
        total: (j['total'] as num?)?.toDouble(),
        tax: (j['tax'] as num?)?.toDouble(),
        currency: j['currency'] as String? ?? 'AUD',
        invoiceDate: j['invoice_date'] as String?,
        createdAt: j['created_at']?.toString(),
        items: _receiptItemsFromJson(j),
      );
}

List<ReceiptItem> _receiptItemsFromJson(Map<String, dynamic> j) {
  final direct = j['items'] ?? j['extracted_items'] ?? j['line_items'];
  final parsed = _parseReceiptItems(direct);
  if (parsed.isNotEmpty) return parsed;
  final raw = j['extracted'];
  if (raw == null) return const [];
  try {
    dynamic decoded = raw;
    if (raw is String) {
      final t = raw.trim();
      if (!t.startsWith('{') && !t.startsWith('[')) return const [];
      decoded = jsonDecode(t);
    }
    if (decoded is Map) {
      return _parseReceiptItems(decoded['items'] ?? decoded['line_items']);
    }
    if (decoded is List) return _parseReceiptItems(decoded);
  } catch (_) {}
  return const [];
}

List<ReceiptItem> _parseReceiptItems(dynamic raw) {
  if (raw is! List) return const [];
  return raw
      .whereType<Map>()
      .map((e) => ReceiptItem.fromJson(Map<String, dynamic>.from(e)))
      .toList();
}
