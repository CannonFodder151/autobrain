/// Gap stub — OBD live WebSocket gauges not yet implemented (AUT-2120).
/// OBD screen currently polls REST; live WS gauges are a tracked gap.
library;

import 'package:flutter_test/flutter_test.dart';

class _StubObdLive {
  Stream<int> get rpmStream => Stream.error(UnsupportedError('live WS not implemented'));
}

void main() {
  test('obd live WS is a tracked gap (not yet implemented)', () {
    final live = _StubObdLive();
    expect(live.rpmStream, emitsError(isA<UnsupportedError>()));
  });
}
