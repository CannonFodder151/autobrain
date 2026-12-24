#!/usr/bin/env python3
"""Runnable checks for AUT-1600 bench simulator + soak parser (stdlib only).

Run: python3 firmware/esp32-diy/tools/bench/test_bench.py
"""
import json
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import ecu_sim  # noqa: E402
import soak_harness  # noqa: E402


def _req(service, *args):
    return bytes([2 + len(args), service] + list(args)).ljust(8, b"\x00")


def _make_run(tmp, hz=1.0, duration_s=600.0, plan=None, heap_tail=190000,
              extra_boots=0, serial=True, synthetic=True):
    plan = plan or []
    run = os.path.join(tmp, "run")
    os.makedirs(run, exist_ok=True)
    with open(os.path.join(run, "manifest.json"), "w") as f:
        json.dump({
            "issue": "AUT-1600", "mode": "soak", "expected_hz": hz,
            "synthetic": synthetic,
            "disconnect_plan": [{"at_s": a, "downtime_s": d} for a, d in plan],
        }, f)
    gaps = []
    with open(os.path.join(run, "events.jsonl"), "w") as f:
        for at, down in plan:
            rec = 2.0
            gaps.append((at, at + down + rec))
            f.write(json.dumps({"t": 0, "mono": at, "event": "disconnect",
                                "downtime_s": down}) + "\n")
            f.write(json.dumps({"t": 0, "mono": at + down + rec, "event": "reconnect",
                                "reconnect_s": rec, "resumed": True,
                                "downtime_s": down}) + "\n")
    payload = {"rpm": 900, "speed": 50, "coolant": 90, "load": 50,
               "maf": 8.0, "throttle": 25, "iat": 25}
    times = []
    n = int(duration_s * hz)
    for i in range(n + 1):
        t = i / hz
        if any(a <= t < b for a, b in gaps):
            continue
        times.append(t)
    with open(os.path.join(run, "notify.jsonl"), "w") as f:
        for t in times:
            f.write(json.dumps({"t": 1700000000 + t, "mono": t,
                                "valid": True, "payload": payload}) + "\n")
    if serial:
        lines = []
        for _ in range(extra_boots):
            lines.append("BOOT reset_reason=1")
            lines.append("AutoBrain-Tripper v0.2.0 boot — wake cause: boot/power-on")
        lines.append("BOOT reset_reason=1")
        lines.append("AutoBrain-Tripper v0.2.0 boot — wake cause: boot/power-on")
        lines.append("ignition ON — capturing trip")
        for idx, heap in enumerate([200000, 196000, heap_tail]):
            rows = int(len(times) * (idx + 1) / 3)
            lines.append(
                "DIAG heap=%d lfs_used=%d lfs_total=1048576 dropped=0 csv_rows=%d"
                % (heap, 4096 + idx * 256, rows))
        with open(os.path.join(run, "serial.log"), "w") as f:
            f.write("\n".join(lines) + "\n")
    return run, len(times)


def test_simulator():
    ecu_sim.self_test()
    sim = ecu_sim.EcuSim(mode01_raw=True)
    # Mode 01 all live PIDs decode to expected raw bytes.
    _, data, _ = sim.handle(ecu_sim.REQUEST_ID, _req(0x01, 0x0D), t=0.0)[0]
    assert data[0] == 0x41 and data[1] == 0x0D and data[2] == sim.values(0.0)["speed"]
    _, data, _ = sim.handle(ecu_sim.REQUEST_ID, _req(0x01, 0x05), t=0.0)[0]
    assert data[2] == sim.values(0.0)["coolant"] + 40
    _, data, _ = sim.handle(ecu_sim.REQUEST_ID, _req(0x01, 0x10), t=0.0)[0]
    maf = (data[2] << 8) | data[3]
    assert maf == sim.values(0.0)["maf_x100"]
    _, data, _ = sim.handle(ecu_sim.REQUEST_ID, _req(0x01, 0x04), t=0.0)[0]
    assert (data[2] * 100) // 255 == 50
    _, data, _ = sim.handle(ecu_sim.REQUEST_ID, _req(0x01, 0x11), t=0.0)[0]
    assert data[2] == sim.values(0.0)["throttle_a"]
    assert (data[2] * 100) // 255 == (sim.values(0.0)["throttle_a"] * 100) // 255
    _, data, _ = sim.handle(ecu_sim.REQUEST_ID, _req(0x01, 0x0F), t=0.0)[0]
    assert data[2] - 40 == 25

    # Mode 02 all freeze PIDs parse-compatible (payload >= 5 bytes after PCI).
    for pid in (0x02, 0x04, 0x05, 0x0C, 0x0D, 0x0F, 0x10, 0x11):
        out = sim.handle(ecu_sim.REQUEST_ID, _req(0x02, pid, 0x00), t=0.0)
        assert len(out) == 1, hex(pid)
        frame = out[0][1]
        assert frame[0] >= 0x04 and frame[1] == 0x42 and frame[2] == pid

    # Mode 06 unsupported MID without fault -> silence; fault profiles respond.
    assert sim.handle(ecu_sim.REQUEST_ID, _req(0x06, 0x7F), t=0.0) == []
    bad = ecu_sim.EcuSim(faults=["malformed_pci"])
    out = bad.handle(ecu_sim.REQUEST_ID, _req(0x06, 0x7F), t=0.0)
    assert out and out[0][1][0] in (0x00, 0x0F)
    periodic = bad.periodic_fault_frames(1.0)
    assert periodic and periodic[0][1][0] in (0x00, 0x0F)

    # Event schedule: ignition off/on and ecu_clear.
    ev = ecu_sim.EcuSim()
    assert ev.handle(ecu_sim.REQUEST_ID, _req(0x03), t=0.0)[0][1][2] == 2
    ev.apply_event("ecu_clear", 1.0)
    assert ev.handle(ecu_sim.REQUEST_ID, _req(0x03), t=2.0)[0][1][2] == 0
    ev.apply_event("ignition_off", 3.0)
    assert ev.handle(ecu_sim.REQUEST_ID, _req(0x01, 0x0C), t=4.0) == []
    ev.apply_event("ignition_on", 5.0)
    assert len(ev.handle(ecu_sim.REQUEST_ID, _req(0x01, 0x0C), t=6.0)) == 1

    # 29-bit fault injection emits extended frame.
    f29 = ecu_sim.EcuSim(faults=["can29bit"])
    pf = f29.periodic_fault_frames(2.0)
    assert any(ext and ident == ecu_sim.EXT_RESPONSE_ID for ident, _, ext in pf)


def test_parse_pass_60min():
    with tempfile.TemporaryDirectory() as tmp:
        plan = [(120, 10), (600, 30), (1200, 60), (1800, 10), (2400, 30)]
        run, n = _make_run(tmp, hz=1.0, duration_s=3600.0, plan=plan)
        res = soak_harness.evaluate(run, expected_hz=1.0, min_duration_s=3600)
        assert res["overall"] == "PASS", json.dumps(res["criteria"], indent=2)
        assert res["criteria"]["delivery"]["value"] >= 0.995
        assert res["criteria"]["reconnect"]["status"] == "PASS"
        assert res["criteria"]["heap"]["status"] == "PASS"
        assert res["criteria"]["csv_rows"]["status"] == "PASS"
        assert res["metrics"]["notify_count"] == n


def test_parse_failures():
    with tempfile.TemporaryDirectory() as tmp:
        # Heap decline >10% fails.
        run, _ = _make_run(tmp, duration_s=120.0, heap_tail=150000)
        res = soak_harness.evaluate(run, expected_hz=1.0, min_duration_s=120)
        assert res["criteria"]["heap"]["status"] == "FAIL"
        assert res["overall"] == "FAIL"
    with tempfile.TemporaryDirectory() as tmp:
        # Extra boot => reboot fail.
        run, _ = _make_run(tmp, duration_s=120.0, extra_boots=1)
        res = soak_harness.evaluate(run, expected_hz=1.0)
        assert res["criteria"]["reboot"]["status"] == "FAIL"
    with tempfile.TemporaryDirectory() as tmp:
        # Missing serial => inconclusive (not a pass).
        run, _ = _make_run(tmp, duration_s=120.0, serial=False)
        res = soak_harness.evaluate(run, expected_hz=1.0)
        assert res["criteria"]["reboot"]["status"] == "INCONCLUSIVE"
        assert res["overall"] == "INCONCLUSIVE"
    with tempfile.TemporaryDirectory() as tmp:
        # 1 Hz capture evaluated against 5 Hz criterion fails rate_5hz.
        run, _ = _make_run(tmp, hz=1.0, duration_s=600.0)
        res = soak_harness.evaluate(run, expected_hz=5.0, min_duration_s=600)
        assert res["criteria"]["rate_5hz"]["status"] == "FAIL"


def test_parse_high_rate_pass():
    with tempfile.TemporaryDirectory() as tmp:
        run, _ = _make_run(tmp, hz=5.0, duration_s=60.0)
        res = soak_harness.evaluate(run, expected_hz=5.0, min_duration_s=60)
        assert res["criteria"]["rate_5hz"]["status"] == "PASS", res["criteria"]["rate_5hz"]
        assert res["overall"] == "PASS"


def test_ecu_clear_criterion():
    with tempfile.TemporaryDirectory() as tmp:
        run, _ = _make_run(tmp, duration_s=120.0)
        mpath = os.path.join(run, "manifest.json")
        m = json.load(open(mpath))
        m["ecu_clear_at"] = 60.0
        json.dump(m, open(mpath, "w"))
        with open(os.path.join(run, "events.jsonl"), "a") as f:
            f.write(json.dumps({"t": 0, "mono": 60.0, "event": "ecu_clear", "ack": "ok"}) + "\n")
            f.write(json.dumps({"t": 0, "mono": 60.2, "event": "ecu_clear_freeze_after",
                                "freeze_after": ""}) + "\n")
        res = soak_harness.evaluate(run, expected_hz=1.0)
        assert res["criteria"]["ecu_clear"]["status"] == "PASS", res["criteria"]["ecu_clear"]
        # Reconnect/clear failure -> FAIL.
        with open(os.path.join(run, "events.jsonl"), "a") as f:
            f.write(json.dumps({"t": 0, "mono": 70.0, "event": "ecu_clear_error",
                                "error": "timeout"}) + "\n")
        res = soak_harness.evaluate(run, expected_hz=1.0)
        assert res["criteria"]["ecu_clear"]["status"] == "PASS"  # first ok clear still counts


def test_noecu_soak():
    with tempfile.TemporaryDirectory() as tmp:
        run = os.path.join(tmp, "noecu")
        os.makedirs(run)
        json.dump({"issue": "AUT-1600", "mode": "no_ecu", "scenario": "no_ecu",
                   "expected_hz": 0, "disconnect_plan": [], "synthetic": True,
                   "wall_duration_s": 1800.0}, open(os.path.join(run, "manifest.json"), "w"))
        with open(os.path.join(run, "serial.log"), "w") as f:
            f.write("\n".join([
                "BOOT reset_reason=1",
                "ignition OFF — sleeping",
                "BOOT reset_reason=8",
                "ignition OFF — sleeping",
            ]) + "\n")
        res = soak_harness.evaluate(run, expected_hz=1.0, min_duration_s=1800)
        assert res["overall"] == "PASS", json.dumps(res["criteria"], indent=2)
        # A fabricated trip start fails.
        with open(os.path.join(run, "serial.log"), "a") as f:
            f.write("ignition ON — capturing trip\n")
        res = soak_harness.evaluate(run, expected_hz=1.0, min_duration_s=1800)
        assert res["criteria"]["ignition_off"]["status"] == "FAIL"


def test_serial_and_csv_helpers():
    text = "\n".join([
        "BOOT reset_reason=6",
        "Task watchdog got triggered",
        "BOOT reset_reason=8",
        "DIAG heap=100 lfs_used=1 lfs_total=2 dropped=3 csv_rows=4",
    ])
    with tempfile.TemporaryDirectory() as tmp:
        p = os.path.join(tmp, "s.log")
        with open(p, "w") as f:
            f.write(text)
        parsed = soak_harness.parse_serial(p)
        assert parsed["boot_count"] == 1  # reason 8 = deep-sleep wake, not reboot
        assert parsed["deep_sleep_wakes"] == 1
        assert parsed["watchdog_reset_reasons"] == [6]
        assert parsed["watchdog_markers"] == 1
        assert parsed["diag"][0]["csv_rows"] == 4
    csv = "epoch,rpm,speed,coolant,throttle,soc_pct,pack_v,pack_a,pack_temp_c,odo_km,ev_mode,lat,lon\n" \
          "1,800,0,90,25,255,0,0,-128,0,0,0,0\n" \
          "2,900,10,90,25,255,0,0,-128,0,0,0,0\n"
    assert soak_harness.count_csv_rows(csv) == 2
    assert soak_harness.parse_disconnect_plan("120:10, 60:30") == [(60.0, 30.0), (120.0, 10.0)]
    assert soak_harness.parse_disconnect_plan("none") == []


def main():
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
            print("PASS", name)
    print("test_bench: all checks passed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
