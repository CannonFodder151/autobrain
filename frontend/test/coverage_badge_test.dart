import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';

import 'package:autobrain/core/models.dart';
import 'package:autobrain/widgets/coverage_badge.dart';

void main() {
  group('CoverageInfo.fromJson', () {
    test('parses camelCase coverage object', () {
      final c = CoverageInfo.fromJson(const {
        'tier': 'limited',
        'reasonCode': 'make_not_covered',
        'coverageVersion': 'v1',
        'descriptionSource': 'generic_dictionary',
      });
      expect(c.tier, 'limited');
      expect(c.reasonCode, 'make_not_covered');
      expect(c.coverageVersion, 'v1');
      expect(c.descriptionSource, 'generic_dictionary');
    });

    test('parses snake_case fields and unknown tier falls back to generic', () {
      final c = CoverageInfo.fromJson(const {
        'tier': 'something_new',
        'reason_code': 'timeout',
        'coverage_version': '1.0',
        'description_source': 'generic_pattern_fallback',
      });
      expect(c.tier, 'generic');
      expect(c.reasonCode, 'timeout');
      expect(c.coverageVersion, '1.0');
      expect(c.descriptionSource, 'generic_pattern_fallback');
    });
  });

  group('CoverageInfo.fromPayload', () {
    test('returns null when no coverage is provided (no client inference)', () {
      expect(CoverageInfo.fromPayload(const {'enabled': true}), isNull);
      expect(CoverageInfo.fromPayload(const []), isNull);
      expect(CoverageInfo.fromPayload(null), isNull);
    });

    test('extracts coverage from envelope and list items', () {
      final env = CoverageInfo.fromPayload(const {
        'codes': [
          {'id': '1', 'code': 'P0300'},
        ],
        'coverage': {
          'tier': 'generic',
          'coverageVersion': 'v1',
        },
      });
      expect(env?.tier, 'generic');
      expect(env?.coverageVersion, 'v1');

      final sessions = CoverageInfo.fromPayload(const [
        {
          'id': 's1',
          'coverage': {
            'tier': 'enhanced',
            'coverageVersion': 'v2',
            'descriptionSource': 'manufacturer',
          },
        },
      ]);
      expect(sessions?.tier, 'enhanced');
      expect(sessions?.coverageVersion, 'v2');
    });
  });

  group('CoverageInfo.fromMatrix', () {
    test('generic-only matrix provides honest generic badge + version', () {
      final c = CoverageInfo.fromMatrix(const {
        'coverageVersion': 'coverage-v1',
        'rows': [
          {'key': '*|*|*', 'tier': 'generic'},
        ],
      });
      expect(c?.tier, 'generic');
      expect(c?.coverageVersion, 'coverage-v1');
    });

    test('returns null when matrix has enhanced rows or no version', () {
      expect(
        CoverageInfo.fromMatrix(const {
          'coverageVersion': 'coverage-v2',
          'rows': [
            {'key': 'toyota|corolla|2020', 'tier': 'enhanced'},
          ],
        }),
        isNull,
      );
      expect(CoverageInfo.fromMatrix(const {'rows': []}), isNull);
    });
  });

  group('CoverageNotice', () {
    Future<void> pump(WidgetTester tester, CoverageInfo coverage) async {
      await tester.pumpWidget(MaterialApp(
        home: Scaffold(body: CoverageNotice(coverage: coverage)),
      ));
    }

    testWidgets('renders generic badge with honest explanation',
        (tester) async {
      await pump(
        tester,
        const CoverageInfo(tier: 'generic', coverageVersion: 'v1'),
      );
      expect(find.text(coverageGenericLabel), findsOneWidget);
      expect(find.text('Coverage version v1'), findsOneWidget);
      expect(find.textContaining('Standard OBD-II data only'), findsOneWidget);
      expect(find.textContaining('Reason:'), findsNothing);
      expect(find.textContaining('full coverage'), findsNothing);
    });

    testWidgets('renders enhanced badge with provenance', (tester) async {
      await pump(
        tester,
        const CoverageInfo(
          tier: 'enhanced',
          coverageVersion: 'v2',
          descriptionSource: 'manufacturer',
        ),
      );
      expect(find.text(coverageEnhancedLabel), findsOneWidget);
      expect(find.text('Description source: Manufacturer-specific source'),
          findsOneWidget);
    });

    testWidgets('renders limited state with reason and safe next step',
        (tester) async {
      for (final code in const [
        'adapter_unsupported',
        'firmware_unsupported',
        'make_not_covered',
        'model_year_not_covered',
        'license_unavailable',
        'module_no_response',
        'timeout',
      ]) {
        await pump(
          tester,
          CoverageInfo(
            tier: 'limited',
            reasonCode: code,
            coverageVersion: 'v1',
          ),
        );
        expect(find.text(coverageLimitedLabel), findsOneWidget);
        expect(find.textContaining('Reason:'), findsOneWidget);
        expect(find.textContaining('Next step:'), findsOneWidget);
        final copy = coverageReasonCopy(code);
        expect(find.text('Reason: ${copy.reason}'), findsOneWidget);
        expect(find.text('Next step: ${copy.nextStep}'), findsOneWidget);
      }
    });
  });
}
