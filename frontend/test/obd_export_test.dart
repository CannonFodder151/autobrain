import 'package:flutter_test/flutter_test.dart';

import 'package:autobrain/services/obd/obd_live.dart';

LivePidSample _sample(DateTime ts, {double rpm = 1000}) => LivePidSample(
      timestamp: ts,
      rpm: rpm,
      speed: 50,
      coolant: 90,
      load: 30,
      maf: 10,
      throttle: 20,
      iat: 25,
    );

void main() {
  final t0 = DateTime.utc(2026, 12, 20, 10, 0, 0);

  test('empty session CSV is header only and KML is valid without track', () {
    final r = ObdSessionRecorder();
    expect(
      r.toCsv(),
      'timestamp_utc,rpm,speed,coolant,load,maf,throttle,iat,latitude,longitude\n',
    );
    final kml = r.toKml();
    expect(kml, startsWith('<?xml version="1.0" encoding="UTF-8"?>\n'));
    expect(kml, contains('<kml xmlns="http://www.opengis.net/kml/2.2">'));
    expect(kml, contains('</kml>'));
    expect(kml, isNot(contains('<LineString>')));
    expect(kml, contains('No GPS fixes were recorded. 0 PID samples.'));
  });

  test('3600-sample session exports every row and coordinate', () {
    final r = ObdSessionRecorder();
    r.start(at: t0);
    for (var i = 0; i < 3600; i++) {
      r.add(
        _sample(t0.add(Duration(milliseconds: 100 * i)), rpm: 800 + i.toDouble()),
        latitude: -33.8 - i * 0.00001,
        longitude: 151.2 + i * 0.00001,
      );
    }
    expect(r.sampleCount, 3600);
    expect(r.dropped, 0);

    final csvLines = r.toCsv().trim().split('\n');
    expect(csvLines, hasLength(3601));
    expect(csvLines.first,
        'timestamp_utc,rpm,speed,coolant,load,maf,throttle,iat,latitude,longitude');
    expect(csvLines.last.split(','), hasLength(10));

    final kml = r.toKml();
    expect(kml, contains('3600 PID samples, 3600 GPS fixes.'));
    expect(kml, contains('<LineString>'));
    final coords = RegExp(r'-?\d+\.\d+,-?\d+\.\d+,0').allMatches(kml);
    expect(coords.length, 3600);
  });
}
