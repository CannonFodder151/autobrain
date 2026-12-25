import 'package:flutter_test/flutter_test.dart';
import 'package:shared_preferences/shared_preferences.dart';
import 'package:provider/provider.dart';

import 'package:autobrain/core/api_client.dart';
import 'package:autobrain/core/auth_state.dart';

class _FakeApi extends ApiClient {
  _FakeApi() : super(null);
  @override
  Future<dynamic> get(String path, {Map<String, String>? query}) async => [];
  @override
  Future<dynamic> post(String path, [Object? body, Map<String, String>? headers]) async => null;
}

void main() {
  SharedPreferences.setMockInitialValues({});
  test('toggleThemeMode flips darkMode', () {
    final auth = AuthState.test(api: _FakeApi());
    expect(auth.darkMode, isTrue);
    auth.toggleThemeMode();
    expect(auth.darkMode, isFalse);
    auth.toggleThemeMode();
    expect(auth.darkMode, isTrue);
  });
}
