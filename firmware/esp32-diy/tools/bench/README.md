# AUT-1600 — CAN/ECU bench simulator + soak / fault-injection harness

Reproducible bench HIL harness for AUT-1597 / AUT-1570 §4. Uses the AutoBrain
ESP32 BLE dongle plus a **500 kbps, 11-bit ISO 15765-4 CAN ECU simulator**
(`0x7E8`). No 250 kbps profile (COMP-02 out of scope, AUT-1599). Bench runs
validate firmware/soak behaviour only — they **do not replace** the required
real-vehicle compatibility matrix rows (COMP-01..04, COMP-08) in AUT-1597.

Files:

| File | Purpose |
|---|---|
| `ecu_sim.py` | Deterministic ECU sim on SocketCAN (stdlib only): Mode 01/02/03/04/06, fault profiles/events |
| `soak_harness.py` | BLE capture (`smoke`, `soak`, `pull-csv`, `noecu`) + AUT-1570 §4 pass/fail parser (`parse`) |
| `test_bench.py` | Runnable stdlib checks (`python3 test_bench.py`) |
| `example/` | **Synthetic** smoke capture fixture for parser demo (not HIL evidence) |

## Bench wiring / prerequisites

- Laptop Linux with SocketCAN USB-CAN adapter at **500 kbps, 11-bit**, 120 Ω
  termination, wired CANH/CANL/GND to the dongle transceiver (or OBD J1962
  bench breakout). 12 V supply or USB for the dongle.
- Dongle flashed with `main` + this PR's serial telemetry (`BOOT reset_reason=`,
  `DIAG heap= lfs_used= lfs_total= dropped= csv_rows=`).
- USB serial to the ESP32 (`/dev/ttyUSB0`, 115200) for heap/LittleFS/reboot
  metrics (optional `--serial-dev`, else copy a `serial.log`).
- BLE: Python package `bleak` (`python3 -m pip install bleak`); BlueZ pairing
  agent available (firmware requires encrypted+bonded link for LIVE notify).
- Python 3.9+; stdlib only besides `bleak` for BLE capture. No `python-can`.

```sh
# CAN interface (replace can0 with your adapter; 500 kbps fixed in TWAI)
sudo ip link set can0 up type can bitrate 500000

# Dry run without CAN hardware
python3 firmware/esp32-diy/tools/bench/ecu_sim.py --self-test
python3 firmware/esp32-diy/tools/bench/test_bench.py
```

## Firmware build / flash

```sh
cd firmware/esp32-diy
pio run                 # build [env:esp32dev]
pio run -t upload       # flash over USB
```

Record `git rev-parse HEAD` (must be >= `aecca471`) and the dongle MAC/serial
with the run logs.

## Smoke / dry-run

Terminal A — ECU sim (ECU `0x7E8`, normal drive cycle):

```sh
python3 firmware/esp32-diy/tools/bench/ecu_sim.py \
  --channel can0 --log runs/ecu-smoke.jsonl
# Standards-compliant ISO-TP PCI framing is the default. Add --mode01-raw only
# for dongles flashed with older firmware that did not normalise PCI bytes.
```

Terminal B — BLE smoke + serial telemetry capture:

```sh
python3 firmware/esp32-diy/tools/bench/soak_harness.py smoke \
  --address "$DONGLE_ADDR" --out runs/smoke-001 --seconds 30 \
  --serial-dev /dev/ttyUSB0 --fresh

python3 firmware/esp32-diy/tools/bench/soak_harness.py parse \
  --run-dir runs/smoke-001 --expected-hz 1 --min-duration-s 0
```

Expected smoke evidence: serial shows `ignition ON — capturing trip`, `BOOT
reset_reason=1`, `DIAG ...`; `notify.jsonl` has 1 Hz JSON with
`rpm,speed,coolant,load,maf,throttle,iat`; freeze/readiness/Mode 6 reads logged;
`summary.md` reports PASS/no unexpected reboot.

## 60-min @1 Hz soak + 5 disconnects + ECU clear + fault injection

Terminal A — ECU sim with fault injection:
- `multiframe_mode6`: Mode 06 MID `0x46` answered with ISO-TP First Frame (M6-02/LIM-01)
- `malformed_pci`: zero-length / over-length PCI frames to unsupported MIDs + 1 Hz injection
- `can29bit`: periodic 29-bit extended-ID (`0x18DAF110`) frames (ignored safely)

```sh
python3 firmware/esp32-diy/tools/bench/ecu_sim.py \
  --channel can0 \
  --faults multiframe_mode6,malformed_pci,can29bit \
  --log runs/ecu-soak60.jsonl
```

Terminal B — soak harness (5 controlled disconnects: 10 s, 30 s, 60 s, 10 s,
30 s; ECU Mode 04 clear via BLE DTC write at 15 min):

```sh
python3 firmware/esp32-diy/tools/bench/soak_harness.py soak \
  --address "$DONGLE_ADDR" --out runs/soak60 --minutes 60 --expected-hz 1 \
  --disconnect-plan "120:10,600:30,1200:60,1800:10,2400:30" \
  --ecu-clear-at 900 --serial-dev /dev/ttyUSB0 --fresh

python3 firmware/esp32-diy/tools/bench/soak_harness.py parse \
  --run-dir runs/soak60 --expected-hz 1 --min-duration-s 3600
```

Success criteria are evaluated from `notify.jsonl` + `events.jsonl` +
`serial.log` against AUT-1570 §4:

| Criterion | Pass rule |
|---|---|
| `delivery` | 1 Hz delivered / expected >= 99.5 % over connected windows (planned disconnect downtime excluded) |
| `rate_5hz` | achieved rate >= 5 Hz (only when `--expected-hz >= 5`) |
| `reconnect` | all planned disconnects performed; stream resume <= 10 s each |
| `reboot` | 0 unexpected reboots, 0 watchdog/panic/brownout markers (reset reason 8 = normal deep-sleep wake, not a reboot) |
| `heap` | `ESP.getFreeHeap()` first-to-min decline <= 10 % |
| `csv_rows` | serial `csv_rows` == BLE live notifies (± logged dropped notifies) |
| `ecu_clear` | Mode 04 ack `ok`, freeze frame cleared, live notifies resume within 3 s |
| `live_json` | every notify is valid JSON with `rpm,speed,coolant,load,maf,throttle,iat` |

`parse` exit codes: `0` PASS, `1` FAIL, `2` INCONCLUSIVE (missing serial/heap
evidence). Missing serial metrics never count as PASS.

### Published long runs

```sh
# 10-min high-rate (>=5 Hz) — screen off/backgrounded on phone side
python3 .../soak_harness.py soak --address "$DONGLE_ADDR" --out runs/rate10 \
  --minutes 10 --expected-hz 5 --serial-dev /dev/ttyUSB0 --fresh
python3 .../soak_harness.py parse --run-dir runs/rate10 --expected-hz 5 --min-duration-s 600

# 2 ignition cycles (sim goes silent, then back on)
python3 .../ecu_sim.py --channel can0 \
  --events "300:ignition_off,390:ignition_on,900:ignition_off,990:ignition_on"

# 29-bit-only ECU (LIM-01/COMP-06 clean-error: no live data, no ghost DTC)
python3 .../ecu_sim.py --channel can0 --profile can29bit --duration 1800
python3 .../soak_harness.py noecu --out runs/can29 --minutes 30 --serial-dev /dev/ttyUSB0
python3 .../soak_harness.py parse --run-dir runs/can29 --min-duration-s 1800

# 30-min no-ECU / silent profile (COMP-04)
python3 .../ecu_sim.py --channel can0 --profile silent --duration 1860
python3 .../soak_harness.py noecu --out runs/noecu30 --minutes 30 --serial-dev /dev/ttyUSB0
python3 .../soak_harness.py parse --run-dir runs/noecu30 --min-duration-s 1800

# Completed trip CSV over BLE (only while dongle is awake, e.g. upload/provisioning window)
python3 .../soak_harness.py pull-csv --address "$DONGLE_ADDR" --out runs/soak60
```

Notes:
- Without ACC hardware toggling, ignition-off cycle ends the trip after
  `TRIP_END_MS` (45 s) and the dongle deep-sleeps; ignition-on is picked up on
  the next timer wake (`SLEEP_CHECK_MS` = 120 s) or immediately if ACC is high.
  Deep-sleep wakes (`reset_reason=8`) are not counted as reboots.
- After a trip ends the dongle sleeps unless Wi-Fi upload/provisioning keeps it
  awake; use serial `DIAG csv_rows` as the primary CSV row count.
- `pull-csv` reads `6E400002` (index) then `6E400005` (`<file>.csv@<offset>`
  write -> chunk read, 460 B chunks).

## Known gaps / findings (not fabricated)

1. **Mode 01 PCI normalisation fixed here** — `pid_request()` previously
   checked `rx.data` without stripping the ISO-TP single-frame PCI byte, so
   standard `04 41 0C ..` frames were rejected. This PR normalises via
   `obd_payload()` (accepts both PCI and raw) and fixes the baseline
   `main.cpp` compile break from AUT-2706 (`can_ok`/`pid_request` forward
   declaration + `fuel_level_read` ordering). `--mode01-raw` remains only for
   dongles flashed with older firmware.
2. **Max rate is ~1 Hz** — `SAMPLE_MS` is fixed at 1000 ms, so the 10-min
   `>=5 Hz` criterion cannot pass on current firmware; the parser reports FAIL
   `rate_5hz` rather than masking it. Needs a firmware high-rate mode.
3. **250 kbps / non-CAN / ELM327** are out of scope (AUT-1585/AUT-1599); only
   clean-error checks (silent/29-bit profiles + COMP-UX tests) apply.
4. `example/` is a synthetic fixture (`"synthetic": true`) used only to test
   the parser; it is not HIL evidence.
