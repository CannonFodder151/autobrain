import 'dart:convert';

import 'package:flutter_test/flutter_test.dart';

import 'package:autobrain/core/models.dart';

void main() {
  test('Receipt.fromJson parses review detail with extracted items', () {
    final r = Receipt.fromJson(const {
      'id': 'r1',
      'vehicle_id': 'v1',
      'original_name': 'invoice.pdf',
      'ocr_status': 'done',
      'vendor': 'Repco',
      'invoice_date': '2026-12-01',
      'total': 125.5,
      'tax': 11.4,
      'currency': 'AUD',
      'extracted_items': [
        {
          'id': 'i1',
          'kind': 'part',
          'name': 'Oil filter',
          'quantity': 2,
          'unit_cost': 12.5,
          'warranty_months': 12,
        },
        {
          'kind': 'labour',
          'name': 'Oil change',
          'quantity': 1,
          'unit_cost': 60
        },
      ],
    });
    expect(r.ocrStatus, 'done');
    expect(r.isReviewable, isTrue);
    expect(r.vendor, 'Repco');
    expect(r.invoiceDate, '2026-12-01');
    expect(r.tax, 11.4);
    expect(r.items, hasLength(2));
    expect(r.items.first.id, 'i1');
    expect(r.items.first.kind, 'part');
    expect(r.items.first.warrantyMonths, 12);
    expect(r.items.first.total, 25.0);
    expect(r.items.last.kind, 'labour');
  });

  test('Receipt.fromJson falls back to raw extracted JSON items', () {
    final r = Receipt.fromJson({
      'id': 'r2',
      'ocr_status': 'failed',
      'extracted': jsonEncode({
        'items': [
          {'kind': 'part', 'name': 'Battery', 'quantity': 1, 'unit_cost': 220}
        ]
      }),
    });
    expect(r.isOcrFailed, isTrue);
    expect(r.isReviewable, isTrue);
    expect(r.items.single.name, 'Battery');
    expect(r.currency, 'AUD');
  });

  test('ReceiptItem.toJson keeps correction fields', () {
    const item = ReceiptItem(
      id: 'i1',
      kind: 'part',
      name: 'Brake pads',
      quantity: 2,
      unitCost: 99.5,
      warrantyMonths: 24,
    );
    expect(item.toJson(), {
      'id': 'i1',
      'kind': 'part',
      'name': 'Brake pads',
      'quantity': 2,
      'unit_cost': 99.5,
      'warranty_months': 24,
    });
  });

  test('parseDuplicateCandidates handles envelopes and aliases', () {
    final fromMap = parseDuplicateCandidates({
      'candidates': [
        {
          'id': 's1',
          'service_date': '2026-12-01',
          'summary': 'Scheduled service',
          'total': 125.5,
          'odometer_km': 42000,
        }
      ]
    });
    expect(fromMap, hasLength(1));
    expect(fromMap.single.id, 's1');
    expect(fromMap.single.date, '2026-12-01');
    expect(fromMap.single.cost, 125.5);
    expect(fromMap.single.odometerKm, 42000);
    expect(fromMap.single.detailLine, '2026-12-01 · 42000 km · \$125.50');

    final bare = parseDuplicateCandidates([
      {
        'id': 'f1',
        'fill_date': '2026-12-02',
        'description': 'Fuel fill',
        'cost': 80
      }
    ]);
    expect(bare.single.summary, 'Fuel fill');
    expect(bare.single.date, '2026-12-02');
    expect(parseDuplicateCandidates({'candidates': []}), isEmpty);
    expect(parseDuplicateCandidates(null), isEmpty);
  });

  test('CsvImportPreview parses rows, errors, duplicates and template', () {
    final p = CsvImportPreview.fromJson({
      'kind': 'service',
      'template': {
        'headers': ['service_date', 'odometer_km', 'cost']
      },
      'rows': [
        {
          'row': 2,
          'data': {'service_date': '2026-12-01', 'odometer_km': 42000},
          'errors': [],
          'duplicates': [
            {
              'id': 's1',
              'service_date': '2026-12-01',
              'summary': 'Scheduled service',
              'total': 120,
              'odometer_km': 42000,
            }
          ],
        },
        {
          'row_number': 3,
          'values': {'service_date': 'bad'},
          'errors': ['Invalid date'],
        },
        {
          'row': 4,
          'data': {'service_date': '2026-12-03'},
          'error': {'row': 4, 'message': 'Odometer required'},
        },
      ],
      'errors': ['Missing required column: cost'],
    }, kind: 'service');

    expect(p.template, 'service_date,odometer_km,cost');
    expect(p.rows, hasLength(3));
    expect(p.importableCount, 1);
    expect(p.errorRowCount, 2);
    expect(p.duplicateRowCount, 1);
    expect(p.errors.single.message, 'Missing required column: cost');
    expect(p.rows.first.duplicates.single.cost, 120);
    expect(p.rows[1].row, 3);
    expect(p.rows[1].errors.single.message, 'Invalid date');
    expect(p.rows[2].errors.single.message, 'Odometer required');
  });

  test('CsvImportSummary parses created/skipped/failed and error details', () {
    final s = CsvImportSummary.fromJson({
      'created': 2,
      'skipped': 1,
      'failed': 1,
      'created_ids': ['a', 'b'],
      'errors': [
        {'row': 5, 'message': 'Invalid date'}
      ],
    });
    expect(s.created, 2);
    expect(s.skipped, 1);
    expect(s.failed, 1);
    expect(s.createdIds, ['a', 'b']);
    expect(s.errors.single.row, 5);
    expect(s.errors.single.toString(), 'Row 5: Invalid date');

    final inferred = CsvImportSummary.fromJson({
      'created_ids': ['x'],
      'rows': [
        {
          'row': 2,
          'data': {},
          'duplicates': [
            {'id': 'd1'}
          ]
        },
        {
          'row': 3,
          'data': {},
          'errors': ['Bad row']
        },
      ],
      'errors': ['Bad row'],
    });
    expect(inferred.created, 1);
    expect(inferred.skipped, 1);
    expect(inferred.failed, 1);
  });
}
