// Host-side self-check for the pure, hardware-independent firmware logic.
// Builds with a plain C++ compiler (no Arduino); proves PID math and the
// epoch/RTC conversions are correct before anything touches real hardware.
#include <assert.h>
#include <stdio.h>
#include <string.h>

#include "../include/config.h"
#include "../src/dtc.h"
#include "../src/obd_diag.h"
#include "../src/obd_pids.h"
#include "../src/prov_validate.h"
#include "../src/sleep_heuristics.h"
#include "../src/upload_payload.h"
using namespace autobrain;

// Mirror of the DS3231 epoch conversions (kept here so the pure math is
// testable without Wire.h). If these drift from rtc_ds3231.h the build still
// passes, but the algorithm is the same Howard-Hinnant civil calendar.
static uint32_t daysFromCivil(int y, int m, int d) {
    y -= m <= 2;
    int era = (y >= 0 ? y : y - 399) / 400;
    unsigned yoe = (unsigned)(y - era * 400);
    unsigned doy = (153 * (m + (m > 2 ? -3 : 9)) + 2) / 5 + d - 1;
    unsigned doe = yoe * 365 + yoe / 4 - yoe / 100 + doy;
    return (uint32_t)(era * 146097 + (int)doe - 719468);
}
static void civilFromDays(uint32_t z, int& y, int& m, int& d) {
    z += 719468;
    int era = (z >= 0 ? z : z - 146096) / 146097;
    unsigned doe = (unsigned)(z - era * 146097);
    unsigned yoe = (doe - doe / 1460 + doe / 36524 - doe / 146096) / 365;
    int yy = (int)yoe + era * 400;
    unsigned doy = doe - (365 * yoe + yoe / 4 - yoe / 100);
    unsigned mp = (5 * doy + 2) / 153;
    d = doy - (153 * mp + 2) / 5 + 1;
    m = mp + (mp < 10 ? 3 : -9);
    y = yy + (m <= 2);
}
static uint32_t toEpoch(int yr, int mon, int day, int hr, int min, int sec) {
    return daysFromCivil(yr, mon, day) * 86400u + hr * 3600u + min * 60u + sec;
}

int main() {
    // PID math
    assert(pid_rpm(0x0C, 0xE8) == 826);   // (0x0CE8=3304)/4
    assert(pid_speed(0x4B) == 75);
    assert(pid_coolant(0x54) == 44);
    assert(pid_throttle(0x80) == 50);
    assert(pid_throttle(0xFF) == 100);

    // request frame
    uint8_t req[8];
    build_pid_request(req, 0x0C);
    assert(req[0] == 2 && req[1] == 1 && req[2] == 0x0C && req[7] == 0);

    // response validation
    uint8_t resp[8] = {0x41, 0x0C, 0x0C, 0xE8, 0, 0, 0, 0};
    assert(is_valid_pid_response(resp, 0x0C));
    assert(!is_valid_pid_response(resp, 0x0D));
    assert(!is_valid_pid_response(nullptr, 0x0C));

    // ignition heuristic
    assert(!bus_active(0, false));
    assert(!bus_active(1, false));          // 1 < PROBE_REQUIRED_FRAMES (2)
    assert(!bus_active(1, false, 2));       // below threshold
    assert(bus_active(2, false, 2));       // at threshold
    assert(bus_active(0, true));           // any valid PID wins

    // trip row format — new default call still produces legacy-compatible output
    char row[128];
    format_trip_row(row, sizeof row, 1713000000, 826, 75, 44, 50);
    assert(strcmp(row, "1713000000,826,75,44,50,255,0,0,-128,0,0,0,0\n") == 0);
    // explicit EV fields
    format_trip_row(row, sizeof row, 1713000000, 826, 75, 44, 50,
                    78, 400, -5, 25, 142500, 1, 123456789, -987654321);
    assert(strcmp(row, "1713000000,826,75,44,50,78,400,-5,25,142500,1,123456789,-987654321\n") == 0);

    // short rows from old firmware are tolerated by the backend parser (parts[-2]/parts[-1] for lat/lon)

    // NMEA GPS parsing (Sydney: 33°52'S 151°12'E)
    int32_t lat = 0, lon = 0;
    assert(nmea_to_1e7("3352.12345", "S", &lat));   // 33 deg 52.12345 min
    assert(lat == -338687241);                        // -(33 + 52.12345/60) * 1e7
    assert(nmea_to_1e7("15112.65432", "E", &lon));
    assert(lon == 1512109053);                        // 151 + 12.65432/60
    assert(!nmea_to_1e7("3352.12345", "", &lat));
    assert(!nmea_to_1e7("999.9", "N", &lat));         // malformed

    // GGA parse
    char gga[] = "$GPGGA,083020.00,3352.12345,S,15112.65432,E,1,08,0.9,545.4,M,46.9,M,,*47";
    bool fix = false;
    assert(parse_gga(gga, &lat, &lon, &fix));
    assert(fix && lat == -338687241 && lon == 1512109053);
    char gga_no[] = "$GPGGA,083020.00,3352.12345,S,15112.65432,E,0,00,,,M,,M,,*48";
    assert(!parse_gga(gga_no, &lat, &lon, &fix));     // fix quality 0 = invalid
    char rmc[] = "$GPRMC,083020.00,A,3352.12345,S,15112.65432,E,0.0,,010916,,,A*6F";
    assert(!parse_gga(rmc, &lat, &lon, &fix));        // not a GGA sentence

    // GGA satellite count (visible even with a marginal fix)
    char gga2[] = "$GPGGA,083020.00,3352.12345,S,15112.65432,E,1,08,0.9,545.4,M,46.9,M,,*47";
    uint8_t sats = 0;
    fix = false;
    assert(parse_gga(gga2, &lat, &lon, &fix, &sats));
    assert(sats == 8);
    char gga_no2[] = "$GPGGA,083020.00,3352.12345,S,15112.65432,E,0,00,,,M,,M,,*48";
    assert(!parse_gga(gga_no2, &lat, &lon, &fix, &sats));
    assert(sats == 0);

    // decimal -> tenths
    uint32_t t10 = 0;
    assert(nmea_decimal10("0.00", &t10) && t10 == 0);
    assert(nmea_decimal10("0", &t10) && t10 == 0);
    assert(nmea_decimal10("125.5", &t10) && t10 == 1255);
    assert(nmea_decimal10("0.60", &t10) && t10 == 6);
    assert(nmea_decimal10("12.345", &t10) && t10 == 123);  // rounds to 1dp
    assert(!nmea_decimal10("", &t10));                     // empty
    assert(!nmea_decimal10("abc", &t10));                  // garbage
    assert(!nmea_decimal10("12.x", &t10));                 // trailing junk

    // knots -> km/h: 1 knot = 1.852 km/h (all in x10 fixed point)
    assert(nmea_knots10_to_kph10(0) == 0);
    assert(nmea_knots10_to_kph10(54) == 100);   // 5.4 kt -> 10.0 km/h
    assert(nmea_knots10_to_kph10(108) == 200);  // 10.8 kt -> 20.0 km/h

    // RMC parse: active status -> pos + speed + course
    char rmca[] = "$GPRMC,083020.00,A,3352.12345,S,15112.65432,E,5.4,125.5,010916,,,A*55";
    bool active = false;
    uint32_t kph10 = 0, course10 = 0;
    assert(parse_rmc(rmca, &active, &lat, &lon, &kph10, &course10));
    assert(active && lat == -338687241 && lon == 1512109053);
    assert(kph10 == 100 && course10 == 1255);   // 5.4 kt -> 10.0 km/h, 125.5 deg
    char rmcv[] = "$GPRMC,083020.00,V,3352.12345,S,15112.65432,E,0.0,,010916,,,N*70";
    assert(parse_rmc(rmcv, &active, &lat, &lon, &kph10, &course10));
    assert(!active && lat == 0 && lon == 0 && kph10 == 0 && course10 == 0);
    assert(!parse_rmc(gga, &active, &lat, &lon, &kph10, &course10));  // not RMC

    // epoch conversions (known values)
    assert(toEpoch(2026, 1, 1, 0, 0, 0) == 1767225600u);
    assert(toEpoch(1970, 1, 1, 0, 0, 0) == 0u);
    assert(toEpoch(2000, 2, 29, 12, 0, 0) == 951825600u);  // leap day
    // round-trip the civil<->epoch mirror (civilFromDays takes days, not seconds)
    int yr = 0, mo = 0, dy = 0;
    civilFromDays(1767225600u / 86400u, yr, mo, dy);
    assert(yr == 2026 && mo == 1 && dy == 1);
    civilFromDays(951825600u / 86400u, yr, mo, dy);
    assert(yr == 2000 && mo == 2 && dy == 29);

    // auto-sleep trip-gating invariants: any activity resets the quiet window,
    // so sleep is only eligible between trips, never mid-log.
    assert(next_quiet(0, false, 1000) == 1000);
    assert(next_quiet(44000, false, 1000) == 45000);
    assert(next_quiet(44000, true, 1000) == 0);      // activity resets window
    assert(next_quiet(0, true, 1000) == 0);          // activity while logging keeps logging
    assert(!should_sleep(44999, 45000));             // below threshold: trip stays open
    assert(should_sleep(45000, 45000));              // at threshold: eligible to sleep
    assert(should_sleep(0, 0));                      // zero threshold: immediate
    assert(!should_sleep(0, 45000));                 // fresh trip: never sleep mid-log
    // invariant: a row is written iff activity, and activity forces quiet=0,
    // so no log row is ever lost to a mid-trip sleep.
    for (uint32_t q = 0; q <= 50000; q += 1000)
        assert(next_quiet(q, true, 1000) == 0);

    // ---- trip upload queue (AUT-918) ----
    char qbuf[512] = "";
    QueuedTrip t1 = {"trip_20260801_090000", "/trips/20260801_090000.csv", 1767200400, 1767202200};
    QueuedTrip t2 = {"trip_20260801_130000", "/trips/20260801_130000.csv", 1767214800, 1767216600};
    assert(trip_queue_count(qbuf) == 0);
    assert(trip_queue_add(qbuf, sizeof qbuf, t1) > 0);
    assert(trip_queue_add(qbuf, sizeof qbuf, t2) > 0);
    assert(trip_queue_count(qbuf) == 2);
    assert(trip_queue_has(qbuf, "trip_20260801_090000"));
    assert(trip_queue_has(qbuf, "trip_20260801_130000"));
    assert(!trip_queue_has(qbuf, "trip_9999"));
    size_t before = strlen(qbuf);
    assert(trip_queue_add(qbuf, sizeof qbuf, t1) == before);  // dedupe: no-op
    assert(trip_queue_count(qbuf) == 2);
    size_t after_one = trip_queue_remove(qbuf, sizeof qbuf, "trip_20260801_090000");
    assert(trip_queue_count(qbuf) == 1);
    assert(!trip_queue_has(qbuf, "trip_20260801_090000"));
    assert(trip_queue_has(qbuf, "trip_20260801_130000"));
    assert(after_one < before);
    assert(trip_queue_remove(qbuf, sizeof qbuf, "trip_20260801_130000") == 0);
    assert(trip_queue_count(qbuf) == 0);

    // ---- upload backoff ----
    assert(backoff_delay_ms(0, 2000, 10000) == 0);    // first try immediate
    assert(backoff_delay_ms(1, 2000, 10000) == 2000); // retry 1: 2s
    assert(backoff_delay_ms(2, 2000, 10000) == 4000); // retry 2: 4s
    assert(backoff_delay_ms(3, 2000, 10000) == 8000); // retry 3: 8s
    assert(backoff_delay_ms(4, 2000, 10000) == 10000);// capped at 10s
    assert(backoff_delay_ms(32, 2000, 10000) == 10000);
    assert(backoff_delay_ms(5, 1000, 3000) == 3000);  // cap wins over doubling

    // ---- epoch -> ISO (pydantic datetime on the server) ----
    char iso[24];
    epoch_to_iso(1767225600, iso, sizeof iso);  // 2026-01-01T00:00:00Z (matches toEpoch above)
    assert(strcmp(iso, "2026-01-01T00:00:00Z") == 0);
    epoch_to_iso(0, iso, sizeof iso);
    assert(strcmp(iso, "1970-01-01T00:00:00Z") == 0);
    epoch_to_iso(1767200401, iso, sizeof iso);  // 7h earlier: 2025-12-31T17:00:01Z
    assert(strcmp(iso, "2025-12-31T17:00:01Z") == 0);

    // ---- board CSV -> gps_samples JSON (AUT-918 upload payload) ----
    char gps[512];
    // old firmware 7-field rows + new 13-field EV rows — both parse the same
    const char* csv =
        "epoch,rpm,speed,coolant,throttle,soc_pct,pack_v,pack_a,pack_temp_c,odo_km,ev_mode,lat,lon\n"
        "1767200400,826,75,44,50,255,0,0,-128,0,0,0,0\n"              // no fix -> dropped
        "1767200400,826,75,44,50,0,0,0,0,0,0,0,0\n"                   // old short row, no fix -> dropped
        "1767200401,830,76,44,51,80,400,-5,25,142500,1,-338687241,1512109053\n"
        "1767200402,840,78,45,52,95,398,-3,24,142600,0,-338687250,1512109060\n"
        "1767200403,850,80,45,53,0,0,0,0,0,0,0,0\n"                   // no fix -> dropped
        "junk-rows-are-skipped\n";
    csv_to_gps_json(csv, gps, sizeof gps);
    assert(strstr(gps, "\"t\":1767200401") != NULL);
    assert(strstr(gps, "\"t\":1767200402") != NULL);
    assert(strstr(gps, "\"t\":1767200400") == NULL);  // 0,0 fix dropped
    assert(strstr(gps, "lat\":-33.8687241") != NULL);
    // Exactly two samples + array brackets.
    size_t opens = 0, closes = 0;
    for (char* c = gps; *c; c++) {
        if (*c == '{') opens++;
        if (*c == '}') closes++;
    }
    assert(opens == 2 && closes == 2);

    // ---- CSV first/last epoch -> trip start/end ----
    uint32_t fs = 0, fe = 0;
    csv_first_last_epoch(csv, &fs, &fe);
    assert(fs == 1767200400 && fe == 1767200403);

    // ---- provisioning validation (AUT-918 Security Fw1/Fw4) ----
    // Fw1: first-write-only gate — re-provisioning a configured device is
    // rejected so an on-range attacker can't overwrite creds / re-point URL.
    assert(provision_write_allowed(false));   // unconfigured: may provision
    assert(!provision_write_allowed(true));   // enabled: write rejected
    // Fw4: api_url must be https with a host after the scheme.
    assert(https_url_ok("https://hosted.autobrainservice.app/api/v1"));
    assert(!https_url_ok("http://hosted.autobrainservice.app/api/v1"));
    assert(!https_url_ok("https://"));
    assert(!https_url_ok(""));
    assert(!https_url_ok(nullptr));
    // Fw4: device_id is a canonical 36-char UUID.
    assert(uuid_shape_ok("1ef3fbc2-c204-4846-be09-64265c8924a2"));
    assert(!uuid_shape_ok("1ef3fbc2-c204-4846-be09-64265c8924a"));   // 35 chars
    assert(!uuid_shape_ok("1ef3fbc2c204-4846-be09-64265c8924a2"));    // bad hyphens
    assert(!uuid_shape_ok("1ef3fbc2-c204-4846-be09-64265c8924gg"));   // non-hex
    assert(!uuid_shape_ok(""));

    // ---- F2 (AUT-969): one-shot provisioning token ----
    // Token echo: the write must carry the exact token the app read.
    assert(provision_token_ok("0123456789abcdef", "0123456789abcdef"));
    assert(!provision_token_ok("", "0123456789abcdef"));               // absent
    assert(!provision_token_ok(nullptr, "0123456789abcdef"));          // absent
    assert(!provision_token_ok("0123456789abcdee", "0123456789abcdef"));  // mismatch
    assert(!provision_token_ok("0123456789abcdef", ""));               // consumed
    assert(!provision_token_ok("0123456789abcdef", nullptr));          // consumed
    // Window: provisioning writes accepted only inside PROVISION_WINDOW_MS.
    assert(provision_window_open(0, PROVISION_WINDOW_MS));
    assert(provision_window_open(PROVISION_WINDOW_MS, PROVISION_WINDOW_MS));
    assert(!provision_window_open(PROVISION_WINDOW_MS + 1, PROVISION_WINDOW_MS));
    assert(!provision_window_open(120001, PROVISION_WINDOW_MS));

    // ---- AUT-1573: DTC parse / clear-request frames ----
    uint8_t req3[8], req4[8];
    build_dtc_request(req3, 0x03);
    build_dtc_request(req4, 0x04);
    assert(req3[0] == 1 && req3[1] == 0x03 && req3[2] == 0);
    assert(req4[0] == 1 && req4[1] == 0x04 && req4[2] == 0);

    // dtc_from_pair: P0301 = 0000_0001 0000_0011 -> wait: P=00, d1=0, d2=3,
    // d3=0, d4=1 => b1 = (0<<6)|(0<<4)|0x03, b2 = (0x0<<4)|0x01.
    char code[6];
    assert(dtc_from_pair(0x03, 0x01, code));
    assert(strcmp(code, "P0301") == 0);
    // C1234 / B0021 / U0100 shapes.
    assert(dtc_from_pair((1 << 6) | (1 << 4) | 0x02, 0x34, code) &&
           strcmp(code, "C1234") == 0);
    assert(dtc_from_pair((2 << 6) | (0 << 4) | 0x00, 0x21, code) &&
           strcmp(code, "B0021") == 0);
    assert(dtc_from_pair((3 << 6) | (0 << 4) | 0x01, 0x00, code) &&
           strcmp(code, "U0100") == 0);
    assert(!dtc_from_pair(0x00, 0x00, code));   // padding pair is not a code

    // Mode-03 response frame: 43 02 P0301 U0100 + padding.
    {
        uint8_t frame[8] = {0x04, 0x43, 0x02, 0x03, 0x01, 0xC1, 0x00, 0x55};
        char codes[8][6];
        size_t n = parse_dtc_response(frame, sizeof frame, codes, 8);
        assert(n == 2);
        assert(strcmp(codes[0], "P0301") == 0);
        assert(strcmp(codes[1], "U0100") == 0);

        // Zero-DTC response.
        uint8_t none[8] = {0x02, 0x43, 0x00, 0x55, 0x55, 0, 0, 0};
        n = parse_dtc_response(none, sizeof none, codes, 8);
        assert(n == 0);

        // Count byte lies bigger than the payload: clamped, no overrun.
        uint8_t liar[5] = {0x04, 0x43, 0xFF, 0x03, 0x01};
        n = parse_dtc_response(liar, sizeof liar, codes, 8);
        assert(n == 1);

        // Not a mode-03 response.
        uint8_t other[8] = {0x04, 0x41, 0x0C, 0x1A, 0xF8, 0, 0, 0};
        assert(parse_dtc_response(other, sizeof other, codes, 8) == 0);
        assert(parse_dtc_response(nullptr, 8, codes, 8) == 0);
    }

    // ---- AUT-1573: BLE trip-read target validation (path-traversal proof) ----
    assert(trip_read_target_ok("20260801_090000.csv"));
    assert(!trip_read_target_ok("20260801_090000.CSV"));      // case-pinned
    assert(!trip_read_target_ok("index.txt"));                 // not a trip
    assert(!trip_read_target_ok("../wifi/queue.tsv"));         // traversal
    assert(!trip_read_target_ok("/trips/a.csv"));              // absolute path
    assert(!trip_read_target_ok("20260801_090000.csv.txt"));   // wrong ext
    assert(!trip_read_target_ok("2026801_090000.csv"));        // short stamp
    assert(!trip_read_target_ok(""));
    assert(!trip_read_target_ok(nullptr));

    // ---- AUT-1573: DTC snapshot push body ----
    {
        char body[512];
        dtc_body_json("P0301\nU0100\n", body, sizeof body);
        assert(strcmp(body,
                      "{\"codes\":[{\"code\":\"P0301\"},{\"code\":\"U0100\"}]}") == 0);
        dtc_body_json("", body, sizeof body);                  // empty snapshot
        assert(strcmp(body, "{\"codes\":[]}") == 0);
        dtc_body_json("garbage-line\nP0301\n", body, sizeof body);
        assert(strcmp(body, "{\"codes\":[{\"code\":\"P0301\"}]}") == 0);
    }

    // ---- AUT-441: live PIDs, freeze frame, readiness, Mode 6 ----
    // extended PID math
    assert(pid_load(0x80) == 50);
    assert(pid_load(0xFF) == 100);
    assert(pid_maf_x100(0x00, 0x00) == 0);
    assert(pid_maf_x100(0x04, 0xD2) == 1234);    // 12.34 g/s
    assert(pid_intake_temp(0x50) == 40);
    assert(pid_intake_temp(0x0F) == -25);

    // AUT-748: fuel / timing / voltage decode
    assert(pid_fuel(0x80) == 50);
    assert(pid_fuel(0xFF) == 100);
    assert(pid_timing_deg(0x80) == 0);
    assert(pid_timing_deg(0xFF) == 127);
    assert(pid_timing_deg(0x00) == -128);
    assert(pid_voltage_mv(0x00, 0x00) == 0);
    assert(pid_voltage_mv(0x04, 0xD2) == 1234);   // 1234 mV = 1.234 V

    // parse_live_pids: CSV hex parsing, range validation, whitespace, cap
    uint8_t pids[16];
    assert(parse_live_pids("0C,0D,05,42", pids, 16) == 4);
    assert(pids[0] == 0x0C && pids[1] == 0x0D && pids[2] == 0x05 && pids[3] == 0x42);
    assert(parse_live_pids("", pids, 16) == 0);
    assert(parse_live_pids(nullptr, pids, 16) == 0);
    assert(parse_live_pids(" 0c , 0d , 0a ", pids, 16) == 3);
    assert(pids[0] == 0x0C && pids[1] == 0x0D && pids[2] == 0x0A);
    assert(parse_live_pids("05,1FF,06", pids, 16) == 1);  // 1FF > 0xFF rejected
    assert(pids[0] == 0x05);
    assert(parse_live_pids("01,02,03,04,05", pids, 3) == 3);  // cap at max

    // request frames: mode 02 (PID + frame#) and mode 06 (MID)
    uint8_t freq[8], m6req[8];
    build_freeze_request(freq, 0x0C);
    assert(freq[0] == 3 && freq[1] == 0x02 && freq[2] == 0x0C && freq[3] == 0x00);
    build_mode6_request(m6req, 0x21);
    assert(m6req[0] == 2 && m6req[1] == 0x06 && m6req[2] == 0x21 && m6req[3] == 0);

    // payload normalisation: raw vs ISO-TP single-frame PCI
    {
        uint8_t rawf[8] = {0x41, 0x0C, 0x0C, 0xE8, 0, 0, 0, 0};
        uint8_t pcif[8] = {0x04, 0x41, 0x0C, 0x0C, 0xE8, 0, 0, 0};
        size_t n = 0;
        const uint8_t* p = obd_payload(rawf, 8, &n);
        assert(p == rawf && n == 8);
        p = obd_payload(pcif, 8, &n);
        assert(p == pcif + 1 && n == 4 && p[0] == 0x41);
        assert(obd_payload(nullptr, 8, &n) == nullptr && n == 0);
        assert(obd_payload(rawf, 8, nullptr) == rawf);

        // AUT-1572: malformed PCI rejected, never clamped/misparsed.
        uint8_t zero_len[8] = {0x00, 0x41, 0x0C, 0x0C, 0xE8, 0, 0, 0};
        uint8_t long_len[5] = {0x06, 0x41, 0x0C, 0x0C, 0xE8};
        uint8_t one_byte[1] = {0x04};
        assert(obd_payload(zero_len, 8, &n) == nullptr && n == 0);
        assert(obd_payload(long_len, sizeof long_len, &n) == nullptr && n == 0);
        assert(obd_payload(one_byte, 1, &n) == nullptr && n == 0);
        assert(obd_payload(zero_len, 0, &n) == nullptr && n == 0);  // empty frame
        uint8_t exact[5] = {0x04, 0x41, 0x0C, 0x0C, 0xE8};
        p = obd_payload(exact, sizeof exact, &n);
        assert(p == exact + 1 && n == 4);

        // AUT-1572: only ECUs 0x7E8-0x7EF are accepted as OBD responses.
        assert(obd_response_id_ok(0x7E8));
        assert(obd_response_id_ok(0x7EF));
        assert(!obd_response_id_ok(0x7E7));
        assert(!obd_response_id_ok(0x7F0));
        assert(!obd_response_id_ok(0x000));
        assert(!obd_response_id_ok(0x18DAF110));
    }

    // AUT-1572: BLE live stream requires an encrypted+bonded link; an unpaired
    // subscriber (encrypted=false, bonded=false) is never a notify target.
    assert(ble_live_link_ok(true, true));
    assert(!ble_live_link_ok(false, false));
    assert(!ble_live_link_ok(true, false));
    assert(!ble_live_link_ok(false, true));

    // live stream JSON
    {
        LivePids lp = {826, 75, 44, 50, 1234, 50, 25};
        char live[160];
        format_live_json(lp, live, sizeof live);
        assert(strcmp(live,
                      "{\"rpm\":826,\"speed\":75,\"coolant\":44,\"load\":50,"
                      "\"maf\":12.34,\"throttle\":50,\"iat\":25,"
                      "\"fuel\":0,\"timing\":0,\"voltage_mv\":0}") == 0);
    }

    // Mode 01 PID 0x01 readiness: MIL + DTC count + monitor bits
    {
        uint8_t f[8] = {0x41, 0x01, 0x81, 0x17, 0x67, 0x04, 0, 0};
        Readiness r;
        assert(parse_readiness_response(f, 8, &r));
        assert(r.mil && r.dtc_count == 1);
        assert(r.sup_cont == 0x07 && r.inc_cont == 0x01);  // misfire incomplete
        assert(!readiness_ready(r));
        assert(strcmp(monitor_state(true, true), "incomplete") == 0);
        assert(strcmp(monitor_state(true, false), "complete") == 0);
        assert(strcmp(monitor_state(false, true), "unsupported") == 0);

        char rj[512];
        format_readiness_json(r, rj, sizeof rj);
        assert(strstr(rj, "\"mil\":true") != NULL);
        assert(strstr(rj, "\"dtc_count\":1") != NULL);
        assert(strstr(rj, "\"ready\":false") != NULL);
        assert(strstr(rj, "\"misfire\":\"incomplete\"") != NULL);
        assert(strstr(rj, "\"o2_heater\":\"incomplete\"") != NULL);
        assert(strstr(rj, "\"evap\":\"complete\"") != NULL);
        assert(strstr(rj, "\"ac\":\"unsupported\"") != NULL);

        // PCI-prefixed frame, all supported monitors complete -> ready
        uint8_t okf[8] = {0x06, 0x41, 0x01, 0x00, 0x07, 0x67, 0x00, 0};
        assert(parse_readiness_response(okf, 8, &r));
        assert(!r.mil && r.dtc_count == 0 && readiness_ready(r));
        format_readiness_json(r, rj, sizeof rj);
        assert(strstr(rj, "\"ready\":true") != NULL);

        assert(!parse_readiness_response(f, 5, &r));  // truncated
        uint8_t wrong[8] = {0x41, 0x0C, 0, 0, 0, 0, 0, 0};
        assert(!parse_readiness_response(wrong, 8, &r));
        assert(!parse_readiness_response(nullptr, 8, &r));
        assert(!parse_readiness_response(f, 8, nullptr));
    }

    // Mode 02 freeze frame
    {
        FreezeFrame ff;
        memset(&ff, 0, sizeof ff);
        uint8_t fd[8] = {0x42, 0x02, 0x00, 0x03, 0x01, 0, 0, 0};
        assert(parse_freeze_pid(fd, 8, 0x02, &ff));
        assert((ff.flags & FF_HAS_DTC) && strcmp(ff.dtc, "P0301") == 0);
        uint8_t fr[8] = {0x42, 0x0C, 0x00, 0x0C, 0xE8, 0, 0, 0};
        assert(parse_freeze_pid(fr, 8, 0x0C, &ff) && ff.rpm == 826);
        uint8_t fs[5] = {0x42, 0x0D, 0x00, 0x4B, 0x00};
        assert(parse_freeze_pid(fs, 5, 0x0D, &ff) && ff.speed == 75);
        uint8_t fc[5] = {0x42, 0x05, 0x00, 0x54, 0x00};
        assert(parse_freeze_pid(fc, 5, 0x05, &ff) && ff.coolant == 44);
        uint8_t fl[5] = {0x42, 0x04, 0x00, 0x80, 0x00};
        assert(parse_freeze_pid(fl, 5, 0x04, &ff) && ff.load == 50);
        uint8_t fm[8] = {0x42, 0x10, 0x00, 0x04, 0xD2, 0, 0, 0};
        assert(parse_freeze_pid(fm, 8, 0x10, &ff) && ff.maf_x100 == 1234);
        uint8_t ft[5] = {0x42, 0x11, 0x00, 0x80, 0x00};
        assert(parse_freeze_pid(ft, 5, 0x11, &ff) && ff.throttle == 50);
        uint8_t fi[5] = {0x42, 0x0F, 0x00, 0x41, 0x00};  // 65 - 40 = 25 degC
        assert(parse_freeze_pid(fi, 5, 0x0F, &ff) && ff.intake_c == 25);
        assert(ff.flags == 0xFF);
        assert(!parse_freeze_pid(fr, 8, 0x0D, &ff));  // wrong pid
        assert(!parse_freeze_pid(nullptr, 8, 0x0C, &ff));
        uint8_t fu[8] = {0x42, 0x99, 0x00, 0, 0, 0, 0, 0};
        assert(!parse_freeze_pid(fu, 8, 0x99, &ff));  // unknown PID
        assert(!parse_freeze_pid(fu, 8, 0x99, nullptr));

        char fj[192];
        format_freeze_json(ff, fj, sizeof fj);
        assert(strcmp(fj,
                      "{\"valid\":true,\"dtc\":\"P0301\",\"rpm\":826,"
                      "\"speed\":75,\"coolant\":44,\"load\":50,"
                      "\"maf\":12.34,\"throttle\":50,\"iat\":25}") == 0);

        // PCI-prefixed freeze frame
        uint8_t fpc[8] = {0x05, 0x42, 0x02, 0x00, 0x03, 0x01, 0, 0};
        assert(is_valid_freeze_response(fpc, 0x02));
        assert(!is_valid_freeze_response(fpc, 0x0C));
        FreezeFrame ff2;
        memset(&ff2, 0, sizeof ff2);
        assert(parse_freeze_pid(fpc, 8, 0x02, &ff2));
        assert(strcmp(ff2.dtc, "P0301") == 0);

        // padding DTC pair 0000 is not stored
        memset(&ff2, 0, sizeof ff2);
        uint8_t fz[5] = {0x42, 0x02, 0x00, 0x00, 0x00};
        assert(!parse_freeze_pid(fz, 5, 0x02, &ff2));

        // cleared frame format
        FreezeFrame empty;
        memset(&empty, 0, sizeof empty);
        format_freeze_json(empty, fj, sizeof fj);
        assert(strstr(fj, "\"valid\":false") != NULL);
    }

    // Mode 06 on-board tests
    {
        uint8_t m6[8] = {0x46, 0x01, 0x8A, 0x12, 0x34, 0x56, 0x78, 0x00};
        assert(is_valid_mode6_response(m6, 0x01));
        assert(!is_valid_mode6_response(m6, 0x02));
        Mode6Test t;
        assert(parse_mode6_response(m6, 8, &t, 1) == 1);
        assert(t.mid == 0x01 && t.tid == 0x8A && t.value == 0x1234);
        assert(t.raw_len == 4 && t.raw[0] == 0x12 && t.raw[3] == 0x78);

        char mj[128];
        format_mode6_json(&t, 1, mj, sizeof mj);
        assert(strcmp(mj,
                      "[{\"mid\":1,\"tid\":138,\"value\":4660,"
                      "\"raw\":\"12345678\"}]") == 0);

        // PCI-prefixed frame
        uint8_t m6p[8] = {0x06, 0x46, 0x01, 0x8A, 0x12, 0x34, 0x56, 0x78};
        Mode6Test t2;
        assert(parse_mode6_response(m6p, 8, &t2, 1) == 1);
        assert(t2.mid == 0x01 && t2.tid == 0x8A && t2.value == 0x1234);
        assert(t2.raw_len == 3);

        // multi-frame first frame is ignored (no reassembly)
        uint8_t m6mf[8] = {0x10, 0x14, 0x46, 0x01, 0x8A, 0x12, 0x34, 0x56};
        assert(parse_mode6_response(m6mf, 8, &t, 1) == 0);
        assert(parse_mode6_response(m6, 8, nullptr, 0) == 0);
        uint8_t m6s[4] = {0x46, 0x01, 0x00, 0x00};
        assert(parse_mode6_response(m6s, sizeof m6s, &t, 1) == 0);  // short

        // empty and multi-record JSON
        format_mode6_json(nullptr, 0, mj, sizeof mj);
        assert(strcmp(mj, "[]") == 0);
        char tiny[8];
        assert(format_mode6_json(&t, 1, tiny, sizeof tiny) == 0);  // truncation
        assert(format_mode6_json(&t, 1, mj, 0) == 0);
        Mode6Test two[2] = {t, t2};
        format_mode6_json(two, 2, mj, sizeof mj);
        assert(strstr(mj, "},{") != NULL);
    }

    printf("all self-checks passed\n");
    return 0;
}
