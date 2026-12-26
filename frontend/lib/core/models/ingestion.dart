part of models;

int? _ingInt(dynamic v) {
  if (v == null) return null;
  if (v is int) return v;
  if (v is num) return v.toInt();
  return int.tryParse(v.toString());
}

double? _ingNum(dynamic v) {
  if (v == null) return null;
  if (v is num) return v.toDouble();
  return double.tryParse(v.toString());
}

String _ingText(dynamic v, [String fallback = '']) =>
    v == null ? fallback : v.toString();

String _ingMessage(dynamic v) {
  if (v == null) return '';
  if (v is String) return v;
  if (v is List) {
    return v.map(_ingMessage).where((e) => e.isNotEmpty).join('; ');
  }
  if (v is Map) {
    final m =
        v['message'] ?? v['detail'] ?? v['error'] ?? v['msg'] ?? v['title'];
    if (m != null) return _ingMessage(m);
    return v.entries.map((e) => '${e.key}: ${_ingMessage(e.value)}').join('; ');
  }
  return v.toString();
}

class DuplicateCandidate {
  final String id;
  final String date;
  final String summary;
  final double? cost;
  final int? odometerKm;

  const DuplicateCandidate({
    required this.id,
    this.date = '',
    this.summary = '',
    this.cost,
    this.odometerKm,
  });

  factory DuplicateCandidate.fromJson(Map<String, dynamic> j) =>
      DuplicateCandidate(
        id: _ingText(j['id'] ?? j['record_id'] ?? j['uuid']),
        date: _ingText(j['date'] ??
            j['service_date'] ??
            j['fill_date'] ??
            j['record_date']),
        summary: _ingText(
            j['summary'] ?? j['description'] ?? j['title'] ?? j['name']),
        cost:
            _ingNum(j['cost'] ?? j['total'] ?? j['total_cost'] ?? j['amount']),
        odometerKm:
            _ingInt(j['odometer_km'] ?? j['odometer'] ?? j['odometer_kms']),
      );

  String get detailLine => [
        if (date.isNotEmpty) date,
        if (odometerKm != null) '$odometerKm km',
        if (cost != null) '\$${cost!.toStringAsFixed(2)}',
      ].join(' · ');
}

/// Parse duplicate candidates from either a bare list or an envelope
/// (`candidates`/`duplicates`/`hints`/`items`).
List<DuplicateCandidate> parseDuplicateCandidates(dynamic raw) {
  dynamic list = raw;
  if (raw is Map) {
    list = raw['candidates'] ??
        raw['duplicates'] ??
        raw['hints'] ??
        raw['items'] ??
        raw['results'] ??
        raw['rows'];
  }
  if (list is! List) return const [];
  return list
      .whereType<Map>()
      .map((e) => DuplicateCandidate.fromJson(Map<String, dynamic>.from(e)))
      .toList();
}

class CsvRowError {
  final int? row;
  final String message;

  const CsvRowError({this.row, required this.message});

  factory CsvRowError.fromJson(dynamic raw, {int? fallbackRow}) {
    if (raw is String) return CsvRowError(row: fallbackRow, message: raw);
    if (raw is Map) {
      final r = _ingInt(
              raw['row'] ?? raw['row_number'] ?? raw['line'] ?? raw['index']) ??
          fallbackRow;
      final msg = raw['message'] ??
          raw['detail'] ??
          raw['error'] ??
          raw['msg'] ??
          raw['errors'] ??
          raw['reason'];
      return CsvRowError(
        row: r,
        message: _ingMessage(msg).isEmpty ? 'Invalid row' : _ingMessage(msg),
      );
    }
    return CsvRowError(row: fallbackRow, message: _ingText(raw, 'Invalid row'));
  }

  @override
  String toString() => row == null ? message : 'Row $row: $message';
}

class CsvImportRow {
  final int row;
  final Map<String, dynamic> data;
  final List<CsvRowError> errors;
  final List<DuplicateCandidate> duplicates;

  const CsvImportRow({
    required this.row,
    this.data = const {},
    this.errors = const [],
    this.duplicates = const [],
  });

  bool get hasErrors => errors.isNotEmpty;
  bool get hasDuplicates => duplicates.isNotEmpty;
  bool get isImportable => !hasErrors;

  factory CsvImportRow.fromJson(Map<String, dynamic> j,
      {required int fallbackRow}) {
    final rowNum =
        _ingInt(j['row'] ?? j['row_number'] ?? j['line'] ?? j['index']) ??
            fallbackRow;
    final errors = <CsvRowError>[];
    final rawErrors = j['errors'] ?? j['error'];
    if (rawErrors is List) {
      for (final e in rawErrors) {
        final err = CsvRowError.fromJson(e, fallbackRow: rowNum);
        if (err.message.isNotEmpty) errors.add(err);
      }
    } else if (rawErrors != null) {
      final err = CsvRowError.fromJson(rawErrors, fallbackRow: rowNum);
      if (err.message.isNotEmpty) errors.add(err);
    }
    final rawDup = j['duplicates'] ??
        j['duplicate_hints'] ??
        j['duplicate_warnings'] ??
        j['duplicate_candidates'];
    final duplicates = parseDuplicateCandidates(rawDup);
    final rawData = j['data'] ?? j['parsed'] ?? j['values'] ?? j['record'];
    Map<String, dynamic> data;
    if (rawData is Map) {
      data = Map<String, dynamic>.from(rawData);
    } else {
      data = Map<String, dynamic>.from(j)
        ..removeWhere((k, _) => const {
              'row',
              'row_number',
              'line',
              'index',
              'errors',
              'error',
              'duplicates',
              'duplicate_hints',
              'duplicate_warnings',
              'duplicate_candidates',
              'ok',
              'valid',
            }.contains(k));
    }
    return CsvImportRow(
      row: rowNum,
      data: data,
      errors: errors,
      duplicates: duplicates,
    );
  }
}

List<CsvImportRow> _parseCsvRows(dynamic raw) {
  if (raw is! List) return const [];
  final rows = <CsvImportRow>[];
  var i = 0;
  for (final e in raw) {
    i++;
    if (e is Map) {
      rows.add(
          CsvImportRow.fromJson(Map<String, dynamic>.from(e), fallbackRow: i));
    } else {
      rows.add(CsvImportRow(row: i, data: {'value': e.toString()}));
    }
  }
  return rows;
}

class CsvImportPreview {
  final String kind;
  final List<String> headers;
  final String? template;
  final List<CsvImportRow> rows;
  final List<CsvRowError> errors;

  const CsvImportPreview({
    this.kind = 'service',
    this.headers = const [],
    this.template,
    this.rows = const [],
    this.errors = const [],
  });

  int get importableCount => rows.where((r) => r.isImportable).length;
  int get errorRowCount => rows.where((r) => r.hasErrors).length;
  int get duplicateRowCount => rows.where((r) => r.hasDuplicates).length;

  factory CsvImportPreview.fromJson(Map<String, dynamic> j,
      {String kind = 'service'}) {
    final headersRaw = j['headers'] ?? j['columns'] ?? j['required_columns'];
    final headers = headersRaw is List
        ? headersRaw.map((e) => e.toString()).toList()
        : <String>[];
    dynamic t = j['template'] ?? j['header'] ?? j['example'];
    String? template;
    if (t is String) {
      template = t;
    } else if (t is List) {
      template = t.map((e) => e.toString()).join(',');
    } else if (t is Map) {
      final v = t['headers'] ??
          t['header'] ??
          t['columns'] ??
          t['example'] ??
          t['csv'];
      if (v is List) {
        template = v.map((e) => e.toString()).join(',');
      } else {
        template = _ingText(v);
      }
      if (template.isEmpty) template = null;
    }
    final errorsRaw = j['errors'];
    final errors = <CsvRowError>[];
    if (errorsRaw is List) {
      for (final e in errorsRaw) {
        final err = CsvRowError.fromJson(e);
        if (err.message.isNotEmpty) errors.add(err);
      }
    } else if (errorsRaw != null) {
      final err = CsvRowError.fromJson(errorsRaw);
      if (err.message.isNotEmpty) errors.add(err);
    }
    final rows =
        _parseCsvRows(j['rows'] ?? j['results'] ?? j['parsed'] ?? j['items']);
    return CsvImportPreview(
      kind: _ingText(j['kind'], kind),
      headers: headers,
      template: template,
      rows: rows,
      errors: errors,
    );
  }
}

class CsvImportSummary {
  final int created;
  final int skipped;
  final int failed;
  final List<String> createdIds;
  final List<CsvRowError> errors;
  final List<CsvImportRow> rows;

  const CsvImportSummary({
    this.created = 0,
    this.skipped = 0,
    this.failed = 0,
    this.createdIds = const [],
    this.errors = const [],
    this.rows = const [],
  });

  factory CsvImportSummary.fromJson(Map<String, dynamic> j) {
    final createdRaw = j['created'];
    final createdIds = <String>[];
    final createdIdsRaw = j['created_ids'];
    if (createdIdsRaw is List) {
      for (final e in createdIdsRaw) {
        if (e is Map) {
          final id = _ingText(e['id'] ?? e['record_id']);
          if (id.isNotEmpty) createdIds.add(id);
        } else if (e != null) {
          createdIds.add(e.toString());
        }
      }
    }
    int created;
    if (createdRaw is num) {
      created = createdRaw.toInt();
    } else if (createdRaw is List) {
      created = createdRaw.length;
    } else {
      created = createdIds.length;
    }

    final rows = _parseCsvRows(j['rows'] ?? j['results'] ?? j['items']);
    final errorsRaw = j['errors'] ?? j['failed_rows'] ?? j['row_errors'];
    final errors = <CsvRowError>[];
    if (errorsRaw is List) {
      for (final e in errorsRaw) {
        final err = CsvRowError.fromJson(e);
        if (err.message.isNotEmpty) errors.add(err);
      }
    } else if (errorsRaw is Map) {
      errorsRaw.forEach((k, v) {
        final err = CsvRowError.fromJson(v, fallbackRow: _ingInt(k));
        if (err.message.isNotEmpty) errors.add(err);
      });
    } else if (errorsRaw != null) {
      final err = CsvRowError.fromJson(errorsRaw);
      if (err.message.isNotEmpty) errors.add(err);
    }

    final skipped = _ingInt(j['skipped'] ?? j['skipped_count']) ??
        _ingInt(j['duplicates_skipped']) ??
        (rows.isNotEmpty
            ? rows.where((r) => r.hasDuplicates && !r.hasErrors).length
            : 0);
    final failed = _ingInt(j['failed'] ?? j['failed_count']) ??
        (errors.isNotEmpty
            ? errors.length
            : rows.where((r) => r.hasErrors).length);

    return CsvImportSummary(
      created: created,
      skipped: skipped,
      failed: failed,
      createdIds: createdIds,
      errors: errors,
      rows: rows,
    );
  }
}
