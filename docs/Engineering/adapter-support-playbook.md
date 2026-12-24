# AutoBrain Adapter Support Playbook

Support playbook for the most common AutoBrain OBD2 adapter failure modes.
Use this when a user reports an adapter problem from the mobile app's OBD
screen or any wizard error state.

**Applies to:** AutoBrain OBD2 ESP32 adapter (BLE) on Android/iOS, via the
mobile app (`lib/screens/obd/obd_screen.dart`). Generic ELM327/BT-SPP
adapters are no longer supported (AUT-427).

**Related docs:**
- [`obd-integration.md`](./obd-integration.md) — architecture & roadmap
- [`obd2-dongle/README.md`](./obd2-dongle/README.md) — firmware builds

**Escalation ladder (all modes):** L1 support → DevOps (firmware) → Backend
Engineer (API) → CTO. Post blockers to Discord #approvals.

---

## 1. No adapters found (scan returns empty)

**Symptoms**
- "Looking for the adaptor…" then "Pair an adaptor once below…" / empty candidate list.
- Auto-connect never fires because no `bleId` is stored.

**Root causes**
- Adapter not powered (no 12 V on OBD-II port / car off).
- Adapter asleep (sleep-on-idle); needs ignition cycle.
- Bluetooth disabled on phone or permissions not granted (`BLUETOOTH_SCAN`/`BLUETOOTH_CONNECT`).
- Adapter already paired to another phone / out of range.
- Wrong adapter (non-AutoBrain generic unit).

**User-facing steps**
1. Turn ignition ON; confirm adapter LED.
2. Toggle phone Bluetooth off/on; grant app BT permissions.
3. Move phone within 1 m of adapter; retry "Pair & sync".
4. Forget any stale pairing in OS BT settings, then re-pair.
5. If still empty, power-cycle adapter (unplug/replug OBD-II).

**Escalation:** L1 → DevOps if hardware suspected; capture adapter serial + phone model.

---

## 2. Pairing fails

**Symptoms**
- Scan finds adapter but selection throws / `DongleBle.scan()` error.
- "Confirm OBD adaptor" dialog errors out.

**Root causes**
- BLE permission denied or location services off (Android scan requirement).
- Adapter in use by another client; GATT connection refused.
- Stale `bleId` cached pointing at a different adapter.

**User-facing steps**
1. Grant location + BT permissions; enable location services.
2. Close other apps using the adapter; retry.
3. Clear cached pairing: Settings → forget adapter, re-pair.
4. Reboot phone if GATT stuck.

**Escalation:** L1 collects error text (`_adapterStatus`); Backend/DevOps if reproducible.

---

## 3. Provisioning fails (WiFi / device key)

**Symptoms**
- Dongle WiFi panel save fails; trips never upload ("upload failed").
- `relayTrips` throws; `deviceId` missing.

**Root causes**
- `DongleConfig.deviceId` null (not provisioned).
- Wrong SSID/pass; adapter not on WiFi.
- Backend rejects device key (401/403).

**User-facing steps**
1. Re-enter SSID + password in Dongle WiFi panel; "Sync now".
2. Confirm adapter joins WiFi (LED).
3. Re-provision device key from admin if 401.

**Escalation:** Backend Engineer (device auth) + DevOps (firmware provisioning).

---

## 4. Sync fails (connect but no data)

**Symptoms**
- "Connecting…" then error in `_adapterStatus`; no trips/codes.
- Auto-connect silently no-ops.

**Root causes**
- Adapter BLE link drops mid-sync (range/interference).
- Firmware crash / unsupported command.
- Backend 5xx on trip relay.

**User-facing steps**
1. Retry "Connect & sync now" near the car.
2. Check `_adapterStatus` error text; note it.
3. If persistent, power-cycle adapter and phone BT.

**Escalation:** DevOps (firmware logs) if adapter-side; Backend if 5xx (check API logs).

---

## 5. Codes won't clear

**Symptoms**
- "Clear codes on the car?" → error; check-engine light stays on.
- Mode-04 command fails.

**Root causes**
- Ignition off (mode 04 requires ignition on).
- Adapter asleep / link dropped.
- Vehicle ECU refuses clear (some ECUs require drive cycle).

**User-facing steps**
1. Turn ignition ON (engine may be off but ignition on).
2. Retry "Clear codes" within 10 s of connect.
3. If ECU rejects, codes clear only after a drive cycle — inform user.

**Escalation:** DevOps if adapter command fails; otherwise expected behavior.

---

## 6. VIN read fails

**Symptoms**
- "Set VIN" manual entry only; mode-09 read returns nothing/garbage.
- Auto-fill never happens (by design — VIN is never written silently).

**Root causes**
- Vehicle ECU doesn't support mode 09 PID 02 (older vehicles).
- Adapter link dropped during read.
- User expects automatic write (not supported — manual confirm required).

**User-facing steps**
1. Use manual "Set VIN" entry (17-char VIN).
2. Retry read with ignition on.
3. Confirm VIN format; save.

**Escalation:** None for unsupported ECUs — document as limitation.

---

## 7. Auto-connect fails

**Symptoms**
- App opens, adapter present, but no auto-sync.
- "Pair an adaptor once below to enable auto-connect."

**Root causes**
- `obd_auto_connect` off or `obd_enabled` false (admin gate).
- No `bleId` stored (never paired).
- BLE permissions revoked.

**User-facing steps**
1. Enable "OBD adaptor" switch (auto-connect).
2. Admin must enable OBD for the account.
3. Pair adapter once via "Pair & sync".
4. Grant BT permissions.

**Escalation:** Backend (settings endpoint) if toggle won't persist.

---

## Logging & evidence

When escalating, capture: issue ID, adapter serial, phone model/OS, app version,
`_adapterStatus` text, and backend response codes. Post to Discord #approvals.
