/// Unified ingestion API (AUT-399): receipt detail/corrections/apply,
/// duplicate hints, and CSV preview/commit.
library;

import '../core/api_client.dart';
import '../core/models.dart';

class IngestionApi {
  IngestionApi(this._api);
  final ApiClient _api;

  String _receipts(String vehicleId) => '/vehicles/$vehicleId/receipts';

  Future<Receipt> getReceipt(String vehicleId, String receiptId) async {
    final data = await _api.get('${_receipts(vehicleId)}/$receiptId');
    return Receipt.fromJson(Map<String, dynamic>.from(data as Map));
  }

  Future<Receipt> updateReceipt(
    String vehicleId,
    String receiptId, {
    required String? vendor,
    required String? invoiceDate,
    required double? total,
    required double? tax,
    required String currency,
    required List<ReceiptItem> items,
  }) async {
    final data = await _api.patch('${_receipts(vehicleId)}/$receiptId', {
      'vendor': vendor,
      'invoice_date': invoiceDate,
      'total': total,
      'tax': tax,
      'currency': currency,
      'items': items.map((e) => e.toJson()).toList(),
    });
    if (data is Map) {
      return Receipt.fromJson(Map<String, dynamic>.from(data));
    }
    return getReceipt(vehicleId, receiptId);
  }

  Future<Receipt?> applyReceiptToService(
    String vehicleId,
    String receiptId, {
    required String serviceType,
    required String serviceDate,
    required int odometerKm,
    String? workshop,
    String? notes,
    bool addPartsToInventory = true,
  }) async {
    final data = await _api.post(
      '${_receipts(vehicleId)}/$receiptId/apply-to-service',
      {
        'service_type': serviceType,
        'service_date': serviceDate,
        'odometer_km': odometerKm,
        'workshop': workshop,
        'notes': notes,
        'add_parts_to_inventory': addPartsToInventory,
      },
    );
    return data is Map
        ? Receipt.fromJson(Map<String, dynamic>.from(data))
        : null;
  }

  Future<Receipt?> applyReceiptToFuel(
    String vehicleId,
    String receiptId, {
    required String date,
    required int odometerKm,
    required double litres,
    required double pricePerLitre,
    required double totalCost,
    String? station,
    bool isFullTank = true,
  }) async {
    final data = await _api.post(
      '${_receipts(vehicleId)}/$receiptId/apply-to-fuel',
      {
        'date': date,
        'fill_date': date,
        'odometer_km': odometerKm,
        'litres': litres,
        'price_per_litre': pricePerLitre,
        'total_cost': totalCost,
        'station': station,
        'is_full_tank': isFullTank,
      },
    );
    return data is Map
        ? Receipt.fromJson(Map<String, dynamic>.from(data))
        : null;
  }

  Future<List<DuplicateCandidate>> duplicateHints(
    String vehicleId, {
    required String kind,
    String? date,
    double? total,
    int? odometerKm,
  }) async {
    final q = <String, String>{
      'kind': kind,
      if (date != null && date.trim().isNotEmpty) 'date': date.trim(),
      if (total != null) 'total': total.toStringAsFixed(2),
      if (odometerKm != null && odometerKm > 0) 'odometer_km': '$odometerKm',
    };
    final data =
        await _api.get('/vehicles/$vehicleId/ingestion/duplicates', query: q);
    return parseDuplicateCandidates(data);
  }

  Future<CsvImportPreview> previewCsv(
    String vehicleId,
    String kind,
    List<int> bytes,
    String filename,
  ) async {
    final data = await _api.upload(
      '/vehicles/$vehicleId/import/$kind/preview',
      bytes,
      filename,
      'text/csv',
    );
    if (data is Map) {
      return CsvImportPreview.fromJson(Map<String, dynamic>.from(data),
          kind: kind);
    }
    return CsvImportPreview(kind: kind);
  }

  Future<CsvImportSummary> commitCsv(
    String vehicleId,
    String kind,
    List<int> bytes,
    String filename,
  ) async {
    final data = await _api.upload(
      '/vehicles/$vehicleId/import/$kind/commit',
      bytes,
      filename,
      'text/csv',
    );
    if (data is Map) {
      return CsvImportSummary.fromJson(Map<String, dynamic>.from(data));
    }
    return const CsvImportSummary();
  }
}
