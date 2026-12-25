/// Widget test for the AUT-2155 build-sheet editor: publish/unpublish toggle
/// + share-link generation in EditBuildScreen.

import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_secure_storage/test/test_flutter_secure_storage_platform.dart';
import 'package:flutter_secure_storage_platform_interface/flutter_secure_storage_platform_interface.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:provider/provider.dart';
import 'package:shared_preferences/shared_preferences.dart';

import 'package:autobrain/community_garage/models.dart';
import 'package:autobrain/community_garage/screens/edit_build_screen.dart';
import 'package:autobrain/core/api_client.dart';
import 'package:autobrain/core/auth_state.dart';
import 'package:autobrain/core/config.dart';

class _FakeApi extends ApiClient {
  _FakeApi() : super(null);
  final requests = <String>[];
  Object? lastBody;
  Map<String, dynamic> patchResponse = const {'id': 'b1', 'status': 'published'};
  Map<String, dynamic> linkResponse = const {'token': 'tok1', 'url': '/social/share/tok1'};

  @override
  Future<dynamic> patch(String path, [Object? body]) {
    requests.add('PATCH $path');
    lastBody = body;
    return Future.value(patchResponse);
  }

  @override
  Future<dynamic> post(String path,
      [Object? body, Map<String, String>? headers]) {
    requests.add('POST $path');
    if (path.endsWith('/share-link')) return Future.value(linkResponse);
    return Future.value(<String, dynamic>{});
  }
}

class _FakeAuthState extends AuthState {
  _FakeAuthState(this._api);
  final ApiClient _api;
  @override
  ApiClient get api => _api;
  @override
  bool get freeAccount => false;
  @override
  bool get premium => true;
}

String? _copiedText;

void _mockClipboard(WidgetTester tester) {
  tester.binding.defaultBinaryMessenger.setMockMethodCallHandler(
    SystemChannels.platform,
    (call) async {
      switch (call.method) {
        case 'Clipboard.setData':
          _copiedText = (call.arguments as Map)['text'] as String?;
          return null;
        case 'Clipboard.getData':
          return {'text': _copiedText};
        default:
          return null;
      }
    },
  );
}

Future<void> _pump(WidgetTester tester, _FakeApi api) async {
  AppConfig.apiBase = 'http://localhost:8000/api/v1';
  tester.view.physicalSize = const Size(1200, 3000);
  tester.view.devicePixelRatio = 1.0;
  addTearDown(tester.view.resetPhysicalSize);
  _mockClipboard(tester);
  SharedPreferences.setMockInitialValues({});
  FlutterSecureStoragePlatform.instance = TestFlutterSecureStoragePlatform({});
  await tester.pumpWidget(
    ChangeNotifierProvider<AuthState>(
      create: (_) => _FakeAuthState(api),
      child: MaterialApp(home: EditBuildScreen(build: _build)),
    ),
  );
  await tester.pumpAndSettle();
}

final _build = SocialBuild(
  id: 'b1',
  title: 'Camry build',
  caption: 'Fresh coilovers',
  origin: 'local',
  status: 'published',
);

void main() {
  setUp(() => TestWidgetsFlutterBinding.ensureInitialized());

  testWidgets('publish switch starts on and shares scope defaults', (tester) async {
    final api = _FakeApi();
    await _pump(tester, api);

    expect(find.byType(Switch), findsOneWidget);
    expect((tester.widget(find.byType(Switch)) as Switch).value, isTrue);
  });

  testWidgets('unpublishing on save sends status hidden', (tester) async {
    final api = _FakeApi();
    await _pump(tester, api);

    await tester.tap(find.byType(Switch));
    await tester.pumpAndSettle();
    expect((tester.widget(find.byType(Switch)) as Switch).value, isFalse);
    expect(find.text('Create share link'), findsOneWidget);

    await tester.tap(find.text('Save').first);
    await tester.pumpAndSettle();

    expect(api.requests, contains('PATCH /social/posts/b1'));
    expect(api.lastBody, {'status': 'hidden'});
  });

  testWidgets('create share link disabled while unpublished', (tester) async {
    final api = _FakeApi();
    await _pump(tester, api);

    await tester.tap(find.byType(Switch));
    await tester.pumpAndSettle();

    final createBtn = find.ancestor(
      of: find.text('Create share link').first,
      matching: find.byType(OutlinedButton),
    );
    expect(createBtn, findsOneWidget);
    final button = tester.widget(createBtn) as OutlinedButton;
    expect(button.onPressed, isNull);
  });

  testWidgets('create + copy share link', (tester) async {
    final api = _FakeApi();
    await _pump(tester, api);

    await tester.tap(find.text('Create share link'));
    await tester.pumpAndSettle();

    expect(api.requests, contains('POST /social/posts/b1/share-link'));
    expect(find.text('http://localhost:8000/social/share/tok1'), findsOneWidget);

    await tester.tap(find.text('Copy').first);
    await tester.pumpAndSettle();

    expect(_copiedText, 'http://localhost:8000/social/share/tok1');
  });
}
