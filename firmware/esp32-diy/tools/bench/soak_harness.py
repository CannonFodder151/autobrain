#!/usr/bin/env python3
"""BLE capture harness + AUT-1570 §4 pass/fail parser for AUT-1600.

Subcommands:
  smoke     short connect + live notify + diagnostic char smoke capture
  soak      60-min @1Hz / 10-min high-rate BLE soak with controlled disconnects,
            ECU-clear-during-stream trigger and timestamped notify log
  pull-csv  pull the newest completed trip CSV over BLE TRIP_READ (6E400005)
  parse     evaluate a capture run directory against AUT-1570 §4 pass criteria

BLE capture uses the optional `bleak` package (pip install bleak); the parser
and CSV tooling are Python stdlib only. Serial metrics (heap, LittleFS,
dropped notifies, CSV rows, boot/reset reasons) are read from `/dev/ttyUSB0`
via stdlib termios when --serial-dev is given, or from a saved serial.log.

Run dir output:
  manifest.json  events.jsonl  notify.jsonl  serial.log (optional)
  summary.json   summary.md (after parse)
"""
import argparse
import asyncio
import json
import os
import re
import sys
import time

SERVICE_UUID = "6E400001-B5A3-F393-E0A9-E50E24DCCA9E"
CHAR_LIST_UUID = "6E400002-B5A3-F393-E0A9-E50E24DCCA9E"
CHAR_TRIPREAD_UUID = "6E400005-B5A3-F393-E0A9-E50E24DCCA9E"
CHAR_DTC_UUID = "6E400006-B5A3-F393-E0A9-E50E24DCCA9E"
CHAR_LIVE_UUID = "6E40000B-B5A3-F393-E0A9-E50E24DCCA9E"
CHAR_FREEZE_UUID = "6E40000C-B5A3-F393-E0A9-E50E24DCCA9E"
CHAR_READINESS_UUID = "6E40000D-B5A3-F393-E0A9-E50E24DCCA9E"
CHAR_MODE6_UUID = "6E40000E-B5A3-F393-E0A9-E50E24DCCA9E"
LIVE_KEYS = ("rpm", "speed", "coolant", "load", "maf", "throttle", "iat")
TRIP_CHUNK_MAX = 460


# --------------------------------------------------------------------------
# capture helpers
# --------------------------------------------------------------------------
class SerialCapture:
    """Capture USB serial (115200 8N1) to a file using stdlib termios."""

    def __init__(self, device, path):
        self.device = device
        self.path = path
        self._fd = None
        self._stop = False
        self._thread = None
        self._err = None

    def start(self):
        import termios
        import threading
        fd = os.open(self.device, os.O_RDONLY | os.O_NOCTTY | os.O_NONBLOCK)
        attrs = termios.tcgetattr(fd)
        attrs[0] &= ~(termios.IXON | termios.IXOFF | termios.IXANY)
        attrs[2] &= ~(termios.PARENB | termios.CSTOPB)
        attrs[2] |= termios.CS8 | termios.CREAD | termios.CLOCAL
        attrs[4] = termios.B115200
        attrs[5] = termios.B115200
        termios.tcsetattr(fd, termios.TCSANOW, attrs)
        self._fd = fd
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def _run(self):
        import select
        try:
            with open(self.path, "a", encoding="utf-8", errors="replace") as f:
                while not self._stop:
                    ready, _, _ = select.select([self._fd], [], [], 0.2)
                    if not ready:
                        continue
                    try:
                        chunk = os.read(self._fd, 4096)
                    except BlockingIOError:
                        continue
                    if chunk:
                        f.write(chunk.decode("utf-8", errors="replace"))
                        f.flush()
        except Exception as exc:  # pragma: no cover - hardware path
            self._err = str(exc)

    def stop(self):
        self._stop = True
        if self._thread:
            self._thread.join(timeout=1.0)
        if self._fd is not None:
            try:
                os.close(self._fd)
            except OSError:
                pass


def append_jsonl(path, obj):
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps(obj, separators=(",", ":")) + "\n")


def parse_disconnect_plan(spec):
    plan = []
    if not spec or spec.strip().lower() == "none":
        return plan
    for item in spec.split(","):
        item = item.strip()
        if not item:
            continue
        at, down = item.split(":", 1)
        plan.append((float(at), float(down)))
    plan.sort()
    return plan


def write_manifest(run_dir, data):
    with open(os.path.join(run_dir, "manifest.json"), "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)


def _bleak():
    try:
        import bleak  # noqa: F401
        return bleak
    except ModuleNotFoundError:
        sys.stderr.write(
            "ERROR: bleak not installed. Run: python3 -m pip install bleak\n"
            "(parser/pull tools work without bleak; only BLE capture needs it)\n")
        raise SystemExit(2)


async def _connect(address, pair=True):
    from bleak import BleakClient
    client = BleakClient(address, timeout=20.0)
    t0 = time.monotonic()
    await client.connect()
    connect_s = time.monotonic() - t0
    paired = False
    if pair:
        try:
            paired = bool(await client.pair())
        except Exception:
            paired = False
    return client, connect_s, paired


async def _capture(args, mode):
    _bleak()
    os.makedirs(args.out, exist_ok=True)
    notify_path = os.path.join(args.out, "notify.jsonl")
    events_path = os.path.join(args.out, "events.jsonl")
    for p in (notify_path, events_path):
        if args.fresh and os.path.exists(p):
            os.remove(p)
    serial_dev = getattr(args, "serial_dev", None)
    serial_path = os.path.join(args.out, "serial.log")
    serial = None
    if serial_dev:
        serial = SerialCapture(serial_dev, serial_path)
        serial.start()
        await asyncio.sleep(0.3)

    start_wall = time.time()
    t_session0 = time.monotonic()
    state = {
        "notifies": 0,
        "invalid": 0,
        "last_mono": 0.0,
        "first_notify": None,
        "downtime": 0.0,
    }

    def log_event(event, **kw):
        now_mono = time.monotonic()
        obj = {"t": round(time.time(), 3), "mono": round(now_mono - t_session0, 3),
               "event": event}
        obj.update(kw)
        append_jsonl(events_path, obj)

    def on_notify(_sender, data):
        now_mono = time.monotonic()
        wall = time.time()
        txt = bytes(data).decode("utf-8", errors="replace")
        payload = None
        valid = False
        try:
            payload = json.loads(txt)
            valid = isinstance(payload, dict) and all(k in payload for k in LIVE_KEYS)
        except Exception:
            payload = None
        state["notifies"] += 1
        if not valid:
            state["invalid"] += 1
        state["last_mono"] = now_mono
        if state["first_notify"] is None:
            state["first_notify"] = now_mono
        append_jsonl(notify_path, {
            "t": round(wall, 3),
            "mono": round(now_mono - t_session0, 3),
            "valid": valid,
            "payload": payload,
            "raw": txt,
        })

    manifest = {
        "issue": "AUT-1600",
        "mode": mode,
        "address": args.address,
        "expected_hz": getattr(args, "expected_hz", 1 if mode == "soak" else 1),
        "started_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(start_wall)),
        "synthetic": False,
    }

    plan = parse_disconnect_plan(getattr(args, "disconnect_plan", ""))
    manifest["disconnect_plan"] = [
        {"at_s": at, "downtime_s": down} for at, down in plan]
    manifest["serial_dev"] = serial_dev or None
    manifest["ecu_clear_at"] = float(getattr(args, "ecu_clear_at", 0) or 0)
    manifest["ecu_clear_smoke"] = bool(mode == "smoke" and getattr(args, "ecu_clear", False))
    write_manifest(args.out, manifest)

    if mode == "smoke":
        duration = float(args.seconds)
        plan = []
    else:
        duration = float(args.minutes) * 60.0
    ecu_clear_at = float(getattr(args, "ecu_clear_at", 0) or 0)
    ecu_cleared = False
    resume_timeout = float(getattr(args, "resume_timeout", 30.0))
    next_plan = 0
    clear_auth = None
    if mode == "smoke" and getattr(args, "ecu_clear", False):
        clear_auth = "smoke"

    try:
        client, connect_s, paired = await _connect(args.address, not args.no_pair)
        log_event("connected", connect_s=round(connect_s, 3), paired=paired)
        await client.start_notify(CHAR_LIVE_UUID, on_notify)
        log_event("subscribed", char=CHAR_LIVE_UUID)

        # Wait for first live notify to anchor session time.
        t_wait = time.monotonic()
        while state["first_notify"] is None and time.monotonic() - t_wait < resume_timeout:
            await asyncio.sleep(0.1)
        if state["first_notify"] is None:
            log_event("no_live_notify_timeout", timeout_s=resume_timeout)
        else:
            log_event("first_notify", mono=round(state["first_notify"] - t_session0, 3))

        if mode == "smoke":
            for name, uuid in (("freeze", CHAR_FREEZE_UUID),
                               ("readiness", CHAR_READINESS_UUID),
                               ("mode6", CHAR_MODE6_UUID)):
                try:
                    val = await client.read_gatt_char(uuid)
                    log_event("read_" + name,
                              text=bytes(val).decode("utf-8", errors="replace"))
                except Exception as exc:
                    log_event("read_error", char=name, error=str(exc))
            if clear_auth or (ecu_clear_at and ecu_clear_at <= time.monotonic() - start_wall):
                await _do_ecu_clear(client, log_event)

        session_anchor = state["first_notify"] or time.monotonic()
        while True:
            now = time.monotonic()
            elapsed = now - session_anchor
            if elapsed >= duration:
                break
            # Scheduled ECU clear via BLE DTC write "clear".
            if (ecu_clear_at > 0 and not ecu_cleared and elapsed >= ecu_clear_at):
                ecu_cleared = True
                await _do_ecu_clear(client, log_event)
            # Scheduled controlled disconnect.
            if next_plan < len(plan) and elapsed >= plan[next_plan][0]:
                at_s, downtime = plan[next_plan]
                next_plan += 1
                log_event("disconnect", planned_at_s=at_s, downtime_s=downtime,
                          mono=round(time.monotonic() - t_session0, 3))
                try:
                    await client.disconnect()
                except Exception as exc:
                    log_event("disconnect_error", error=str(exc))
                state["downtime"] += downtime
                await asyncio.sleep(downtime)
                t_reconnect = time.monotonic()
                reconnect_error = None
                while True:
                    try:
                        client, c_s, paired = await _connect(args.address, not args.no_pair)
                        await client.start_notify(CHAR_LIVE_UUID, on_notify)
                        break
                    except Exception as exc:
                        reconnect_error = str(exc)
                        await asyncio.sleep(1.0)
                before = state["notifies"]
                t_resume0 = time.monotonic()
                while state["notifies"] == before and time.monotonic() - t_resume0 < resume_timeout:
                    await asyncio.sleep(0.05)
                resumed = state["notifies"] > before
                resume_s = (state["last_mono"] - t_reconnect) if resumed else None
                log_event("reconnect",
                          planned_downtime_s=downtime,
                          connect_s=round(c_s, 3),
                          reconnect_s=round(resume_s, 3) if resumed else None,
                          resumed=resumed,
                          error=reconnect_error)
                # Anchor schedule continues from elapsed; avoid firing past events late.
                while next_plan < len(plan) and plan[next_plan][0] < elapsed:
                    next_plan += 1
            await asyncio.sleep(0.05)
    except Exception as exc:
        log_event("fatal_error", error=str(exc))
        raise
    finally:
        try:
            if "client" in locals() and client is not None:
                await client.disconnect()
        except Exception:
            pass
        if serial:
            serial.stop()
            if serial._err:
                log_event("serial_error", error=serial._err)
        manifest["ended_utc"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        manifest["notifies"] = state["notifies"]
        manifest["invalid_notifies"] = state["invalid"]
        write_manifest(args.out, manifest)
    print("captured %d notifies -> %s" % (state["notifies"], args.out))
    return 0


async def _do_ecu_clear(client, log_event):
    try:
        before = await client.read_gatt_char(CHAR_FREEZE_UUID)
        log_event("ecu_clear_begin", freeze_before=bytes(before).decode("utf-8", errors="replace"))
    except Exception as exc:
        log_event("ecu_clear_read_error", error=str(exc))
    try:
        await client.write_gatt_char(CHAR_DTC_UUID, b"clear", response=True)
        ack = await client.read_gatt_char(CHAR_DTC_UUID)
        log_event("ecu_clear", ack=bytes(ack).decode("utf-8", errors="replace"))
    except Exception as exc:
        log_event("ecu_clear_error", error=str(exc))
        return
    await asyncio.sleep(0.2)
    try:
        after = await client.read_gatt_char(CHAR_FREEZE_UUID)
        log_event("ecu_clear_freeze_after",
                  freeze_after=bytes(after).decode("utf-8", errors="replace"))
    except Exception as exc:
        log_event("ecu_clear_read_error", error=str(exc))


async def _pull_csv(args):
    _bleak()
    os.makedirs(args.out, exist_ok=True)
    client, connect_s, paired = await _connect(args.address, not args.no_pair)
    try:
        idx_raw = await client.read_gatt_char(CHAR_LIST_UUID)
        names = [ln.strip() for ln in bytes(idx_raw).decode("utf-8", "replace").splitlines()
                 if ln.strip().endswith(".csv")]
        if not names:
            print("ERROR: trip index empty (no completed trips yet)", file=sys.stderr)
            return 2
        names.sort()
        name = names[-1] if not args.name else args.name
        data = bytearray()
        offset = 0
        while True:
            await client.write_gatt_char(CHAR_TRIPREAD_UUID,
                                         ("%s@%d" % (name, offset)).encode(), response=True)
            chunk = bytes(await client.read_gatt_char(CHAR_TRIPREAD_UUID))
            if not chunk:
                break
            data.extend(chunk)
            offset += len(chunk)
            if len(chunk) < TRIP_CHUNK_MAX:
                break
        path = os.path.join(args.out, name)
        with open(path, "wb") as f:
            f.write(data)
        rows = count_csv_rows(bytes(data).decode("utf-8", "replace"))
        print("pulled %s: %d bytes, %d data rows -> %s" % (name, len(data), rows, path))
        with open(os.path.join(args.out, "csv_pull.json"), "w", encoding="utf-8") as f:
            json.dump({"name": name, "bytes": len(data), "rows": rows}, f, indent=2)
        return 0
    finally:
        try:
            await client.disconnect()
        except Exception:
            pass


def count_csv_rows(text):
    lines = [ln for ln in text.splitlines() if ln.strip()]
    if not lines:
        return 0
    if lines[0].startswith("epoch,"):
        lines = lines[1:]
    return len(lines)


# --------------------------------------------------------------------------
# AUT-1570 §4 parser / pass-fail evaluator
# --------------------------------------------------------------------------
BOOT_REASON_RE = re.compile(r"BOOT reset_reason=(\d+)")
LEGACY_BOOT_RE = re.compile(r"boot — wake cause:")
DIAG_RE = re.compile(
    r"DIAG heap=(\d+) lfs_used=(\d+) lfs_total=(\d+) dropped=(\d+) csv_rows=(\d+)")
IGN_ON_RE = re.compile(r"ignition ON — capturing trip")
IGN_OFF_RE = re.compile(r"ignition OFF — sleeping")
TRIP_END_RE = re.compile(r"trip ended — WiFi upload window")
WDT_RE = re.compile(
    r"(Task watchdog got triggered|E \(\d+\).*watchdog|Guru Meditation|"
    r"panic'ed|Brownout detector|rst:0x[0-9a-f]+ \(RTCWDT|WDT_RESET)", re.I)
WDT_REASONS = {4, 5, 6, 7, 9}  # PANIC, INT_WDT, TASK_WDT, WDT, BROWNOUT


def _read_lines(path):
    if not os.path.exists(path):
        return None
    with open(path, encoding="utf-8", errors="replace") as f:
        return f.read().splitlines()


def load_notify(path):
    records = []
    invalid = 0
    if not os.path.exists(path):
        return records, invalid
    with open(path, encoding="utf-8", errors="replace") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                obj = json.loads(line)
            except Exception:
                invalid += 1
                continue
            payload = obj.get("payload")
            if not isinstance(payload, dict) or any(k not in payload for k in LIVE_KEYS):
                invalid += 1
                continue
            records.append(obj)
    return records, invalid


def load_events(path):
    events = []
    lines = _read_lines(path)
    if not lines:
        return events
    for line in lines:
        line = line.strip()
        if not line:
            continue
        try:
            events.append(json.loads(line))
        except Exception:
            continue
    return events


def parse_serial(path):
    lines = _read_lines(path)
    if lines is None:
        return None
    reset_reasons = []
    legacy_boots = 0
    diag = []
    watchdog_lines = 0
    ignition_cycles = []
    for ln in lines:
        m = BOOT_REASON_RE.search(ln)
        if m:
            reset_reasons.append(int(m.group(1)))
        if LEGACY_BOOT_RE.search(ln):
            legacy_boots += 1
        m = DIAG_RE.search(ln)
        if m:
            diag.append({
                "heap": int(m.group(1)),
                "lfs_used": int(m.group(2)),
                "lfs_total": int(m.group(3)),
                "dropped": int(m.group(4)),
                "csv_rows": int(m.group(5)),
            })
        if WDT_RE.search(ln):
            watchdog_lines += 1
        if IGN_ON_RE.search(ln):
            ignition_cycles.append("on")
        elif IGN_OFF_RE.search(ln):
            ignition_cycles.append("off")
        elif TRIP_END_RE.search(ln):
            ignition_cycles.append("trip_end")
    if reset_reasons:
        # ESP_RST_DEEPSLEEP (8) is the normal timer/ACC wake between parked
        # probes, not a reset; only count real boots/reboots.
        deep_sleep_wakes = sum(1 for r in reset_reasons if r == 8)
        boot_reasons = [r for r in reset_reasons if r != 8]
        boot_count = len(boot_reasons)
        source = "BOOT reset_reason"
    else:
        boot_count = legacy_boots
        deep_sleep_wakes = 0
        source = "boot banner"
    wdt_reasons = [r for r in reset_reasons if r in WDT_REASONS]
    return {
        "lines": len(lines),
        "boot_count": boot_count,
        "deep_sleep_wakes": deep_sleep_wakes,
        "boot_source": source,
        "reset_reasons": reset_reasons,
        "watchdog_markers": watchdog_lines,
        "watchdog_reset_reasons": wdt_reasons,
        "diag": diag,
        "ignition_events": ignition_cycles,
    }


def _criterion(status, value, threshold, note=""):
    return {"status": status, "value": value, "threshold": threshold, "note": note}


def _noecu(args):
    if not args.serial_dev:
        sys.stderr.write("ERROR: noecu requires --serial-dev (e.g. /dev/ttyUSB0)\n")
        return 2
    os.makedirs(args.out, exist_ok=True)
    serial_path = os.path.join(args.out, "serial.log")
    if args.fresh and os.path.exists(serial_path):
        os.remove(serial_path)
    serial = SerialCapture(args.serial_dev, serial_path)
    serial.start()
    start_wall = time.time()
    t0 = time.monotonic()
    manifest = {
        "issue": "AUT-1600", "mode": "no_ecu", "scenario": "no_ecu",
        "expected_hz": 0, "disconnect_plan": [], "synthetic": False,
        "serial_dev": args.serial_dev,
        "started_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(start_wall)),
    }
    write_manifest(args.out, manifest)
    append_jsonl(os.path.join(args.out, "events.jsonl"),
                 {"t": round(start_wall, 3), "event": "serial_capture_start"})
    duration = float(args.minutes) * 60.0
    try:
        while time.monotonic() - t0 < duration:
            time.sleep(0.5)
    except KeyboardInterrupt:
        pass
    finally:
        serial.stop()
    manifest["ended_utc"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    manifest["wall_duration_s"] = round(time.monotonic() - t0, 3)
    write_manifest(args.out, manifest)
    print("no-ECU serial soak captured %.1fs -> %s" % (manifest["wall_duration_s"], args.out))
    return 0


def evaluate(run_dir, expected_hz=1.0, min_duration_s=0.0, serial_path=None,
             max_reboots=0):
    manifest = {}
    mpath = os.path.join(run_dir, "manifest.json")
    if os.path.exists(mpath):
        with open(mpath, encoding="utf-8") as f:
            manifest = json.load(f)
    notifies, invalid = load_notify(os.path.join(run_dir, "notify.jsonl"))
    events = load_events(os.path.join(run_dir, "events.jsonl"))
    if serial_path is None:
        candidate = os.path.join(run_dir, "serial.log")
        serial_path = candidate if os.path.exists(candidate) else None
    serial = parse_serial(serial_path) if serial_path else None

    criteria = {}
    metrics = {
        "expected_hz": expected_hz,
        "notify_count": len(notifies),
        "invalid_notify_count": invalid,
        "synthetic": bool(manifest.get("synthetic", False)),
    }

    if manifest.get("scenario") == "no_ecu":
        wall_s = float(manifest.get("wall_duration_s", 0.0))
        metrics["wall_duration_s"] = wall_s
        if min_duration_s and min_duration_s > 0:
            criteria["duration"] = _criterion(
                "PASS" if wall_s >= min_duration_s else "FAIL",
                round(wall_s, 1), ">= %.0f s" % min_duration_s, "no-ECU soak wall time")
        if serial is None:
            criteria["reboot"] = _criterion("INCONCLUSIVE", None, "zero reboot/watchdog",
                                            "serial log missing")
            criteria["ignition_off"] = _criterion("INCONCLUSIVE", None, "no trip start",
                                                  "serial log missing")
        else:
            unexpected = max(0, serial["boot_count"] - 1)
            wdt = serial["watchdog_markers"] + len(serial["watchdog_reset_reasons"])
            criteria["reboot"] = _criterion(
                "PASS" if (unexpected <= max_reboots and wdt == 0) else "FAIL",
                {"boot_count": serial["boot_count"], "unexpected_reboots": unexpected,
                 "watchdog_markers": serial["watchdog_markers"]},
                "unexpected <= %d, watchdog == 0" % max_reboots, "no-ECU soak")
            trip_started = "on" in serial["ignition_events"]
            saw_off = "off" in serial["ignition_events"]
            criteria["ignition_off"] = _criterion(
                "PASS" if not trip_started else "FAIL",
                {"trip_started": trip_started, "ignition_off_logged": saw_off},
                "no trip start", "silent bus must not fabricate a live session")
        criteria["no_ghost_data"] = _criterion(
            "PASS" if len(notifies) == 0 else "FAIL",
            {"notify_count": len(notifies)},
            "0 live notifies", "COMP-04/no-ECU silent profile")
        criteria["live_json"] = _criterion("NOT_APPLICABLE", None, "n/a",
                                           "no live stream expected")
        criteria["heap"] = _criterion("NOT_APPLICABLE", None, "n/a",
                                      "no trip loop in no-ECU profile")
        criteria["csv_rows"] = _criterion("NOT_APPLICABLE", None, "n/a",
                                          "no trip CSV in no-ECU profile")
        statuses = [c["status"] for c in criteria.values()]
        overall = ("FAIL" if "FAIL" in statuses else
                   "INCONCLUSIVE" if "INCONCLUSIVE" in statuses else "PASS")
        return {"run_dir": run_dir, "overall": overall, "criteria": criteria,
                "metrics": metrics, "manifest": manifest, "serial_path": serial_path}

    # --- delivery over connected (non-planned-downtime) windows ---
    if notifies:
        first_t = notifies[0]["mono"]
        last_t = notifies[-1]["mono"]
        span_s = max(0.0, last_t - first_t)
        disconnects = [e for e in events if e.get("event") == "disconnect"]
        reconnects = [e for e in events if e.get("event") == "reconnect"]
        active_s = span_s
        for d, r in zip(disconnects, reconnects):
            d_m = float(d.get("mono", 0))
            r_m = float(r.get("mono", 0))
            if d_m >= first_t and d_m <= last_t:
                # Reconnect event is logged when the stream resumes, so r_m
                # already marks the end of the downtime+reconnect gap.
                gap_end = min(last_t, r_m)
                if gap_end > d_m:
                    active_s -= min(gap_end, last_t) - d_m
        active_s = max(0.1, active_s)
        expected_samples = int(round(active_s * expected_hz)) + 1
        ratio = min(1.0, len(notifies) / float(expected_samples))
        achieved_hz = (len(notifies) - 1) / active_s if active_s > 0 else 0.0
        metrics.update({
            "span_s": round(span_s, 3),
            "active_s": round(active_s, 3),
            "expected_samples": expected_samples,
            "delivery_ratio": round(ratio, 6),
            "achieved_hz": round(achieved_hz, 3),
        })
        if expected_hz >= 5.0:
            criteria["rate_5hz"] = _criterion(
                "PASS" if achieved_hz >= 5.0 else "FAIL",
                round(achieved_hz, 3), ">= 5.0 Hz",
                "10-min high-rate screen-off window (AUT-1570 §4.2)")
            criteria["delivery"] = _criterion(
                "PASS" if ratio >= 0.995 else "FAIL", round(ratio, 5), ">= 0.995",
                "samples delivered vs expected at %.1f Hz" % expected_hz)
        else:
            criteria["delivery"] = _criterion(
                "PASS" if ratio >= 0.995 else "FAIL", round(ratio, 5), ">= 0.995",
                "1 Hz delivered samples vs expected (excl. planned disconnect downtime)")
    else:
        metrics.update({"span_s": 0.0, "active_s": 0.0, "expected_samples": 0,
                        "delivery_ratio": 0.0, "achieved_hz": 0.0})
        criteria["delivery"] = _criterion("FAIL", 0.0, ">= 0.995", "no live notifies captured")
        if expected_hz >= 5.0:
            criteria["rate_5hz"] = _criterion("FAIL", 0.0, ">= 5.0 Hz", "no live notifies")

    # --- duration window ---
    if min_duration_s and min_duration_s > 0:
        span = metrics.get("span_s", 0.0)
        criteria["duration"] = _criterion(
            "PASS" if span >= min_duration_s else "FAIL",
            round(span, 1), ">= %.0f s" % min_duration_s, "captured window length")

    # --- reconnect <= 10 s, all planned disconnects performed ---
    planned = manifest.get("disconnect_plan", [])
    reconnects = [e for e in events if e.get("event") == "reconnect"]
    if planned:
        times = [r.get("reconnect_s") for r in reconnects]
        ok_count = len(reconnects) == len(planned)
        ok_times = all(isinstance(v, (int, float)) and v <= 10.0 for v in times)
        criteria["reconnect"] = _criterion(
            "PASS" if (ok_count and ok_times) else "FAIL",
            {"planned": len(planned), "observed": len(reconnects),
             "reconnect_s": times},
            "all <= 10 s",
            "controlled BLE disconnects 10/30/60 s")
    else:
        criteria["reconnect"] = _criterion(
            "NOT_APPLICABLE", None, "all <= 10 s", "no disconnect plan in manifest")
    metrics["reconnect_events"] = reconnects

    # --- reboot / watchdog (serial evidence) ---
    if serial is None:
        criteria["reboot"] = _criterion(
            "INCONCLUSIVE", None, "zero reboot/watchdog",
            "serial log missing (capture with --serial-dev or pass --serial-log)")
    else:
        unexpected = max(0, serial["boot_count"] - 1)
        wdt = serial["watchdog_markers"] + len(serial["watchdog_reset_reasons"])
        ok = unexpected <= max_reboots and wdt == 0
        criteria["reboot"] = _criterion(
            "PASS" if ok else "FAIL",
            {"boot_count": serial["boot_count"], "unexpected_reboots": unexpected,
             "watchdog_markers": serial["watchdog_markers"],
             "watchdog_reset_reasons": serial["watchdog_reset_reasons"],
             "reset_reasons": serial["reset_reasons"]},
            "unexpected <= %d, watchdog == 0" % max_reboots,
            "source: %s" % serial["boot_source"])

    # --- heap decline <= 10 % (serial DIAG) ---
    diag = serial["diag"] if serial else []
    if len(diag) < 2:
        criteria["heap"] = _criterion(
            "INCONCLUSIVE", None, "decline <= 10%",
            "need >=2 DIAG lines in serial log (firmware AUT-1600 telemetry)")
        metrics["heap"] = None
    else:
        first_h = diag[0]["heap"]
        last_h = diag[-1]["heap"]
        min_h = min(d["heap"] for d in diag)
        decline = ((first_h - min_h) / float(first_h) * 100.0) if first_h else 0.0
        end_decline = ((first_h - last_h) / float(first_h) * 100.0) if first_h else 0.0
        metrics["heap"] = {
            "first": first_h, "last": last_h, "min": min_h,
            "decline_pct_max": round(decline, 3), "decline_pct_end": round(end_decline, 3),
            "samples": len(diag),
        }
        criteria["heap"] = _criterion(
            "PASS" if decline <= 10.0 else "FAIL",
            round(decline, 3), "<= 10.0 %",
            "ESP.getFreeHeap decline from first to min (n=%d)" % len(diag))

    # --- LittleFS + dropped + CSV row count (serial DIAG) ---
    if len(diag) < 1:
        criteria["csv_rows"] = _criterion(
            "INCONCLUSIVE", None, "csv_rows == notifies (+ dropped)",
            "no DIAG lines in serial log")
        metrics["lfs"] = None
        metrics["dropped_notifies"] = None
    else:
        first_d, last_d = diag[0], diag[-1]
        dropped_max = max(d["dropped"] for d in diag)
        csv_rows = last_d["csv_rows"]
        notify_n = len(notifies)
        delta = csv_rows - notify_n
        ok = abs(delta) <= dropped_max + 1
        metrics["lfs"] = {
            "used_first": first_d["lfs_used"], "used_last": last_d["lfs_used"],
            "total": last_d["lfs_total"],
        }
        metrics["dropped_notifies"] = dropped_max
        metrics["csv_rows"] = csv_rows
        criteria["csv_rows"] = _criterion(
            "PASS" if ok else "FAIL",
            {"csv_rows": csv_rows, "notifies": notify_n, "delta": delta,
             "dropped_notifies": dropped_max},
            "|csv_rows - notifies| <= dropped + 1",
            "CSV row count vs BLE live notify count")

    # --- live JSON shape ---
    criteria["live_json"] = _criterion(
        "PASS" if (len(notifies) > 0 and invalid == 0) else
        ("FAIL" if invalid > 0 else "INCONCLUSIVE"),
        {"valid": len(notifies), "invalid": invalid},
        "valid JSON with rpm,speed,coolant,load,maf,throttle,iat",
        "LIVE-01 payload shape")

    # --- Mode 04 clear during stream recovery ---
    clear_requested = bool(manifest.get("ecu_clear_at") or manifest.get("ecu_clear_smoke"))
    clear_events = [e for e in events if e.get("event") in ("ecu_clear", "ecu_clear_error")]
    if clear_requested or clear_events:
        ack_ok = any(e.get("event") == "ecu_clear" and e.get("ack") == "ok" for e in clear_events)
        freeze_after = [e.get("freeze_after", "") for e in events
                        if e.get("event") == "ecu_clear_freeze_after"]
        freeze_cleared = bool(freeze_after) and all(
            ('"valid":false' in txt or txt.strip() in ("", "{}")) for txt in freeze_after)
        resumed = False
        clear_mono = None
        for e in events:
            if e.get("event") == "ecu_clear":
                clear_mono = float(e.get("mono", 0))
        if clear_mono is not None:
            resumed = any(float(n.get("mono", 0)) >= clear_mono
                          and float(n.get("mono", 0)) - clear_mono <= 3.0 for n in notifies)
        criteria["ecu_clear"] = _criterion(
            "PASS" if (ack_ok and freeze_cleared and resumed) else "FAIL",
            {"ack_ok": ack_ok, "freeze_cleared": freeze_cleared,
             "live_resumed_within_3s": resumed},
            "ack ok, freeze cleared, live resumes",
            "Mode 04 clear during stream")
    else:
        criteria["ecu_clear"] = _criterion(
            "NOT_APPLICABLE", None, "ack ok, freeze cleared, live resumes",
            "no ECU-clear trigger configured")

    statuses = [c["status"] for c in criteria.values()]
    if "FAIL" in statuses:
        overall = "FAIL"
    elif "INCONCLUSIVE" in statuses:
        overall = "INCONCLUSIVE"
    else:
        overall = "PASS"
    return {
        "run_dir": run_dir,
        "overall": overall,
        "criteria": criteria,
        "metrics": metrics,
        "manifest": manifest,
        "serial_path": serial_path,
    }


def format_summary_md(result):
    lines = [
        "# AUT-1600 bench capture summary",
        "",
        "- Run dir: `%s`" % result["run_dir"],
        "- Overall: **%s**" % result["overall"],
        "- Notifies: %d valid / %d invalid" % (
            result["metrics"].get("notify_count", 0),
            result["metrics"].get("invalid_notify_count", 0)),
    ]
    if result["metrics"].get("synthetic"):
        lines.append("- **SYNTHETIC FIXTURE** (parser demo only; not HIL evidence)")
    lines += ["", "| Criterion | Status | Value | Threshold | Note |",
              "|---|---|---|---|---|"]
    for name, c in result["criteria"].items():
        lines.append("| %s | %s | `%s` | %s | %s |" % (
            name, c["status"], json.dumps(c["value"]), c["threshold"], c["note"]))
    lines.append("")
    return "\n".join(lines)


def cmd_parse(args):
    result = evaluate(args.run_dir, expected_hz=args.expected_hz,
                      min_duration_s=args.min_duration_s,
                      serial_path=args.serial_log, max_reboots=args.max_reboots)
    md = format_summary_md(result)
    with open(os.path.join(args.run_dir, "summary.json"), "w", encoding="utf-8") as f:
        json.dump(result, f, indent=2)
    with open(os.path.join(args.run_dir, "summary.md"), "w", encoding="utf-8") as f:
        f.write(md)
    if not args.quiet:
        print(md)
    code = {"PASS": 0, "FAIL": 1, "INCONCLUSIVE": 2}[result["overall"]]
    return code


def main(argv=None):
    ap = argparse.ArgumentParser(description="AutoBrain AUT-1600 BLE soak/capture harness")
    sub = ap.add_subparsers(dest="cmd", required=True)

    def add_common(p):
        p.add_argument("--address", required=True, help="dongle BLE address/UUID")
        p.add_argument("--out", required=True, help="run output directory")
        p.add_argument("--no-pair", action="store_true", help="skip explicit pairing call")
        p.add_argument("--serial-dev", default=None, help="USB serial device (e.g. /dev/ttyUSB0)")
        p.add_argument("--fresh", action="store_true", help="truncate existing logs")
        p.add_argument("--resume-timeout", type=float, default=30.0)

    p_smoke = sub.add_parser("smoke", help="short connect/subscribe/read smoke capture")
    add_common(p_smoke)
    p_smoke.add_argument("--seconds", type=float, default=30.0)
    p_smoke.add_argument("--ecu-clear", action="store_true",
                         help="write 'clear' to DTC char and log freeze after")

    p_soak = sub.add_parser("soak", help="timed soak with disconnect/fault triggers")
    add_common(p_soak)
    p_soak.add_argument("--minutes", type=float, default=60.0)
    p_soak.add_argument("--expected-hz", type=float, default=1.0)
    p_soak.add_argument("--disconnect-plan", default="",
                        help='e.g. "120:10,600:30,1200:60,1800:10,2400:30" (at_s:downtime_s)')
    p_soak.add_argument("--ecu-clear-at", type=float, default=0.0,
                        help="seconds after first notify to write DTC 'clear'")

    p_pull = sub.add_parser("pull-csv", help="pull newest completed trip CSV over BLE")
    p_pull.add_argument("--address", required=True)
    p_pull.add_argument("--out", required=True)
    p_pull.add_argument("--name", default="", help="explicit trip file name (e.g. 20261220_090000.csv)")
    p_pull.add_argument("--no-pair", action="store_true")

    p_noecu = sub.add_parser("noecu", help="30-min silent-bus/no-ECU serial soak")
    p_noecu.add_argument("--out", required=True)
    p_noecu.add_argument("--minutes", type=float, default=30.0)
    p_noecu.add_argument("--serial-dev", default=None, help="USB serial device (required)")
    p_noecu.add_argument("--fresh", action="store_true")

    p_parse = sub.add_parser("parse", help="evaluate run dir vs AUT-1570 §4")
    p_parse.add_argument("--run-dir", required=True)
    p_parse.add_argument("--expected-hz", type=float, default=1.0)
    p_parse.add_argument("--min-duration-s", type=float, default=0.0)
    p_parse.add_argument("--serial-log", default=None)
    p_parse.add_argument("--max-reboots", type=int, default=0)
    p_parse.add_argument("--quiet", action="store_true")

    args = ap.parse_args(argv)
    if args.cmd == "smoke":
        return asyncio.run(_capture(args, "smoke"))
    if args.cmd == "soak":
        return asyncio.run(_capture(args, "soak"))
    if args.cmd == "pull-csv":
        return asyncio.run(_pull_csv(args))
    if args.cmd == "noecu":
        return _noecu(args)
    if args.cmd == "parse":
        return cmd_parse(args)
    return 2


if __name__ == "__main__":
    sys.exit(main())
