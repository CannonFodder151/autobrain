import 'dart:convert';

import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:provider/provider.dart';

import 'package:autobrain/core/api_client.dart';
import 'package:autobrain/core/auth_state.dart';
import 'package:autobrain/screens/import/csv_import_screen.dart';
import 'package:autobrain/screens/receipts/receipt_review_screen.dart';
import 'package:autobrain/services/ingestion_api.dart';
import 'package:autobrain/widgets/duplicate_hint_dialog.dart';

class _FakeApi extends ApiClient {
  _FakeApi({
    this.receipt,
    this.duplicates = const [],
    this.previewResponse = const {},
    this.commitResponse = const {},
  }) : super('test-token');

  Map<String, dynamic>? receipt;
  final List<Map<String, dynamic>> duplicates;
  final Map<String, dynamic> previewResponse;
  final Map<String, dynamic> commitResponse;
  final List<String> calls = [];
  Map<String, dynamic>? lastPatch;
  Map<String, dynamic>? lastPost;
  String? lastPatchPath;
  String? lastPostPath;
  Map<String, String>? lastQuery;

  @override
  Future<dynamic> get(String path, {Map<String, String>? query}) async {
    calls.add('GET $path');
    lastQuery = query;
    if (path.contains('/ingestion/duplicates')) {
      return {'candidates': duplicates};
    }
    if (path.contains('/receipts/')) return receipt;
    return const [];
  }

  @override
  Future<dynamic> patch(String path, [Object? body]) async {
    calls.add('PATCH $path');
    lastPatchPath = path;
    lastPatch = body is Map ? Map<String, dynamic>.from(body) : null;
    if (receipt != null && lastPatch != null) {
      receipt = {...receipt!, ...lastPatch!};
    }
    return receipt;
  }

  @override
  Future<dynamic> post(String path,
      [Object? body, Map<String, String>? headers]) async {
    calls.add('POST $path');
    lastPostPath = path;
    lastPost = body is Map ? Map<String, dynamic>.from(body) : null;
    return receipt ?? const {'ok': true};
  }

  @override
  Future<dynamic> delete(String path) async {
    calls.add('DELETE $path');
    return null;
  }

  @override
  Future<dynamic> upload(
      String path, List<int> bytes, String filename, String contentType) async {
    calls.add('UPLOAD $path');
    if (path.endsWith('/preview')) return previewResponse;
    if (path.endsWith('/commit')) return commitResponse;
    return const {};
  }
}

class _FakeAuthState extends AuthState {
  _FakeAuthState(this.apiOverride);
  final ApiClient apiOverride;

  @override
  ApiClient get api => apiOverride;
}

Future<void> _tallSurface(WidgetTester tester) async {
  await tester.binding.setSurfaceSize(const Size(1200, 2600));
  addTearDown(() => tester.binding.setSurfaceSize(null));
}

Widget _host(ApiClient api, Widget child) => ChangeNotifierProvider<AuthState>(
      create: (_) => _FakeAuthState(api),
      child: MaterialApp(home: child),
    );

void main() {
  testWidgets(
      'receipt review shows OCR receipt, requires review, saves PATCH then applies',
      (tester) async {
    await _tallSurface(tester);
    final api = _FakeApi(receipt: {
      'id': 'r1',
      'vehicle_id': 'v1',
      'original_name': 'invoice.pdf',
      'ocr_status': 'done',
      'vendor': 'Repco',
      'invoice_date': '2026-12-01',
      'total': 125.5,
      'tax': 11.4,
      'currency': 'AUD',
      'items': [
        {
          'id': 'i1',
          'kind': 'part',
          'name': 'Oil filter',
          'quantity': 2,
          'unit_cost': 12.5,
          'warranty_months': 12,
        },
      ],
    });

    await tester.pumpWidget(_host(
      api,
      const ReceiptReviewScreen(vehicleId: 'v1', receiptId: 'r1'),
    ));
    await tester.pumpAndSettle();

    expect(find.text('Review receipt'), findsOneWidget);
    expect(find.text('OCR complete'), findsOneWidget);
    expect(find.text('Oil filter'), findsOneWidget);
    expect(find.textContaining('Repco'), findsWidgets);

    // Edit vendor; applying must be gated until corrections are saved.
    await tester.enterText(find.byType(TextFormField).first, 'Supercheap');
    await tester.pump();
    expect(find.text('Unsaved corrections — save before creating a record.'),
        findsOneWidget);
    var applyButton = tester.widget<FilledButton>(
        find.widgetWithText(FilledButton, 'Create service record'));
    expect(applyButton.onPressed, isNull);

    await tester.tap(find.widgetWithText(FilledButton, 'Save corrections'));
    await tester.pumpAndSettle();

    expect(api.lastPatchPath, '/vehicles/v1/receipts/r1');
    expect(api.lastPatch?['vendor'], 'Supercheap');
    expect(api.lastPatch?['items'], isA<List>());

    applyButton = tester.widget<FilledButton>(
        find.widgetWithText(FilledButton, 'Create service record'));
    expect(applyButton.onPressed, isNotNull);
  });

  testWidgets('pending/processing receipt state is clear and apply gated',
      (tester) async {
    await _tallSurface(tester);
    final api = _FakeApi(receipt: {
      'id': 'r2',
      'ocr_status': 'processing',
      'currency': 'AUD',
      'items': [],
    });

    await tester.pumpWidget(_host(
      api,
      const ReceiptReviewScreen(vehicleId: 'v1', receiptId: 'r2'),
    ));
    await tester.pumpAndSettle();

    expect(find.text('OCR processing'), findsOneWidget);
    expect(find.text('Refresh'), findsOneWidget);
    final applyButton = tester.widget<FilledButton>(
        find.widgetWithText(FilledButton, 'Create service record'));
    expect(applyButton.onPressed, isNull);
    expect(find.text('Delete receipt'), findsWidgets);
  });

  testWidgets(
      'duplicate hint dialog is non-blocking and lets user cancel or continue',
      (tester) async {
    await _tallSurface(tester);
    final api = _FakeApi(duplicates: [
      {
        'id': 's1',
        'service_date': '2026-12-01',
        'summary': 'Scheduled service',
        'total': 125.5,
        'odometer_km': 42000,
      }
    ]);
    bool? result;

    await tester.pumpWidget(MaterialApp(
      home: Builder(
        builder: (context) => Scaffold(
          body: Center(
            child: ElevatedButton(
              onPressed: () async {
                result = await showDuplicateWarningIfAny(
                  context: context,
                  api: IngestionApi(api),
                  vehicleId: 'v1',
                  kind: 'service',
                  date: '2026-12-01',
                  total: 125.5,
                  odometerKm: 42000,
                );
              },
              child: const Text('Open'),
            ),
          ),
        ),
      ),
    ));

    await tester.tap(find.text('Open'));
    await tester.pumpAndSettle();
    expect(find.text('Possible duplicate'), findsOneWidget);
    expect(find.text('Scheduled service'), findsOneWidget);
    expect(api.lastQuery?['kind'], 'service');
    expect(api.lastQuery?['date'], '2026-12-01');
    expect(api.lastQuery?['total'], '125.50');
    expect(api.lastQuery?['odometer_km'], '42000');

    await tester.tap(find.text('Cancel'));
    await tester.pumpAndSettle();
    expect(result, isFalse);

    await tester.tap(find.text('Open'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Save anyway'));
    await tester.pumpAndSettle();
    expect(result, isTrue);
  });

  testWidgets('duplicate hint failure does not block save', (tester) async {
    await _tallSurface(tester);
    final api = _FailingDuplicatesApi();
    bool? result;
    await tester.pumpWidget(MaterialApp(
      home: Builder(
        builder: (context) => Scaffold(
          body: ElevatedButton(
            onPressed: () async {
              result = await showDuplicateWarningIfAny(
                context: context,
                api: IngestionApi(api),
                vehicleId: 'v1',
                kind: 'fuel',
                date: '2026-12-01',
                total: 80,
                odometerKm: 42000,
              );
            },
            child: const Text('Open'),
          ),
        ),
      ),
    ));
    await tester.tap(find.text('Open'));
    await tester.pumpAndSettle();
    expect(result, isTrue);
  });

  test('IngestionApi request shapes match the AUT-1563 backend contract',
      () async {
    final api = _FakeApi();
    final ing = IngestionApi(api);

    await ing.applyReceiptToFuel(
      'v1',
      'r1',
      date: '2026-12-01',
      odometerKm: 42000,
      litres: 40,
      pricePerLitre: 2.1,
      totalCost: 84,
      station: 'BP',
      isFullTank: false,
    );
    expect(api.lastPostPath, '/vehicles/v1/receipts/r1/apply-to-fuel');
    expect(api.lastPost?['fill_date'], '2026-12-01');
    expect(api.lastPost?.containsKey('date'), isFalse);
    expect(api.lastPost?['total_cost'], 84);
    expect(api.lastPost?['is_full_tank'], isFalse);

    await ing.applyReceiptToService(
      'v1',
      'r1',
      serviceType: 'scheduled',
      serviceDate: '2026-12-02',
      odometerKm: 42100,
      workshop: 'Repco',
      notes: 'Brakes',
    );
    expect(api.lastPostPath, '/vehicles/v1/receipts/r1/apply-to-service');
    expect(api.lastPost?['service_date'], '2026-12-02');
    expect(api.lastPost?['odometer_km'], 42100);

    // `date` is required by GET /ingestion/duplicates; skip the call when absent.
    expect(await ing.duplicateHints('v1', kind: 'service'), isEmpty);
    expect(api.calls.where((c) => c.contains('ingestion/duplicates')), isEmpty);
  });

  testWidgets(
      'CSV import previews rows/errors/duplicates then commits and shows summary',
      (tester) async {
    await _tallSurface(tester);
    final api = _FakeApi(
      previewResponse: {
        'kind': 'fuel',
        'headers': ['fill_date', 'odometer_km', 'litres'],
        'rows': [
          {
            'row': 2,
            'data': {
              'fill_date': '2026-12-01',
              'odometer_km': 42000,
              'litres': 40,
            },
            'errors': [],
            'duplicates': [],
          },
          {
            'row': 3,
            'data': {'fill_date': '2026-12-02', 'odometer_km': 42100},
            'errors': ['litres is required'],
            'duplicates': [
              {
                'id': 'f1',
                'fill_date': '2026-12-02',
                'summary': 'Fuel 40.0L @ 42,100 km',
                'cost': 80,
                'odometer_km': 42100,
              }
            ],
          },
        ],
      },
      commitResponse: {
        'created': 1,
        'skipped': 1,
        'failed': 1,
        'created_ids': ['new-1'],
        'errors': [
          {'row': 3, 'message': 'litres is required'}
        ],
      },
    );

    await tester.pumpWidget(_host(
      api,
      CsvImportScreen(
        vehicleId: 'v1',
        initialKind: 'fuel',
        pickFile: () async => PickedCsv(
          name: 'fuel.csv',
          bytes:
              utf8.encode('fill_date,odometer_km,litres\n2026-12-01,42000,40'),
        ),
      ),
    ));
    await tester.pumpAndSettle();

    expect(find.text('Import CSV'), findsOneWidget);
    expect(find.textContaining('fill_date,odometer_km,litres'), findsOneWidget);

    await tester.tap(find.text('Choose CSV file'));
    await tester.pumpAndSettle();

    expect(api.calls, contains('UPLOAD /vehicles/v1/import/fuel/preview'));
    expect(find.text('Preview'), findsOneWidget);
    expect(find.text('Row 2 — ready'), findsOneWidget);
    expect(find.text('Row 3 — error'), findsOneWidget);
    expect(find.text('litres is required'), findsOneWidget);
    expect(
        find.textContaining('Possible duplicate: Fuel 40.0L'), findsOneWidget);

    final confirm = find.widgetWithText(FilledButton, 'Confirm import (1)');
    await tester.ensureVisible(confirm);
    await tester.tap(confirm);
    await tester.pumpAndSettle();

    expect(api.calls, contains('UPLOAD /vehicles/v1/import/fuel/commit'));
    expect(find.text('Import summary'), findsOneWidget);
    expect(find.text('1 created'), findsOneWidget);
    expect(find.text('1 skipped'), findsOneWidget);
    expect(find.text('1 failed'), findsOneWidget);
    expect(find.text('Row 3: litres is required'), findsOneWidget);
  });
}

class _FailingDuplicatesApi extends _FakeApi {
  @override
  Future<dynamic> get(String path, {Map<String, String>? query}) async {
    throw ApiException(500, 'duplicate lookup unavailable');
  }
}
