# ESP32 DIY — OBD-II live stream + diagnostics protocol (AUT-748)

Contract between the ESP32 dongle firmware and the AutoBrain app. All
multi-byte OBD values are big-endian unless noted. Pure logic lives in
`src/obd_pids.h` / `src/obd_diag.h` and is host-tested by `test/self_check.cpp`.

## BLE service

Service UUID: `6E400001-B5A3-F393-E0A9-E50E24DCCA9E`

| Characteristic | UUID | Props | Purpose |
|---|---|---|---|
| LIVE | `6E40000B-...0B` | READ\|NOTIFY\|READ_ENC | One JSON PID snapshot per sample (notify) |
| FREEZE | `6E40000C-...0C` | READ\|READ_ENC | Mode 02 freeze frame JSON |
| READINESS | `6E40000D-...0D` | READ\|READ_ENC | Mode 01 PID 0x01 readiness JSON |
| MODE6 | `6E40000E-...0E` | READ\|READ_ENC | Mode 06 on-board test JSON |

READ_ENC = encrypted reads only. LIVE notifies additionally require an
encrypted **and bonded** peer (`AUT-1572`); an unpaired subscriber is
disconnected on subscribe and never notified. Backpressure: a notify failure
increments `BleSync::_dropped` (reported on the serial DIAG line); no
retransmit queue at this PoC.

## Live PID stream (configurable set + rate)

Provisioned once over BLE into NVS (`wifi` namespace) and loaded by
`wifi_cfg_load()`:

- `live_pids` — CSV of hex PIDs, e.g. `"0C,0D,05,04,10,11,0F,2F,0E,42"`. Empty
  = compile-time default set (applied by `live_config_defaults()`).
- `live_rate_ms` — sample/publish interval ms; 0 = default 1000 ms.

Each sample the firmware requests every configured PID, folds the answers into
a `LivePids` snapshot and publishes `format_live_json()`:

```
{"rpm":826,"speed":75,"coolant":44,"load":50,"maf":12.34,"throttle":50,
 "iat":25,"fuel":60,"timing":12,"voltage_mv":12340}
```

PID decode (`src/obd_pids.h`):

| PID | Name | Decode | Units |
|---|---|---|---|
| 0x0C | RPM | (A<<8\|B)/4 | rpm |
| 0x0D | Speed | A | km/h |
| 0x05 | Coolant | A - 40 | degC |
| 0x04 | Load | A*100/255 | % |
| 0x10 | MAF | (A<<8\|B)/100 | g/s (x100) |
| 0x11 | Throttle | A*100/255 | % |
| 0x0F | IAT | A - 40 | degC |
| 0x2F | Fuel level | A*100/255 | % (PHEV) |
| 0x0E | Timing advance | A - 128 | deg BTDC (signed) |
| 0x42 | Control module voltage | (A<<8\|B)/1000 | V (mV exact) |

Non-responders keep their zero default; a snapshot is only published when at
least one configured PID answered (`AUT-1572` ECU ID filter 0x7E8-0x7EF still
applies).

## Mode 01 PID 0x01 readiness monitors

Response bytes A B C D (`src/obd_diag.h::parse_readiness_response`):

- A: bit7 MIL, bits0-6 stored DTC count
- B: bits0-2 continuous monitors supported (misfire/fuel/components), bits4-6 same incomplete
- C: non-continuous monitors supported
- D: same layout as C, bit set = incomplete this cycle

`readiness_ready()` is true when no supported monitor is incomplete
(`(sup & inc) == 0` for both groups). Published as JSON via `format_readiness_json()`
and persisted to `/diag/readiness.json`.

## Mode 02 freeze frame

Tied to a stored DTC: when `dtc_n > 0`, the firmware reads PID 0x02 (DTC that
triggered the frame) plus PIDs 0x04/0x05/0x0C/0x0D/0x0F/0x10/0x11 and merges
into one `FreezeFrame` (flag bits `FF_HAS_*`). Published via
`format_freeze_json()` and persisted to `/diag/freeze.json`. Cleared by mode 04
(DTC clear) — `freeze_clear()`.

## Mode 06 on-board monitoring tests

Best-effort: the firmware walks MIDs `{0x01,0x02,0x03,0x04,0x05,0x06,0x08,0x09,0x21,0x41,0x42,0x44,0x45,0x46}`
and parses each `0x46` response into `Mode6Test {mid, tid, value, raw}`. ISO-TP
multi-frame Mode 6 is **not** reassembled (`obd_payload()` rejects high-nibble
1/2 PCI). Published via `format_mode6_json()` and persisted to `/diag/mode6.json`.
Zero answers -> empty array `[]`, not an error.

## Persistence + sync

Freeze / readiness / Mode 6 snapshots are written to LittleFS (`/diag/*.json`)
and loaded at boot so the app can read them over BLE even while the car is
parked and the bus is silent. DTC codes live in `/dtc/current.txt`. The BLE
diagnostic characteristics are READ-only snapshots; the app pulls on connect.

## Self-check

`test/self_check.cpp` builds under a plain C++ compiler (no Arduino/ESP-IDF)
and asserts PID math, frame building, payload normalisation, readiness,
freeze frame, Mode 6, plus the AUT-748 additions (`pid_fuel`/`pid_timing_deg`/
`pid_voltage_mv`/`parse_live_pids`).
