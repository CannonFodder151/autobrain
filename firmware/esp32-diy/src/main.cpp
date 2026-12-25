// AutoBrain phone-free trip logger — ESP32 DIY board firmware (PoC).
//
// Deterministic-first design: hardware signals drive every decision.
//   1. Ignition detect   — CAN bus responses + ACC input pin
//   2. Trip capture      — OBD-II PIDs (RPM/speed) appended to LittleFS CSV
//   3. GPS position      — NEO-8M UART feed, lat/lon appended per row (route-on-map)
//   4. Low power         — deep sleep between probes (timer + ACC GPIO wake)
//   5. Sync              — BLE service exposes trip index (app pulls later)
//
// Wiring (see ../docs/obd2-dongle/01-bom.md):
//   TWAI TX=5 / RX=4  -> MCP2551/SN65HVD230 transceiver -> OBD-II 6/14
//   I2C SDA=21/SCL=22 -> DS3231 RTC (battery backed)
//   ACC=15            -> 12V ignition sense via divider (active HIGH)
//   GPS TX=17/RX=16   -> NEO-8M UART (9600 baud NMEA) + GPS_PWR_PIN gate
//                        (powered only while a trip is live)
//   VBUS/5V           -> 12V->5V DC-DC buck (always-on feed)

#include <Arduino.h>
#include "driver/twai.h"
#include "config.h"
#include "dtc.h"
#include "obd_diag.h"
#include "obd_pids.h"
#include "ev_pids.h"
#include "rtc_ds3231.h"
#include "trip_store.h"
#include "ble_sync.h"
#include "sleep_heuristics.h"
#include "power.h"
#include "gps_neo8m.h"
#include "wifi_cfg.h"
#include "wifi_upload.h"

using namespace autobrain;

static RtcDs3231 rtc;
static TripStore trips;
static BleSync ble;

// ---- EV profile + vehicle type (AUT-2702, AUT-2706) ----
static const EvProfile* g_ev_profile = nullptr;
static char g_ev_wmi[4] = "";
static uint8_t g_vehicle_type = 0;  // 0=unknown, 1=ICE, 2=EV, 3=HEV, 4=PHEV
static bool g_vehicle_type_classified = false;

static void select_ev_profile(const char* vin) {
    char wmi[4];
    if (autobrain::vin_wmi(vin, wmi)) {
        g_ev_profile = autobrain::ev_profile_for_wmi(wmi);
        snprintf(g_ev_wmi, sizeof g_ev_wmi, "%s", wmi);
        Serial.printf("EV profile: %s (%s)\n", g_ev_profile->make, wmi);
    } else {
        g_ev_profile = &autobrain::GENERIC_EV;
        Serial.println("VIN too short — falling back to generic EV profile");
    }
}

// AUT-2706: per-row EV mode classification (0=ICE/1=EV/2=HYBRID via RPM vs pack_current).
inline uint8_t classify_ev_mode(uint16_t rpm, int16_t pack_current_a) {
    if (rpm == 0 && pack_current_a != 0) return 1;   // EV
    if (rpm > 0 && pack_current_a != 0) return 2;    // HYBRID
    return 0;                                         // ICE
}

// AUT-2706: classify vehicle type from first trip's predominant ev_mode.
static void classify_vehicle_type(uint32_t trip_rows, uint32_t ev_mode_counts[3]) {
    if (g_vehicle_type_classified || trip_rows == 0) return;
    uint8_t dominant = 0;
    uint32_t max_count = 0;
    for (uint8_t m = 0; m < 3; m++) {
        if (ev_mode_counts[m] > max_count) {
            max_count = ev_mode_counts[m];
            dominant = m;
        }
    }
    if (dominant == 1) {
        g_vehicle_type = (g_ev_profile && strcmp(g_ev_profile->wmi, "GEN") != 0) ? 2 : 1;
    } else if (dominant == 2) {
        g_vehicle_type = 4;
    } else {
        g_vehicle_type = 1;
    }
    g_vehicle_type_classified = true;
    Serial.printf("Vehicle type: %u (rows=%u)\n", g_vehicle_type, trip_rows);
}

// ---------- CAN ----------
static bool can_ok = false;

// Mode-22 OBD request; true on a valid 0x7E8 response within window.
static bool pid_request_m22(uint16_t pid, uint8_t out[8], uint32_t timeout_ms = 80) {
    if (!can_ok) return false;
    uint8_t req[8];
    autobrain::build_mode22_request(req, pid);
    twai_message_t msg = {};
    msg.identifier = 0x7DF;
    msg.data_length_code = 8;
    memcpy(msg.data, req, 8);
    if (twai_transmit(&msg, pdMS_TO_TICKS(20)) != ESP_OK) return false;
    uint32_t end = millis() + timeout_ms;
    while ((int32_t)(end - millis()) > 0) {
        twai_message_t rx;
        if (twai_receive(&rx, pdMS_TO_TICKS(10)) != ESP_OK) continue;
        if (autobrain::obd_response_id_ok(rx.identifier) &&
            rx.data_length_code >= 3 &&
            autobrain::is_valid_mode22_response(rx.data, pid)) {
            memcpy(out, rx.data, 8);
            return true;
        }
    }
    return false;
}

// Pull the four EV channels for the active profile.
static bool ev_read_pack(int32_t out[4]) {
    if (!g_ev_profile) return false;
    uint8_t resp[8];
    bool ok = false;
    ok |= pid_request_m22(g_ev_profile->soc_pct.pid, resp);
    out[EV_CH_SOC] = ok ? ev_decode_value(resp, EV_CH_SOC) : 0;
    ok |= pid_request_m22(g_ev_profile->pack_v.pid, resp);
    out[EV_CH_PACK_V] = ok ? ev_decode_value(resp, EV_CH_PACK_V) : 0;
    ok |= pid_request_m22(g_ev_profile->pack_i.pid, resp);
    out[EV_CH_PACK_I] = ok ? ev_decode_value(resp, EV_CH_PACK_I) : 0;
    ok |= pid_request_m22(g_ev_profile->pack_temp.pid, resp);
    out[EV_CH_PACK_TEMP] = ok ? ev_decode_value(resp, EV_CH_PACK_TEMP) : 0;
    return ok;
}

static void can_init() {
    twai_general_config_t g = TWAI_GENERAL_CONFIG_DEFAULT(
        (gpio_num_t)CAN_TX_PIN, (gpio_num_t)CAN_RX_PIN, TWAI_MODE_NORMAL);
    g.intr_flags = ESP_INTR_FLAG_LEVEL1;
    twai_timing_config_t t = TWAI_TIMING_CONFIG_500KBITS();  // OBD-II standard CAN
    twai_filter_config_t f = TWAI_FILTER_CONFIG_ACCEPT_ALL();
    if (twai_driver_install(&g, &t, &f) == ESP_OK &&
        twai_start() == ESP_OK) {
        can_ok = true;
    }
}

// Request one mode-01 PID; true on a valid 0x7E8 response within window.
static bool pid_request(uint8_t pid, uint8_t out[8], uint32_t timeout_ms = 80) {
    uint8_t req[8];
    build_pid_request(req, pid);
    twai_message_t msg = {};
    msg.identifier = 0x7DF;
    msg.data_length_code = 8;
    memcpy(msg.data, req, 8);
    if (twai_transmit(&msg, pdMS_TO_TICKS(20)) != ESP_OK) return false;

    uint32_t end = millis() + timeout_ms;
    while ((int32_t)(end - millis()) > 0) {
        twai_message_t rx;
        if (twai_receive(&rx, pdMS_TO_TICKS(10)) != ESP_OK) continue;
        if (!autobrain::obd_response_id_ok(rx.identifier)) continue;
        size_t plen = 0;
        const uint8_t* p =
            autobrain::obd_payload(rx.data, rx.data_length_code, &plen);
        if (!p || plen < 3) continue;
        if (p[0] == 0x41 && p[1] == pid) {
            memcpy(out, p, plen > 8 ? 8 : plen);
            return true;
        }
    }
    return false;
}

// Mode 01 PID 0x2F: fuel level for PHEVs (AUT-2706).
static bool fuel_level_read(uint8_t out[8]) {
    return pid_request(0x2F, out, 60);
}

// Generic 11-bit OBD request for modes 01/02/06. Normalises the response
// (PCI-prefixed or raw) to payload bytes starting at the service byte.
static bool obd_request(uint8_t service, uint8_t pid, uint8_t extra,
                        uint8_t out[8], size_t* out_len, uint32_t timeout_ms = 100) {
    if (!can_ok) return false;
    uint8_t req[8] = {0};
    req[0] = (service == 0x02) ? 3 : 2;
    req[1] = service;
    req[2] = pid;
    if (service == 0x02) req[3] = extra;
    twai_message_t msg = {};
    msg.identifier = 0x7DF;
    msg.data_length_code = 8;
    memcpy(msg.data, req, 8);
    if (twai_transmit(&msg, pdMS_TO_TICKS(20)) != ESP_OK) return false;
    uint32_t end = millis() + timeout_ms;
    while ((int32_t)(end - millis()) > 0) {
        twai_message_t rx;
        if (twai_receive(&rx, pdMS_TO_TICKS(10)) != ESP_OK) continue;
        if (!autobrain::obd_response_id_ok(rx.identifier)) continue;
        size_t plen = 0;
        const uint8_t* p =
            autobrain::obd_payload(rx.data, rx.data_length_code, &plen);
        if (!p || plen < 2) continue;
        if (p[0] == (uint8_t)(service + 0x40) && p[1] == pid) {
            if (plen > 8) plen = 8;
            memcpy(out, p, plen);
            if (out_len) *out_len = plen;
            return true;
        }
    }
    return false;
}

// Probe window: count valid responses + ACC. Bus "alive" = ignition on.
static bool ignition_on(uint32_t probe_ms, uint32_t* responses_out) {
    bool acc = digitalRead(ACC_PIN) == HIGH;
    uint32_t responses = 0;
    if (can_ok) {
        uint8_t resp[8];
        uint32_t end = millis() + probe_ms;
        while ((int32_t)(end - millis()) > 0) {
            if (pid_request(0x0C, resp)) responses++;
            delay(30);
        }
    }
    if (responses_out) *responses_out = responses;
    return acc || bus_active(responses, false, PROBE_REQUIRED_FRAMES);
}

// ---------- DTC read / clear (AUT-1573) ----------
// Snapshot of the ECU's stored codes, refreshed while driving and persisted
// to /dtc/current.txt so the app can pull it over BLE or WiFi at any time.
static char dtc_codes[16][6];
static size_t dtc_n = 0;
static bool dtc_valid = false;   // true once the ECU answered a mode-03

// AUT-441: diagnostic snapshots persisted to LittleFS and served over BLE.
static const char* DIAG_FREEZE_PATH = "/diag/freeze.json";
static const char* DIAG_READINESS_PATH = "/diag/readiness.json";
static const char* DIAG_MODE6_PATH = "/diag/mode6.json";
static const size_t MODE6_MAX = 8;
static autobrain::Readiness g_readiness;
static char g_readiness_json[512] = "";
static bool g_readiness_valid = false;
static autobrain::FreezeFrame g_freeze;
static char g_freeze_json[192] = "";
static bool g_freeze_valid = false;
static autobrain::Mode6Test g_mode6[MODE6_MAX];
static size_t g_mode6_n = 0;
static char g_mode6_json[512] = "[]";

static void dtc_store_save() {
    File f = LittleFS.open("/dtc/current.txt", FILE_WRITE);
    if (!f) return;
    for (size_t i = 0; i < dtc_n; i++) {
        f.print(dtc_codes[i]);
        f.print("\n");
    }
    f.close();
}

static String dtc_text() {
    String s;
    for (size_t i = 0; i < dtc_n; i++) {
        s += dtc_codes[i];
        s += "\n";
    }
    return s;
}

// One mode-03 exchange: refreshes the snapshot. True when the ECU answered.
static bool dtc_read_now() {
    if (!can_ok) return false;
    uint8_t req[8], resp[8];
    build_dtc_request(req, 0x03);
    twai_message_t msg = {};
    msg.identifier = 0x7DF;
    msg.data_length_code = 8;
    memcpy(msg.data, req, 8);
    if (twai_transmit(&msg, pdMS_TO_TICKS(20)) != ESP_OK) return false;
    uint32_t end = millis() + 120;
    while ((int32_t)(end - millis()) > 0) {
        twai_message_t rx;
        if (twai_receive(&rx, pdMS_TO_TICKS(10)) != ESP_OK) continue;
        if (autobrain::obd_response_id_ok(rx.identifier) &&
            rx.data_length_code >= 3 && rx.data[1] == 0x43) {
            dtc_n = parse_dtc_response(rx.data, rx.data_length_code, dtc_codes, 16);
            dtc_valid = true;
            return true;
        }
    }
    return false;
}

static void freeze_clear();

// BLE "clear" hook: mode 04 erases stored codes + turns off the MIL.
static const char* dtc_clear_now() {
    if (!can_ok) return "err:no can bus";
    uint8_t req[8];
    build_dtc_request(req, 0x04);
    twai_message_t msg = {};
    msg.identifier = 0x7DF;
    msg.data_length_code = 8;
    memcpy(msg.data, req, 8);
    if (twai_transmit(&msg, pdMS_TO_TICKS(20)) != ESP_OK) return "err:bus busy";
    uint32_t end = millis() + 120;
    while ((int32_t)(end - millis()) > 0) {
        twai_message_t rx;
        if (twai_receive(&rx, pdMS_TO_TICKS(10)) != ESP_OK) continue;
        if (autobrain::obd_response_id_ok(rx.identifier) &&
            rx.data_length_code >= 2 && rx.data[1] == 0x44) {
            dtc_n = 0;
            dtc_valid = true;
            dtc_store_save();
            ble.publishDtc("");
            freeze_clear();  // mode 04 also clears freeze frame data
            return "ok";
        }
    }
    return "err:ecu did not confirm";
}

// ---------- Live/diagnostic snapshots (AUT-441) ----------
static void diag_write_file(const char* path, const char* text) {
    File f = LittleFS.open(path, FILE_WRITE);
    if (!f) return;
    f.print(text);
    f.close();
}

static bool diag_read_file(const char* path, char* buf, size_t n) {
    File f = LittleFS.open(path, "r");
    if (!f) return false;
    size_t used = 0;
    while (f.available() && used + 1 < n) {
        int c = f.read();
        if (c < 0) break;
        if (c == '\n' || c == '\r') continue;  // snapshots are one line
        buf[used++] = (char)c;
    }
    buf[used] = '\0';
    f.close();
    return used > 0;
}

static void freeze_clear() {
    memset(&g_freeze, 0, sizeof g_freeze);
    autobrain::format_freeze_json(g_freeze, g_freeze_json, sizeof g_freeze_json);
    g_freeze_valid = false;
    LittleFS.remove(DIAG_FREEZE_PATH);
    ble.publishFreeze("");
}

// Mode 01 PID 0x01 readiness monitors (smog check).
static bool readiness_read_now() {
    uint8_t resp[8];
    size_t len = 0;
    if (!obd_request(0x01, 0x01, 0, resp, &len, 120)) return false;
    autobrain::Readiness r;
    if (!autobrain::parse_readiness_response(resp, len, &r)) return false;
    g_readiness = r;
    autobrain::format_readiness_json(g_readiness, g_readiness_json,
                                     sizeof g_readiness_json);
    g_readiness_valid = true;
    diag_write_file(DIAG_READINESS_PATH, g_readiness_json);
    ble.publishReadiness(g_readiness_json);
    return true;
}

// Mode 02 freeze frame: DTC that triggered it + captured PIDs.
static bool freeze_read_now() {
    autobrain::FreezeFrame ff;
    memset(&ff, 0, sizeof ff);
    uint8_t resp[8];
    size_t len = 0;
    bool any = false;
    if (obd_request(0x02, 0x02, 0x00, resp, &len, 120) &&
        autobrain::parse_freeze_pid(resp, len, 0x02, &ff))
        any = true;
    static const uint8_t pids[] = {0x04, 0x05, 0x0C, 0x0D, 0x0F, 0x10, 0x11};
    for (uint8_t pid : pids) {
        if (obd_request(0x02, pid, 0x00, resp, &len, 120) &&
            autobrain::parse_freeze_pid(resp, len, pid, &ff))
            any = true;
    }
    if (!any) return false;
    g_freeze = ff;
    autobrain::format_freeze_json(g_freeze, g_freeze_json, sizeof g_freeze_json);
    g_freeze_valid = true;
    diag_write_file(DIAG_FREEZE_PATH, g_freeze_json);
    ble.publishFreeze(g_freeze_json);
    return true;
}

// Mode 06 on-board monitoring tests where the ECU answers.
static bool mode6_read_now() {
    static const uint8_t mids[] = {0x01, 0x02, 0x03, 0x04, 0x05, 0x06,
                                   0x08, 0x09, 0x21, 0x41, 0x42, 0x44,
                                   0x45, 0x46};
    size_t count = 0;
    uint8_t resp[8];
    size_t len = 0;
    for (uint8_t mid : mids) {
        if (count >= MODE6_MAX) break;
        if (!obd_request(0x06, mid, 0, resp, &len, 80)) continue;
        autobrain::Mode6Test t;
        if (autobrain::parse_mode6_response(resp, len, &t, 1))
            g_mode6[count++] = t;
    }
    if (count == 0) return false;
    g_mode6_n = count;
    autobrain::format_mode6_json(g_mode6, g_mode6_n, g_mode6_json,
                                 sizeof g_mode6_json);
    diag_write_file(DIAG_MODE6_PATH, g_mode6_json);
    ble.publishMode6(g_mode6_json);
    return true;
}

// ---------- GPS (NEO-8M, UART2) ----------
static GpsNeo8M gps;

// Power the module + start the UART. Called only at trip start: GPS is off
// during sleep and boot-while-parked, so its ~60-70 mA acquisition draw never
// taxes the battery (see docs/auto-sleep.md).
static void gps_start() {
    gps.begin();
    gps_power(true);
    Serial.println("GPS powered — wait for fix (antenna near window)");
}

// ---------- Trip loop ----------
static void run_trip() {
    char stamp[24];
    rtc.stamp(stamp, sizeof stamp);
    if (!trips.beginTrip(stamp)) {
        Serial.println("ERR: cannot open trip file");
        return;
    }
    ble.begin(APP_NAME);  // BLE radio only while capturing — off during sleep/probes
    ble.publishTrips(trips.index());
    if (dtc_valid) ble.publishDtc(dtc_text());
    if (g_freeze_valid) ble.publishFreeze(g_freeze_json);
    if (g_readiness_valid) ble.publishReadiness(g_readiness_json);
    ble.publishMode6(g_mode6_json);
    gps_start();

    // AUT-2706: select EV profile from VIN (provisioned over BLE).
    Preferences prefs;
    WifiCfg cfg;
    wifi_cfg_load(cfg, prefs);
    if (cfg.vin[0] && g_ev_profile == nullptr) {
        select_ev_profile(cfg.vin);
    }
    // AUT-748: apply live-stream defaults, then honor the provisioned PID set/rate.
    live_config_defaults(cfg);
    uint8_t stream_pids[16];
    size_t stream_n = parse_live_pids(cfg.live_pids, stream_pids, 16);
    uint32_t sample_ms = cfg.live_rate_ms ? cfg.live_rate_ms : SAMPLE_MS;

    // AUT-441: capture diagnostic snapshots while the ECU is awake.
    if (dtc_read_now()) {
        dtc_store_save();
        ble.publishDtc(dtc_text());
        if (dtc_n > 0) freeze_read_now();
    }
    readiness_read_now();
    mode6_read_now();

    uint32_t quiet = 0;
    uint32_t rows = 0;
    uint32_t ev_mode_counts[3] = {0, 0, 0};  // ICE/EV/HYBRID counts (AUT-2706)
    uint32_t odo_km = 0;
    while (true) {
        gps.update();                       // drain NMEA, refresh fix state
        int32_t lat = gps.lat(), lon = gps.lon();
        bool gps_moving = gps.moving();     // fix + speed: phone-dead movement
        bool any = false;
        if (can_ok) {
            uint8_t rpm[8], spd[8], fuel[8];
            bool have_rpm = pid_request(0x0C, rpm);
            bool have_spd = pid_request(0x0D, spd);
            bool acc = digitalRead(ACC_PIN) == HIGH;

            // AUT-2706: EV pack + fuel level (PHEV).
            int32_t ev_vals[4] = {0};
            bool have_ev = g_ev_profile && ev_read_pack(ev_vals);
            bool have_fuel = fuel_level_read(fuel);

            uint16_t rpm_val = have_rpm ? pid_rpm(rpm[2], rpm[3]) : 0;
            uint8_t speed_val = have_spd ? pid_speed(spd[2]) : 0;
            int16_t pack_a = (int16_t)(have_ev ? ev_vals[EV_CH_PACK_I] : 0);
            uint8_t ev_mode = have_ev ? classify_ev_mode(rpm_val, pack_a) : 0;

            // AUT-748: stream the provisioned PID set (defaults if unset) at the
            // provisioned rate. Each PID that answers is folded into the live
            // snapshot; non-responders keep their default (zero) value.
            autobrain::LivePids live = {};
            live.rpm = rpm_val;
            live.speed = speed_val;
            bool streamed = false;
            if (stream_n > 0) {
                for (size_t i = 0; i < stream_n; i++) {
                    uint8_t pid = stream_pids[i];
                    uint8_t resp[8];
                    if (!pid_request(pid, resp)) continue;
                    streamed = true;
                    switch (pid) {
                        case 0x0C: live.rpm = pid_rpm(resp[2], resp[3]); break;
                        case 0x0D: live.speed = pid_speed(resp[2]); break;
                        case 0x05: live.coolant = pid_coolant(resp[2]); break;
                        case 0x04: live.load = pid_load(resp[2]); break;
                        case 0x10: live.maf_x100 = pid_maf_x100(resp[2], resp[3]); break;
                        case 0x11: live.throttle = pid_throttle(resp[2]); break;
                        case 0x0F: live.intake_c = pid_intake_temp(resp[2]); break;
                        case 0x2F: live.fuel = pid_fuel(resp[2]); break;
                        case 0x0E: live.timing_deg = pid_timing_deg(resp[2]); break;
                        case 0x42: live.voltage_mv = pid_voltage_mv(resp[2], resp[3]); break;
                        default: break;
                    }
                }
            }
            if (streamed) {
                char stream[128];
                autobrain::format_live_json(live, stream, sizeof stream);
                ble.publishLive(stream);
            }

            if (have_rpm || have_spd || acc || gps_moving || have_fuel) {
                char row[96];
                format_trip_row(row, sizeof row, rtc.unixTime(),
                                rpm_val, speed_val,
                                live.coolant, live.throttle, lat, lon,
                                (uint8_t)(have_ev ? ev_vals[EV_CH_SOC] / 100 : 0),
                                (uint16_t)(have_ev ? ev_vals[EV_CH_PACK_V] / 100 : 0),
                                pack_a,
                                (int8_t)(have_ev ? ev_vals[EV_CH_PACK_TEMP] / 100 : 0),
                                odo_km, ev_mode);
                trips.appendRow(row);
                any = true;
                if (ev_mode < 3) ev_mode_counts[ev_mode]++;
                // Refresh the stored-code snapshot periodically while the
                // bus is alive (AUT-1573) — codes are unreadable once the
                // engine is off, so this window is the only chance.
                if (++rows % DTC_POLL_ROWS == 0) {
                    if (dtc_read_now()) {
                        dtc_store_save();
                        ble.publishDtc(dtc_text());
                        if (dtc_n > 0) freeze_read_now();
                    }
                    readiness_read_now();
                }
            }
        } else if (digitalRead(ACC_PIN) == HIGH || gps_moving) {
            // CAN absent: ACC-only / GPS-movement heartbeat rows.
            char row[64];
            format_trip_row(row, sizeof row, rtc.unixTime(), 0, 0, 0, 0, lat, lon);
            trips.appendRow(row);
            any = true;
        }

        // AUT-1600: bench telemetry for soak capture (heap, LittleFS, drops, rows).
        Serial.printf("DIAG heap=%u lfs_used=%u lfs_total=%u dropped=%u csv_rows=%u\n",
                      (unsigned)ESP.getFreeHeap(),
                      (unsigned)LittleFS.usedBytes(),
                      (unsigned)LittleFS.totalBytes(),
                      (unsigned)ble.droppedNotifies(), (unsigned)rows);

        // Trip-gating invariant (sleep_heuristics.h): any activity resets the
        // quiet window, so sleep only becomes eligible between trips.
        quiet = next_quiet(quiet, any, sample_ms);
        if (should_sleep(quiet, TRIP_END_MS)) break;  // sustained silence => engine off
        delay(sample_ms);
    }

    // AUT-2706: classify vehicle type on first trip; persist on WiFi upload.
    classify_vehicle_type(rows, ev_mode_counts);

    if (trips.endTrip()) {
        trips.refreshIndex();
        ble.publishTrips(trips.index());
        // Offline-first: the completed trip is on flash and queued for the
        // WiFi upload (done once, after run_trip, in setup()). It stays queued
        // if WiFi is out of range — next boot/drive re-tries, idempotently.
        wifi_upload_trip_from_stamp(stamp);
    }
}

// Attempt to upload queued trips (also used to drain before the next drive).
// Bounded window + exponential backoff; failures keep the queue on disk.
static void wifi_upload_opportunity(uint32_t window_ms) {
    Preferences prefs;
    WifiCfg cfg;
    wifi_cfg_load(cfg, prefs);
    if (!cfg.enabled) return;
    ble.wifi_window(true);  // free the radio for STA (BLE server stays up)
    WifiUploader up;
    uint32_t w0 = millis();
    int attempt = 0;
    while (millis() - w0 < window_ms && attempt < MAX_UPLOAD_ATTEMPTS) {
        up.connect(cfg, WIFI_CONNECT_MS);
        if (up.uploadAll(cfg) > 0) break;       // acked everything or partial
        String q = wifi_load_queue();
        if (q.length() == 0) break;             // nothing left to send
        delay(backoff_delay_ms(attempt++, WIFI_BACKOFF_BASE_MS, WIFI_BACKOFF_CAP_MS));
        up.disconnect();
    }
    // AUT-2706: push vehicle type classification to backend after trip upload.
    if (g_vehicle_type_classified && cfg.enabled && WiFi.status() == WL_CONNECTED) {
        char body[128];
        snprintf(body, sizeof body,
                 "{\"device_id\":\"%s\",\"vehicle_type\":%u,\"vin\":\"%s\"}",
                 cfg.device_id, g_vehicle_type, cfg.vin[0] ? cfg.vin : "");
        if (up.uploadVehicleType(cfg, body)) {
            Serial.printf("Vehicle type %u persisted to backend\n", g_vehicle_type);
        }
    }

    // AUT-1573: push the latest DTC snapshot once trips are drained. Only
    // when the ECU actually answered this session — never wipe app-side codes
    // because a parked board had no bus to ask.
    if (dtc_valid && WiFi.status() == WL_CONNECTED) {
        File f = LittleFS.open("/dtc/current.txt", "r");
        String lines = f ? f.readString() : String();
        if (f) f.close();
        char body[512];
        dtc_body_json(lines.c_str(), body, sizeof body);
        if (!up.uploadCodes(cfg, body)) Serial.println("WIFI codes push failed");
    }
    if (WiFi.status() == WL_CONNECTED) up.disconnect();
    ble.wifi_window(false);  // advertising resumes for the app
}

// ---------- Setup ----------
void setup() {
    Serial.begin(115200);
    delay(200);

    Serial.printf("%s v%s boot — wake cause: %s\n", APP_NAME, APP_VERSION,
                  autobrain::wake_cause_str());
    Serial.printf("BOOT reset_reason=%d\n", (int)esp_reset_reason());

    pinMode(ACC_PIN, INPUT_PULLDOWN);
    can_standby(false);  // transceiver back to high-speed mode before probing

    if (!rtc.begin(Wire, I2C_SDA_PIN, I2C_SCL_PIN)) {
        Serial.println("WARN: DS3231 not found — timestamps will be 0");
    }
    trips.begin();
    LittleFS.mkdir("/dtc");
    LittleFS.mkdir("/diag");
    // Load the last snapshot so the app can read/clear codes even parked.
    if (LittleFS.exists("/dtc/current.txt")) {
        File f = LittleFS.open("/dtc/current.txt", "r");
        while (f && f.available() && dtc_n < 16) {
            String line = f.readStringUntil('\n');
            line.trim();
            if (line.length() == 5) {
                snprintf(dtc_codes[dtc_n], 6, "%s", line.c_str());
                dtc_n++;
                dtc_valid = true;
            }
        }
        if (f) f.close();
    }
    // AUT-441: load persisted freeze/readiness/Mode 6 snapshots for app sync.
    if (diag_read_file(DIAG_FREEZE_PATH, g_freeze_json, sizeof g_freeze_json))
        g_freeze_valid = true;
    if (diag_read_file(DIAG_READINESS_PATH, g_readiness_json,
                       sizeof g_readiness_json))
        g_readiness_valid = true;
    diag_read_file(DIAG_MODE6_PATH, g_mode6_json, sizeof g_mode6_json);
    g_dtc_clear_hook = dtc_clear_now;
    can_init();
    // GPS is intentionally not started here: it is powered up (gps_start) only
    // once a trip begins, so the module draws nothing while parked or probing.

    Preferences prefs;
    WifiCfg cfg;
    wifi_cfg_load(cfg, prefs);
    if (cfg.enabled) {
        // WiFi configured: drain any queued trips before probing (failures
        // from a previous drive queue for THIS boot).
        if (wifi_load_queue().length() > 0) {
            Serial.println("wifi upload: draining queue at boot");
            wifi_upload_opportunity(UPLOAD_BOOT_MS);
        }
    } else if (digitalRead(ACC_PIN) == LOW) {
        // First-time setup: car parked, no WiFi config yet — expose a BLE
        // provisioning window so the app can push SSID/pass/API key/device id.
        // Cancelled early if config arrives (checked each loop).
        Serial.println("wifi not configured — BLE provisioning window open");
        ble.begin(APP_NAME);
        ble.publishDtc(dtc_text());
        if (g_freeze_valid) ble.publishFreeze(g_freeze_json);
        if (g_readiness_valid) ble.publishReadiness(g_readiness_json);
        ble.publishMode6(g_mode6_json);
        uint32_t w0 = millis();
        while (millis() - w0 < PROVISION_WINDOW_MS) {
            Preferences chk;
            WifiCfg chkc;
            wifi_cfg_load(chkc, chk);
            if (chkc.enabled) break;
            delay(200);
        }
    }

    Serial.printf("%s v%s boot — probing ignition...\n", APP_NAME, APP_VERSION);
    if (ignition_on(IGNITION_PROBE_MS, nullptr)) {
        Serial.println("ignition ON — capturing trip");
        run_trip();
        Serial.println("trip ended — WiFi upload window");
        wifi_upload_opportunity(UPLOAD_WINDOW_MS);
        Serial.println("upload done — sleeping");
    } else {
        Serial.println("ignition OFF — sleeping");
    }
    autobrain::sleep_until_ignition();
}

void loop() {}  // unused; setup() deep-sleeps or loops in run_trip
