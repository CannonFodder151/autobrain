#!/usr/bin/env python3
"""Deterministic OBD-II / CAN ECU bench simulator for AUT-1600 (AUT-1597-BENCH).

Emulates one ISO 15765-4 ECU at 11-bit CAN ID 0x7E8 answering 0x7DF functional
requests. Uses Linux SocketCAN directly (stdlib only, no python-can).

Supported:
  Mode 01  PIDs 0x01 readiness, 0x04 load, 0x05 coolant, 0x0C rpm, 0x0D speed,
           0x0F intake temp, 0x10 MAF, 0x11 throttle, 0x2F fuel level
  Mode 02  freeze frame (DTC + PIDs 04/05/0C/0D/0F/10/11), cleared by Mode 04
  Mode 03  DTC read (P0301, U0100); Mode 04 clear (+ freeze frame)
  Mode 06  single-frame MID responses; multi-frame fault injection

Profiles/faults:
  --profile normal|silent|can29bit
  --faults multiframe_mode6,malformed_pci,can29bit
  --events 120:ignition_off,180:ignition_on,300:ecu_clear
  --mode01-raw  send Mode 01 replies without ISO-TP PCI (only for older
                firmware whose pid_request() did not normalise PCI; standard
                ECUs send [04 41 pid A B], which is the default framing).

SocketCAN setup (500 kbps required by TWAI):
  sudo ip link set can0 up type can bitrate 500000
Dry run without hardware (loopback/self-test):
  python3 ecu_sim.py --self-test
"""
import argparse
import json
import math
import select
import socket
import struct
import sys
import time

REQUEST_ID = 0x7DF
RESPONSE_ID = 0x7E8
EXT_RESPONSE_ID = 0x18DAF110  # 29-bit reply used by the can29bit profile/fault
CAN_EFF_FLAG = 0x80000000
CAN_RTR_FLAG = 0x40000000
CAN_ERR_FLAG = 0x20000000

# Supported single-frame Mode 06 MIDs (MID -> [tid, value_hi, value_lo, b3, b4])
MODE6_SINGLE = {
    0x01: (0x8A, 0x12, 0x34, 0x56, 0x78),
    0x21: (0x8B, 0x01, 0x02, 0x03, 0x04),
    0x41: (0x8C, 0x00, 0x64, 0x00, 0x2A),
    0x46: (0x8D, 0x0B, 0xB8, 0x00, 0x01),
}
MULTI_FRAME_MID = 0x46
FAULTS = ("multiframe_mode6", "malformed_pci", "can29bit")
PROFILES = ("normal", "silent", "can29bit")


def pack_frame(can_id, data, extended=False):
    if extended:
        can_id = (can_id & 0x1FFFFFFF) | CAN_EFF_FLAG
    raw = bytes(data)[:8].ljust(8, b"\x00")
    return struct.pack("=IB3x8s", can_id, min(len(data), 8), raw)


def unpack_frame(buf):
    can_id, dlc, raw = struct.unpack("=IB3x8s", buf[:16])
    extended = bool(can_id & CAN_EFF_FLAG)
    ident = can_id & 0x1FFFFFFF if extended else can_id & 0x7FF
    return ident, raw[: min(dlc, 8)], extended


def isotp_sf(payload):
    """ISO-TP single-frame: PCI byte = payload length, then payload, padded."""
    return bytes([len(payload) & 0x0F]) + bytes(payload)


def _pad(data):
    return bytes(data)[:8].ljust(8, b"\x00")


class EcuSim:
    def __init__(self, profile="normal", mode01_raw=False, faults=()):
        if profile not in PROFILES:
            raise ValueError("unknown profile: %s" % profile)
        if isinstance(faults, str):
            faults = [f.strip() for f in faults.split(",") if f.strip()]
        unknown = [f for f in faults if f not in FAULTS]
        if unknown:
            raise ValueError("unknown fault(s): %s" % ",".join(unknown))
        self.profile = profile
        self.mode01_raw = bool(mode01_raw)
        self.faults = set(faults)
        self.ignition = True
        self.dtcs = [(0x03, 0x01), (0xC1, 0x00)]  # P0301, U0100
        self.freeze_present = True
        self._malformed_toggle = 0
        self.events = []

    # ---- deterministic drive-cycle values (elapsed seconds) ----
    @staticmethod
    def values(t):
        phase = t % 60.0
        rpm = 800 + int(1200 * (0.5 + 0.5 * math.sin(t / 7.0)))
        speed = int(60 + 30 * math.sin(t / 11.0))
        speed = max(0, min(120, speed))
        coolant = 88 + int(3 * math.sin(t / 30.0))
        load_a = 128  # 50 %
        maf_x100 = 900 + int(400 * (0.5 + 0.5 * math.sin(t / 5.0)))
        throttle_a = 64 + int(32 * (0.5 + 0.5 * math.sin(t / 9.0)))
        iat = 25
        return {
            "rpm": rpm,
            "speed": speed,
            "coolant": coolant,
            "load_a": load_a,
            "maf_x100": maf_x100,
            "throttle_a": throttle_a,
            "iat": iat,
            "phase": phase,
        }

    def apply_event(self, name, t=0.0):
        if name == "ignition_off":
            self.ignition = False
        elif name == "ignition_on":
            self.ignition = True
        elif name == "ecu_clear":
            self.dtcs = []
            self.freeze_present = False
        else:
            raise ValueError("unknown event: %s" % name)
        self.events.append((t, name))

    def _frame(self, payload):
        data = _pad(payload)
        extended = self.profile == "can29bit"
        ident = EXT_RESPONSE_ID if extended else RESPONSE_ID
        return (ident, data, extended)

    def _mode01_response(self, pid, t):
        v = self.values(t)
        if pid == 0x0C:
            raw = v["rpm"] * 4
            pl = [0x41, 0x0C, (raw >> 8) & 0xFF, raw & 0xFF]
        elif pid == 0x0D:
            pl = [0x41, 0x0D, v["speed"] & 0xFF]
        elif pid == 0x05:
            pl = [0x41, 0x05, (v["coolant"] + 40) & 0xFF]
        elif pid == 0x04:
            pl = [0x41, 0x04, v["load_a"]]
        elif pid == 0x10:
            pl = [0x41, 0x10, (v["maf_x100"] >> 8) & 0xFF, v["maf_x100"] & 0xFF]
        elif pid == 0x11:
            pl = [0x41, 0x11, v["throttle_a"]]
        elif pid == 0x0F:
            pl = [0x41, 0x0F, (v["iat"] + 40) & 0xFF]
        elif pid == 0x2F:
            pl = [0x41, 0x2F, 128]
        elif pid == 0x01:
            a = (0x80 if self.dtcs else 0x00) | (len(self.dtcs) & 0x7F)
            pl = [0x41, 0x01, a, 0x07, 0x67, 0x00]
        else:
            return None
        if self.mode01_raw:
            return _pad(pl)
        return _pad(isotp_sf(pl))

    def _mode02_response(self, pid):
        if not self.freeze_present or not self.dtcs:
            return None
        frz = {
            0x02: list(self.dtcs[0]),
            0x04: [128],          # load 50 %
            0x05: [130],          # coolant 90 C
            0x0C: [0x17, 0x70],   # rpm 1500
            0x0D: [60],
            0x0F: [65],           # iat 25 C
            0x10: [0x03, 0x20],   # MAF 8.00 g/s
            0x11: [64],           # throttle 25 %
        }
        if pid not in frz:
            return None
        # parse_freeze_pid requires at least 5 payload bytes: 42 PID frame A B
        ab = frz[pid]
        a = ab[0]
        b = ab[1] if len(ab) > 1 else 0
        payload = [0x42, pid, 0x00, a, b]
        return _pad(isotp_sf(payload))

    def _mode03_response(self):
        payload = [0x43, len(self.dtcs) & 0xFF]
        for b1, b2 in self.dtcs[:3]:
            payload += [b1, b2]
        return _pad(isotp_sf(payload))

    def _mode04_response(self):
        self.dtcs = []
        self.freeze_present = False
        return _pad(isotp_sf([0x44]))

    def _malformed_frame(self):
        self._malformed_toggle ^= 1
        if self._malformed_toggle:
            # PCI declares zero payload bytes while body carries 0x46 data.
            return _pad([0x00, 0x46, 0x01, 0x8A, 0x12, 0x34, 0x00, 0x00])
        # PCI declares 15 payload bytes in an 8-byte classic CAN frame.
        return _pad([0x0F, 0x46, 0x01, 0x8A, 0x12, 0x34, 0x00, 0x00])

    def _mode06_response(self, mid):
        if mid == MULTI_FRAME_MID and "multiframe_mode6" in self.faults:
            # ISO-TP First Frame for 0x46 (20 bytes): service 0x46, MID 0x46.
            return _pad([0x10, 0x14, 0x46, mid, 0x01, 0x12, 0x34, 0x56])
        vals = MODE6_SINGLE.get(mid)
        if vals is not None:
            tid, vh, vl, b3, b4 = vals
            payload = [0x46, mid, tid, vh, vl, b3, b4]
            return _pad(isotp_sf(payload))
        if "malformed_pci" in self.faults:
            return self._malformed_frame()
        return None

    def handle(self, can_id, data, t=0.0):
        """Process one CAN frame; return list of (id, data8, extended) replies."""
        if self.profile == "silent":
            return []
        if not self.ignition:
            return []
        if len(data) < 2:
            return []
        if can_id not in (REQUEST_ID, 0x7E0):
            return []
        service = data[1]
        out = []
        if service == 0x01:
            if len(data) < 3:
                return []
            resp = self._mode01_response(data[2], t)
            if resp is not None:
                out.append(self._frame(resp))
        elif service == 0x02:
            if len(data) < 3:
                return []
            resp = self._mode02_response(data[2])
            if resp is not None:
                out.append(self._frame(resp))
        elif service == 0x03:
            out.append(self._frame(self._mode03_response()))
        elif service == 0x04:
            out.append(self._frame(self._mode04_response()))
        elif service == 0x06:
            if len(data) < 3:
                return []
            resp = self._mode06_response(data[2])
            if resp is not None:
                out.append(self._frame(resp))
        return out

    def periodic_fault_frames(self, t):
        """Unsolicited fault frames injected by the main loop (~1 Hz)."""
        out = []
        if not self.ignition or self.profile == "silent":
            return out
        if "malformed_pci" in self.faults:
            out.append(self._frame(self._malformed_frame()))
        if "can29bit" in self.faults:
            v = self.values(t)
            raw = v["rpm"] * 4
            payload = [0x41, 0x0C, (raw >> 8) & 0xFF, raw & 0xFF]
            out.append((EXT_RESPONSE_ID, _pad(isotp_sf(payload)), True))
        return out


def open_socketcan(channel):
    sock = socket.socket(socket.AF_CAN, socket.SOCK_RAW, socket.CAN_RAW)
    try:
        sock.bind((channel,))
    except OSError as exc:
        sock.close()
        raise SystemExit(
            "ERROR: cannot bind SocketCAN %r: %s\n"
            "Set up a 500 kbps CAN interface first:\n"
            "  sudo ip link set %s up type can bitrate 500000"
            % (channel, exc, channel))
    sock.setblocking(False)
    return sock


def parse_events(spec):
    events = []
    if not spec:
        return events
    for item in spec.split(","):
        item = item.strip()
        if not item:
            continue
        at, name = item.split(":", 1)
        events.append((float(at), name.strip()))
    events.sort(key=lambda x: x[0])
    return events


def run_bus(channel, sim, events, duration, log_path=None, verbose=False):
    sock = open_socketcan(channel)
    start = time.monotonic()
    pending = list(events)
    logf = open(log_path, "a", encoding="utf-8") if log_path else None
    last_periodic = -1.0
    try:
        while True:
            now = time.monotonic()
            t = now - start
            if duration > 0 and t >= duration:
                break
            while pending and pending[0][0] <= t:
                _, name = pending.pop(0)
                sim.apply_event(name, t)
                if logf:
                    logf.write(json.dumps({"t": round(t, 3), "event": name}) + "\n")
                    logf.flush()
            if int(t) != int(last_periodic):
                last_periodic = t
                for ident, data, ext in sim.periodic_fault_frames(t):
                    sock.send(pack_frame(ident, data, ext))
                    if logf:
                        logf.write(json.dumps({"t": round(t, 3), "tx": hex(ident),
                                               "data": data.hex(), "ext": ext}) + "\n")
            ready, _, _ = select.select([sock], [], [], 0.02)
            if not ready:
                continue
            buf = sock.recv(16)
            ident, data, ext = unpack_frame(buf)
            replies = sim.handle(ident, data, t)
            for rid, rdata, rext in replies:
                sock.send(pack_frame(rid, rdata, rext))
            if logf:
                logf.write(json.dumps({
                    "t": round(t, 3), "rx": hex(ident), "data": data.hex(),
                    "ext": ext, "replies": len(replies),
                }) + "\n")
                logf.flush()
            if verbose:
                print("RX %s %s -> %d replies" % (hex(ident), data.hex(), len(replies)))
    finally:
        if logf:
            logf.close()
        sock.close()


def _req(service, *args):
    frame = bytes([2 + len(args), service] + list(args)).ljust(8, b"\x00")
    return frame


def self_test():
    # Values decoded the same way firmware does (raw convention).
    sim = EcuSim(mode01_raw=True)
    out = sim.handle(REQUEST_ID, _req(0x01, 0x0C), t=0.0)
    assert len(out) == 1
    ident, data, ext = out[0]
    assert (ident, ext) == (RESPONSE_ID, False)
    assert data[0] == 0x41 and data[1] == 0x0C
    assert ((data[2] << 8) | data[3]) // 4 == sim.values(0.0)["rpm"]

    # Standard ISO-TP framing (default): PCI byte = payload length.
    sim_std = EcuSim()
    _, data, _ = sim_std.handle(REQUEST_ID, _req(0x01, 0x0C), t=0.0)[0]
    assert data[0] == 0x04 and data[1] == 0x41 and data[2] == 0x0C
    assert data[0] & 0x0F == 4

    # Readiness PID 0x01 reflects DTC count.
    _, data, _ = sim_std.handle(REQUEST_ID, _req(0x01, 0x01), t=0.0)[0]
    assert data[0] == 0x06 and data[1] == 0x41 and data[2] == 0x01
    assert data[3] == 0x82 and data[4] == 0x07 and data[5] == 0x67

    # Mode 02 freeze frame.
    _, data, _ = sim_std.handle(REQUEST_ID, _req(0x02, 0x02, 0x00), t=0.0)[0]
    assert data[0] == 0x05 and data[1] == 0x42 and data[2] == 0x02
    assert data[4] == 0x03 and data[5] == 0x01
    _, data, _ = sim_std.handle(REQUEST_ID, _req(0x02, 0x0C, 0x00), t=0.0)[0]
    assert data[1] == 0x42 and data[2] == 0x0C and data[4] == 0x17 and data[5] == 0x70

    # Mode 03 read + Mode 04 clear + freeze cleared.
    _, data, _ = sim_std.handle(REQUEST_ID, _req(0x03), t=0.0)[0]
    assert data[0] == 0x06 and data[1] == 0x43 and data[2] == 2
    assert data[3] == 0x03 and data[4] == 0x01 and data[5] == 0xC1 and data[6] == 0x00
    _, data, _ = sim_std.handle(REQUEST_ID, _req(0x04), t=0.0)[0]
    assert data[0] == 0x01 and data[1] == 0x44
    _, data, _ = sim_std.handle(REQUEST_ID, _req(0x03), t=0.0)[0]
    assert data[1] == 0x43 and data[2] == 0
    assert sim_std.handle(REQUEST_ID, _req(0x02, 0x02, 0x00), t=0.0) == []

    # Mode 06 single-frame.
    _, data, _ = sim_std.handle(REQUEST_ID, _req(0x06, 0x01), t=0.0)[0]
    assert data[0] == 0x07 and data[1] == 0x46 and data[2] == 0x01
    assert data[3] == 0x8A and data[4] == 0x12 and data[5] == 0x34

    # Multi-frame 0x46 Mode 6 fault: first frame is not a valid single-frame 0x46.
    mf = EcuSim(faults=["multiframe_mode6"])
    _, data, _ = mf.handle(REQUEST_ID, _req(0x06, 0x46), t=0.0)[0]
    assert data[0] == 0x10 and data[1] == 0x14 and data[2] == 0x46
    assert (data[0] & 0xF0) == 0x10

    # Malformed PCI fault.
    bad = EcuSim(faults=["malformed_pci"])
    _, data, _ = bad.handle(REQUEST_ID, _req(0x06, 0x7F), t=0.0)[0]
    assert data[0] == 0x00 or data[0] == 0x0F

    # 29-bit profile uses extended IDs; 11-bit filters reject them.
    ext_sim = EcuSim(profile="can29bit")
    out = ext_sim.handle(REQUEST_ID, _req(0x01, 0x0C), t=0.0)
    assert len(out) == 1 and out[0][0] == EXT_RESPONSE_ID and out[0][2] is True

    # Silent profile and ignition events.
    silent = EcuSim(profile="silent")
    assert silent.handle(REQUEST_ID, _req(0x01, 0x0C), t=0.0) == []
    sw = EcuSim()
    sw.apply_event("ignition_off", 1.0)
    assert sw.handle(REQUEST_ID, _req(0x01, 0x0C), t=2.0) == []
    sw.apply_event("ignition_on", 3.0)
    assert len(sw.handle(REQUEST_ID, _req(0x01, 0x0C), t=4.0)) == 1

    # Frame pack/unpack round-trip for 11-bit and 29-bit.
    raw = pack_frame(0x7E8, b"\x04\x41\x0C\x0C\xE8")
    assert unpack_frame(raw) == (0x7E8, b"\x04\x41\x0C\x0C\xE8", False)
    raw = pack_frame(EXT_RESPONSE_ID, b"\x01\x02", extended=True)
    assert unpack_frame(raw) == (EXT_RESPONSE_ID, b"\x01\x02", True)

    # Event schedule parser.
    ev = parse_events("30:ignition_off,60:ignition_on")
    assert ev == [(30.0, "ignition_off"), (60.0, "ignition_on")]
    print("ecu_sim self-test: PASS")


def main(argv=None):
    ap = argparse.ArgumentParser(description="AutoBrain bench ECU simulator (0x7E8, 11-bit 500 kbps)")
    ap.add_argument("--channel", default="can0", help="SocketCAN interface (default can0)")
    ap.add_argument("--profile", choices=PROFILES, default="normal")
    ap.add_argument("--faults", default="", help="comma list: multiframe_mode6,malformed_pci,can29bit")
    ap.add_argument("--events", default="", help="t:event,... (ignition_off,ignition_on,ecu_clear)")
    ap.add_argument("--mode01-raw", action="store_true",
                    help="Mode 01 replies without ISO-TP PCI (older firmware only)")
    ap.add_argument("--duration", type=float, default=0.0, help="seconds; 0 = until Ctrl-C")
    ap.add_argument("--log", default="", help="JSONL tx/rx/event log path")
    ap.add_argument("--verbose", action="store_true")
    ap.add_argument("--self-test", action="store_true")
    args = ap.parse_args(argv)
    if args.self_test:
        self_test()
        return 0
    sim = EcuSim(profile=args.profile, mode01_raw=args.mode01_raw, faults=args.faults)
    events = parse_events(args.events)
    print("ecu_sim: profile=%s mode01_raw=%s faults=%s events=%s channel=%s"
          % (sim.profile, sim.mode01_raw, sorted(sim.faults), events, args.channel))
    try:
        run_bus(args.channel, sim, events, args.duration, args.log or None, args.verbose)
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
