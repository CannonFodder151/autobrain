import 'dart:io';

import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';

import 'package:autobrain/core/download.dart';

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();

  late Directory tmp;
  late List<String> sharedPaths;
  var failShare = false;

  setUp(() async {
    tmp = await Directory.systemTemp.createTemp('aut1650-download-');
    sharedPaths = [];
    failShare = false;
    final messenger =
        TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger;
    messenger.setMockMethodCallHandler(
      const MethodChannel('plugins.flutter.io/path_provider'),
      (call) async {
        if (call.method == 'getTemporaryDirectory') return tmp.path;
        return null;
      },
    );
    messenger.setMockMethodCallHandler(
      const MethodChannel('dev.fluttercommunity.plus/share'),
      (call) async {
        if (call.method == 'shareFiles') {
          final paths = List<String>.from(call.arguments['paths'] as List);
          for (final p in paths) {
            expect(File(p).existsSync(), isTrue,
                reason: 'file must exist while share sheet is open');
          }
          sharedPaths.addAll(paths);
          if (failShare) throw PlatformException(code: 'share_failed');
          return 'dev.fluttercommunity.plus/share/unavailable';
        }
        return null;
      },
    );
  });

  tearDown(() async {
    final messenger =
        TestDefaultBinaryMessengerBinding.instance.defaultBinaryMessenger;
    messenger.setMockMethodCallHandler(
        const MethodChannel('plugins.flutter.io/path_provider'), null);
    messenger.setMockMethodCallHandler(
        const MethodChannel('dev.fluttercommunity.plus/share'), null);
    if (tmp.existsSync()) await tmp.delete(recursive: true);
  });

  test('downloadBytes deletes the shared temp file after share completes',
      () async {
    await downloadBytes('obd-session-test.csv', [1, 2, 3]);
    expect(sharedPaths, hasLength(1));
    expect(sharedPaths.single, endsWith('/obd-session-test.csv'));
    expect(File(sharedPaths.single).existsSync(), isFalse);
    expect(tmp.listSync(), isEmpty);
  });

  test('downloadBytes still deletes the temp file when share fails', () async {
    failShare = true;
    await expectLater(
      downloadBytes('obd-session-test.kml', [4, 5]),
      throwsA(isA<PlatformException>()),
    );
    expect(tmp.listSync(), isEmpty);
  });
}
