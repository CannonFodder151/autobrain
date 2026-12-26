#pragma once

#include <stdint.h>
#include <stdio.h>
#include <string.h>

#include "dtc.h"
#include "obd_pids.h"

// AUT-441 (AUT-422 firmware): live PID stream, Mode 02 freeze frame,
// Mode 01 PID 0x01 readiness monitors and Mode 06 on-board test results.
// Pure, host-testable: no Arduino/ESP-IDF includes.
namespace autobrain {

// ---- extended mode-01 PID math ----
// Engine load PID 0x04: A * 100 / 255 %.
inline uint8_t pid_load(uint8_t a) {
    return (uint8_t)((uint16_t)a * 100 / 255);
}

// MAF PID 0x10: ((A*256)+B)/100 g/s, kept in hundredths (x100) for exact BLE.
inline uint16_t pid_maf_x100(uint8_t a, uint8_t b) {
    return (uint16_t)(((uint16_t)a << 8) | b);
}

// Intake air temperature PID 0x0F: A - 40 degC (same encoding as coolant).
inline int8_t pid_intake_temp(uint8_t a) {
    return (int8_t)(a - 40);
}

// ---- request builders ----
// Mode 02 request: 3 data bytes (service, PID, frame number; 0 = first).
inline void build_freeze_request(uint8_t frame[8], uint8_t pid, uint8_t frame_no = 0) {
    memset(frame, 0, 8);
    frame[0] = 0x03;  // PCI: 3 data bytes follow
    frame[1] = 0x02;  // service 02: freeze frame data
    frame[2] = pid;
    frame[3] = frame_no;
}

// Mode 06 request: 2 data bytes (service, MID).
inline void build_mode6_request(uint8_t frame[8], uint8_t mid) {
    memset(frame, 0, 8);
    frame[0] = 0x02;
    frame[1] = 0x06;
    frame[2] = mid;
}

// OBD CAN responses reach the TWAI layer either with a 1-byte ISO-TP
// single-frame PCI prefix (real ECU frames) or raw (the existing mode-01
// host self-check convention). Normalise to the payload starting at the
// service byte. Multi-frame PCI (high nibble 1/2) is not reassembled: it is
// passed through unchanged and fails the service-byte check.
inline const uint8_t* obd_payload(const uint8_t* d, size_t len, size_t* out_len) {
    if (out_len) *out_len = 0;
    if (!d || len == 0) return nullptr;
    if ((d[0] & 0xF0) == 0) {
        // AUT-1572: a single-frame PCI must declare 1..len-1 payload bytes;
        // reject malformed lengths instead of clamping and misparsing.
        if (len < 2) return nullptr;
        size_t n = d[0] & 0x0F;
        if (n == 0 || n > len - 1) return nullptr;
        if (out_len) *out_len = n;
        return d + 1;
    }
    if (out_len) *out_len = len;
    return d;
}

// AUT-1572: OBD-II 11-bit ECU responses come only from 0x7E8-0x7EF.
inline bool obd_response_id_ok(uint32_t can_id) {
    return can_id >= 0x7E8 && can_id <= 0x7EF;
}

inline bool is_valid_freeze_response(const uint8_t* d, uint8_t pid) {
    size_t n = 0;
    const uint8_t* p = obd_payload(d, 8, &n);
    return p && n >= 3 && p[0] == 0x42 && p[1] == pid;
}

inline bool is_valid_mode6_response(const uint8_t* d, uint8_t mid) {
    size_t n = 0;
    const uint8_t* p = obd_payload(d, 8, &n);
    return p && n >= 3 && p[0] == 0x46 && p[1] == mid;
}

// ---- live PID snapshot ----
struct LivePids {
    uint16_t rpm;
    uint8_t speed;
    int8_t coolant;
    uint8_t load;
    uint16_t maf_x100;
    uint8_t throttle;
    int8_t intake_c;
    uint8_t fuel;        // PID 0x2F, %
    int8_t timing_deg;   // PID 0x0E, degrees BTDC
    uint16_t voltage_mv; // PID 0x42, millivolts
};

inline int format_live_json(const LivePids& p, char* out, size_t n) {
    return snprintf(out, n,
                    "{\"rpm\":%u,\"speed\":%u,\"coolant\":%d,\"load\":%u,"
                    "\"maf\":%u.%02u,\"throttle\":%u,\"iat\":%d,"
                    "\"fuel\":%u,\"timing\":%d,\"voltage_mv\":%u}",
                    (unsigned)p.rpm, (unsigned)p.speed, (int)p.coolant,
                    (unsigned)p.load, (unsigned)(p.maf_x100 / 100),
                    (unsigned)(p.maf_x100 % 100), (unsigned)p.throttle,
                    (int)p.intake_c, (unsigned)p.fuel, (int)p.timing_deg,
                    (unsigned)p.voltage_mv);
}

// ---- Mode 01 PID 0x01 readiness monitors ----
// Response bytes A B C D:
//   A: bit7 MIL, bits0-6 stored DTC count
//   B: bits0-2 continuous monitors supported (misfire, fuel, components),
//      bits4-6 same monitors incomplete
//   C: non-continuous monitors supported:
//      bit0 EGR/VVT, bit1 O2 sensor, bit2 O2 heater, bit3 A/C refrigerant,
//      bit4 secondary air, bit5 EVAP, bit6 catalyst, bit7 heated catalyst
//   D: same bit layout as C, bit set = monitor incomplete this cycle
struct Readiness {
    bool mil;
    uint8_t dtc_count;
    uint8_t sup_cont;
    uint8_t inc_cont;
    uint8_t sup_non;
    uint8_t inc_non;
};

inline bool parse_readiness_response(const uint8_t* raw, size_t len, Readiness* r) {
    if (!r) return false;
    memset(r, 0, sizeof *r);
    size_t plen = 0;
    const uint8_t* p = obd_payload(raw, len, &plen);
    if (!p || plen < 6 || p[0] != 0x41 || p[1] != 0x01) return false;
    uint8_t a = p[2], b = p[3], c = p[4], d = p[5];
    r->mil = (a & 0x80) != 0;
    r->dtc_count = a & 0x7F;
    r->sup_cont = b & 0x07;
    r->inc_cont = (uint8_t)((b >> 4) & 0x07);
    r->sup_non = c;
    r->inc_non = d;
    return true;
}

// All supported monitors complete this driving cycle (smog-ready).
inline bool readiness_ready(const Readiness& r) {
    return (r.sup_cont & r.inc_cont) == 0 && (r.sup_non & r.inc_non) == 0;
}

inline const char* monitor_state(bool supported, bool incomplete) {
    if (!supported) return "unsupported";
    return incomplete ? "incomplete" : "complete";
}

inline int format_readiness_json(const Readiness& r, char* out, size_t n) {
    return snprintf(
        out, n,
        "{\"mil\":%s,\"dtc_count\":%u,\"ready\":%s,"
        "\"continuous\":{\"misfire\":\"%s\",\"fuel_system\":\"%s\",\"components\":\"%s\"},"
        "\"non_continuous\":{\"egr\":\"%s\",\"o2_sensor\":\"%s\",\"o2_heater\":\"%s\","
        "\"ac\":\"%s\",\"secondary_air\":\"%s\",\"evap\":\"%s\",\"catalyst\":\"%s\","
        "\"heated_catalyst\":\"%s\"}}",
        r.mil ? "true" : "false", (unsigned)r.dtc_count,
        readiness_ready(r) ? "true" : "false",
        monitor_state(r.sup_cont & 0x01, r.inc_cont & 0x01),
        monitor_state(r.sup_cont & 0x02, r.inc_cont & 0x02),
        monitor_state(r.sup_cont & 0x04, r.inc_cont & 0x04),
        monitor_state(r.sup_non & 0x01, r.inc_non & 0x01),
        monitor_state(r.sup_non & 0x02, r.inc_non & 0x02),
        monitor_state(r.sup_non & 0x04, r.inc_non & 0x04),
        monitor_state(r.sup_non & 0x08, r.inc_non & 0x08),
        monitor_state(r.sup_non & 0x10, r.inc_non & 0x10),
        monitor_state(r.sup_non & 0x20, r.inc_non & 0x20),
        monitor_state(r.sup_non & 0x40, r.inc_non & 0x40),
        monitor_state(r.sup_non & 0x80, r.inc_non & 0x80));
}

// ---- Mode 02 freeze frame ----
enum {
    FF_HAS_DTC      = 1 << 0,
    FF_HAS_RPM      = 1 << 1,
    FF_HAS_SPEED    = 1 << 2,
    FF_HAS_COOLANT  = 1 << 3,
    FF_HAS_LOAD     = 1 << 4,
    FF_HAS_MAF      = 1 << 5,
    FF_HAS_THROTTLE = 1 << 6,
    FF_HAS_IAT      = 1 << 7,
};

struct FreezeFrame {
    uint8_t flags;
    char dtc[6];
    uint16_t rpm;
    uint8_t speed;
    int8_t coolant;
    uint8_t load;
    uint16_t maf_x100;
    uint8_t throttle;
    int8_t intake_c;
};

// Decode one Mode 02 positive response for `pid` into `ff`. Frame layout:
// 42 PID frame# A [B] — accepts raw or PCI-prefixed input.
inline bool parse_freeze_pid(const uint8_t* raw, size_t len, uint8_t pid,
                             FreezeFrame* ff) {
    if (!ff) return false;
    size_t plen = 0;
    const uint8_t* p = obd_payload(raw, len, &plen);
    if (!p || plen < 5 || p[0] != 0x42 || p[1] != pid) return false;
    switch (pid) {
        case 0x02:
            if (!dtc_from_pair(p[3], p[4], ff->dtc)) return false;
            ff->flags |= FF_HAS_DTC;
            return true;
        case 0x0C:
            ff->rpm = pid_rpm(p[3], p[4]);
            ff->flags |= FF_HAS_RPM;
            return true;
        case 0x0D:
            ff->speed = pid_speed(p[3]);
            ff->flags |= FF_HAS_SPEED;
            return true;
        case 0x05:
            ff->coolant = pid_coolant(p[3]);
            ff->flags |= FF_HAS_COOLANT;
            return true;
        case 0x04:
            ff->load = pid_load(p[3]);
            ff->flags |= FF_HAS_LOAD;
            return true;
        case 0x10:
            ff->maf_x100 = pid_maf_x100(p[3], p[4]);
            ff->flags |= FF_HAS_MAF;
            return true;
        case 0x11:
            ff->throttle = pid_throttle(p[3]);
            ff->flags |= FF_HAS_THROTTLE;
            return true;
        case 0x0F:
            ff->intake_c = pid_intake_temp(p[3]);
            ff->flags |= FF_HAS_IAT;
            return true;
        default:
            return false;
    }
}

inline int format_freeze_json(const FreezeFrame& ff, char* out, size_t n) {
    return snprintf(out, n,
                    "{\"valid\":%s,\"dtc\":\"%s\",\"rpm\":%u,\"speed\":%u,"
                    "\"coolant\":%d,\"load\":%u,\"maf\":%u.%02u,"
                    "\"throttle\":%u,\"iat\":%d}",
                    ff.flags ? "true" : "false", ff.dtc,
                    (unsigned)ff.rpm, (unsigned)ff.speed, (int)ff.coolant,
                    (unsigned)ff.load, (unsigned)(ff.maf_x100 / 100),
                    (unsigned)(ff.maf_x100 % 100), (unsigned)ff.throttle,
                    (int)ff.intake_c);
}

// ---- Mode 06 on-board monitoring tests ----
// One single-frame test record per ECU response. ponytail: ISO-TP
// multi-frame Mode 6 is not reassembled; add reassembly if a target ECU
// only answers 0x46 TIDs with multi-frame frames.
struct Mode6Test {
    uint8_t mid;
    uint8_t tid;
    uint16_t value;
    uint8_t raw_len;
    uint8_t raw[4];
};

inline size_t parse_mode6_response(const uint8_t* frame, size_t len,
                                   Mode6Test* out, size_t max_out) {
    if (!out || max_out == 0) return 0;
    size_t plen = 0;
    const uint8_t* p = obd_payload(frame, len, &plen);
    if (!p || plen < 5 || p[0] != 0x46) return 0;
    out[0].mid = p[1];
    out[0].tid = p[2];
    out[0].value = (uint16_t)(((uint16_t)p[3] << 8) | p[4]);
    size_t rn = plen - 3;
    if (rn > sizeof out[0].raw) rn = sizeof out[0].raw;
    memset(out[0].raw, 0, sizeof out[0].raw);
    memcpy(out[0].raw, p + 3, rn);
    out[0].raw_len = (uint8_t)rn;
    return 1;
}

inline int format_mode6_json(const Mode6Test* tests, size_t count,
                             char* out, size_t cap) {
    if (!out || cap == 0) return 0;
    size_t used = 0;
    int w = snprintf(out, cap, "[");
    if (w < 0 || (size_t)w >= cap) return 0;
    used = (size_t)w;
    for (size_t i = 0; i < count; i++) {
        const Mode6Test& t = tests[i];
        char rawhex[9] = "";
        size_t rn = t.raw_len > 4 ? 4 : t.raw_len;
        for (size_t j = 0; j < rn; j++)
            snprintf(rawhex + j * 2, sizeof(rawhex) - j * 2, "%02X", t.raw[j]);
        w = snprintf(out + used, cap - used,
                     "%s{\"mid\":%u,\"tid\":%u,\"value\":%u,\"raw\":\"%s\"}",
                     i ? "," : "", (unsigned)t.mid, (unsigned)t.tid,
                     (unsigned)t.value, rawhex);
        if (w < 0 || used + (size_t)w >= cap) return 0;
        used += (size_t)w;
    }
    w = snprintf(out + used, cap - used, "]");
    if (w < 0 || used + (size_t)w >= cap) return 0;
    return (int)(used + (size_t)w);
}

}  // namespace autobrain
