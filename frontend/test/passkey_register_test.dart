/// Gap stub — passkey register flow (WebAuthn) not yet implemented (AUT-2120).
/// When the feature lands, wire this against the real [PasskeyService].
library;

import 'package:flutter_test/flutter_test.dart';

class _StubPasskeyService {
  Future<Map<String, dynamic>> register(String username) async {
    throw UnsupportedError('passkey register not implemented');
  }
}

void main() {
  test('passkey register is a tracked gap (not yet implemented)', () {
    final svc = _StubPasskeyService();
    expect(() => svc.register('alice'), throwsA(isA<UnsupportedError>()));
  });
}
