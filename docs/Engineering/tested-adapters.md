# Tested-Adapter Catalog

Versioned record of OBD-II adapters evaluated for AutoBrain, with current
support status, known issues, non-affiliate purchase links, and indicators for
known bad clones.

| Field | Value |
|-------|-------|
| **Catalog version** | v1.0 |
| **Date** | 2026-12-20 |
| **Tested by** | AutoBrain Engineering / QA (evidence compiled by Documentation Manager from AUT-362, AUT-369, AUT-427, AUT-1570, AUT-1585, AUT-1586, AUT-1599) |
| **Firmware versions tested** | AutoBrain ESP32-DIY `0.2.0` (`firmware/esp32-diy/include/config.h`); historical VGate iCar Pro ELM327 v1.5 bridge (AUT-362); Freematics ONE+ reference sketch (no released version) |

## Version history

| Version | Date | Changes |
|---------|------|---------|
| v1.0 | 2026-12-20 | Initial catalog: AutoBrain ESP32-DIY supported; Freematics reference; legacy/unsupported commercial adapters; clone indicators. |

## Scope and support envelope

The AutoBrain app currently supports **one adapter**: the custom **AutoBrain
OBD2 ESP32 BLE dongle** (firmware in `firmware/esp32-diy/`). Generic ELM327,
OBDLink, VLinker, VGate, and KiWi adapter support was removed in AUT-427 and is
explicitly out of scope per the AUT-1585 scope decision. The app shows
unsupported-adapter guidance rather than attempting to pair them (AUT-1586).

Supported configuration:

- **Adapter:** AutoBrain OBD2 ESP32 BLE dongle (device name `AutoBrain-Tripper`).
- **Transport:** BLE GATT for app sync/provisioning, plus WiFi for unattended
  trip upload on configured boards.
- **Vehicle network:** MY2008+ ISO 15765-4 CAN 11-bit at **500 kbps**.
- **Out of scope / clean-error only:** 250 kbps CAN (AUT-1599), pre-2008
  non-CAN protocols (ISO 9141-2, KWP2000, J1850), 29-bit CAN, multi-frame
  ISO-TP Mode 6, and all commercial ELM327/OBDLink/KiWi adapters. Expansion is
  tracked in AUT-1587.

## Tested adapters

Status meanings: **Recommended** = supported for the envelope above;
**Caution** = exists as an engineering reference or historical path only;
**Avoid** = not compatible with the current AutoBrain app.

| Model | Transport | Firmware version tested | Status | Known issues |
|-------|-----------|-------------------------|--------|--------------|
| AutoBrain OBD2 ESP32 dongle (ESP32-DIY: ESP32-WROOM-32 + MCP2551/SN65HVD230 + DS3231 + NEO-8M) | BLE + WiFi upload | AutoBrain ESP32-DIY `0.2.0` — compile-verified (`pio run`) + host self-check; vehicle HIL pending AUT-1579 / AUT-1597 / AUT-1601 / AUT-1602 | **Recommended** — the only supported adapter | MY2008+ CAN 11-bit 500 kbps only; 250 kbps, non-CAN, 29-bit CAN, and multi-frame Mode 6 are unsupported; deep-sleep current (0.2–1 mA) is a target, not yet measured on hardware; iOS background BLE polling is limited; OTA is not implemented; provisioning is first-write-only and needs factory reset to re-arm |
| Freematics ONE+ Model B (reference buy path) | WiFi/cellular and USB via Freematics SDK; does **not** expose AutoBrain BLE service | Reference sketch only (`firmware/freematics-one-plus/`, requires Freematics SDK; not compile-verified in this repo) | **Caution** — engineering reference, not app-supported | US$135/unit; no AutoBrain BLE service or app sync; vehicle capture test still open (AUT-369 decision gate); not a drop-in AutoBrain dongle |
| VGate iCar Pro (legacy) | Bluetooth Classic SPP (not BLE) | ELM327 v1.5 (historical AUT-362; trip-recorder voltage/RPM model validated) | **Avoid** — historical/unsupported | Cannot pair with current app (generic ELM327 removed, AUT-427); Bluetooth Classic is unavailable to iOS; no onboard storage; recording dies with the phone; widely cloned with varying sleep behavior; odometer PID is not universal |
| VLinker MC+ | BLE + Bluetooth Classic combo | Not tested | **Avoid** — unsupported candidate (expansion: AUT-1587) | Commercial ELM327 adapter cannot pair with AutoBrain's custom BLE service; would need a new adapter layer; iOS background limits remain; listed only as a future BLE parity candidate in historical notes |
| OBDLink MX+ / CX / LX | BLE, Bluetooth Classic, or WiFi depending on model | Not tested | **Avoid** — unsupported | Commercial ELM327/OBDLink adapters do not expose the AutoBrain BLE service; cannot pair; generic adapter support is out of scope (AUT-1585) |
| KiWi BLE adapter | BLE | Not tested | **Avoid** — unsupported | Explicitly called out as unsupported in the app guidance (AUT-1586); cannot pair; no adapter layer planned for v1 |
| Generic ELM327 / "OBDII" / "V-LINK" mini adapters | Bluetooth Classic, BLE, or WiFi variants | Not tested | **Avoid** — unsupported; high clone risk | Clone firmware varies widely; frequent fake `ELM327 v2.1`; unreliable auto-sleep and battery drain; multi-frame hangs; no AutoBrain BLE service |

## Non-affiliate purchase links

AutoBrain has no affiliate or referral relationship with these vendors; links
carry no tracking parameters and AutoBrain earns nothing from them. Prices and
listings change — verify model and firmware before buying.

| Adapter | Purchase / sourcing link | Notes |
|---------|--------------------------|-------|
| AutoBrain OBD2 ESP32 dongle | No first-party storefront yet. Build from the BOM and [NodeMCU-32S build guide](./obd2-dongle/nodemcu32s-build-guide.md); parts are commodity items from AliExpress/eBay. | Only supported adapter. Follow the build guide's part list exactly. |
| Freematics ONE+ Model B | <https://freematics.com/store/> | Manufacturer store; reference only, not app-supported. |
| VGate iCar Pro | <https://www.vgatemall.com/> | Manufacturer store; legacy/historical, unsupported by current app. |
| VLinker MC+ | <https://www.vlinker.com/> | Manufacturer site; untested/unsupported. |
| OBDLink MX+ / CX / LX | <https://www.obdlink.com/> | Manufacturer site; unsupported. |
| Generic ELM327 / KiWi adapters | No link recommended — unsupported and high clone risk. | Use the AutoBrain dongle instead. |

## Known bad clones and detectable identifiers

No counterfeit AutoBrain dongles have been confirmed as of v1.0. The clone
warnings below cover unsupported commercial adapters commonly mis-sold as
"AutoBrain-compatible" or generic OBD-II adapters with unreliable firmware, plus
component-board clones that fail during the DIY build.

**MAC prefix caveat:** v1.0 has no authoritative bad-OUI (MAC prefix) list. The
AutoBrain dongle uses a standard ESP32 module, and clone makers can reuse the
same module OUI, so a MAC prefix is **not** proof of authenticity. Record the
BLE `remoteId`/MAC anyway; the app pins writes to the user-confirmed
`remoteId`, and an unexpected MAC change should trigger the checks below.

| Identifier type | Genuine AutoBrain dongle | Clone / unsupported indicator | How to detect |
|-----------------|--------------------------|-------------------------------|---------------|
| Advertised BLE name | `AutoBrain-Tripper` (firmware `APP_NAME`) | Names such as `OBDII`, `OBD2`, `V-LINK`, `Android-Vlink`, `Vgate`, `VLinker`, `OBDLink`, `KiWi`; also any "AutoBrain" name that does not expose the expected GATT service | Scan from the AutoBrain OBD screen; the app filters for the AutoBrain service UUID or a name containing `autobrain` |
| BLE service UUID | `6E400001-B5A3-F393-E0A9-E50E24DCCA9E` | Missing this service; generic UART GATT (e.g. `FFE0`/`FFE1`) or vendor-proprietary service | BLE GATT discovery; an empty scan shows "No supported AutoBrain adaptor found" |
| BLE characteristics | Trip list `6E400002-…`, provisioning `6E400003-…`, provisioning token `6E400004-…`, trip read `6E400005-…`, DTC `6E400006-…` (0.2.0); main additionally exposes live `6E40000B-…`, freeze frame `6E40000C-…`, readiness `6E40000D-…`, Mode 6 `6E40000E-…`. Device-info chars `6E400007-…` to `6E400009-…` are read by the app when exposed (AUT-1673) | Missing service/characteristics, or a device that advertises the name but not the service | Attempt provisioning/sync; unsupported devices fail service discovery |
| Firmware string | AutoBrain firmware serial boot banner: `AutoBrain-Tripper v0.2.0`; firmware version is `0.2.0` in `config.h`. Device-info firmware characteristic (when exposed) reports the AutoBrain version | `ATI` / `ATZ` returns `ELM327 v1.5`, `ELM327 v1.6`, or `ELM327 v2.1` on generic/commercial adapters. `ELM327 v2.1` is a common fake-clone marker; an ELM327 string on a "supported" dongle means it is not an AutoBrain dongle | Serial monitor at 115200 baud for the boot banner; for ELM327 adapters send `ATI`. Do not send AT commands to the AutoBrain dongle — it speaks the custom BLE protocol, not ELM327 |
| MAC prefix / device ID | Espressif-based ESP32 board; record the BLE `remoteId` | No universal bad OUI. Unknown OUI, reused/cloned vendor OUI, or a changed `remoteId` for the same physical unit is a caution flag, not an automatic reject | Record BLE `remoteId` during scan; verify name + service UUID + firmware together |
| Behavior | Pairs with bonding/LESC, exposes provisioning token, streams trips/DTCs, sleeps with the car, never invents codes | Cannot pair or empty scan; Bluetooth Classic only (invisible to BLE scan); returns `?` or garbage to AT commands; hangs on multi-frame responses; drops link while engine is running; drains car battery after ignition-off; reports ghost DTCs | Observe pairing, a 10+ minute session, ignition-off sleep, and DTC read/clear; log behavior with evidence |
| DIY board clone (ESP32 devkit) | NodeMCU-32S / ESP32-WROOM-32, 38-pin, pin labels matching the build guide; boot log finds DS3231 and CAN | 30-pin layout, missing `3V3`/flash-pin row, mismatched silkscreen labels, or boot log reports `DS3231 not found` / no CAN traffic | Match the board section of the [build guide](./obd2-dongle/nodemcu32s-build-guide.md) and check the 115200 boot log before soldering |

### Known bad-clone entries

- **Generic ELM327 "v2.1" mini adapter** (Bluetooth Classic/BLE/WiFi variants) —
  firmware string `ELM327 v2.1`; often advertises `OBDII` or `V-LINK`; behavior:
  AT command errors, multi-frame hangs, poor sleep/battery drain. Not
  AutoBrain-compatible; **Avoid**.
- **VGate iCar Pro lookalikes** — advertise `V-LINK`, `Android-Vlink`, or
  `Vgate`; report `ELM327 v1.5`; Bluetooth Classic SPP only. Even a genuine
  iCar Pro is **Avoid** for the current app (AUT-427).
- **Commercial BLE ELM327 adapters** (VLinker/OBDLink/KiWi and clones) —
  advertise vendor names and generic UART GATT services, not
  `6E400001-B5A3-F393-E0A9-E50E24DCCA9E`; report an ELM327 firmware string;
  cannot pair with AutoBrain. **Avoid**.
- **Counterfeit "AutoBrain-Tripper"** — none observed as of v1.0. If one
  appears, distinguish it by missing AutoBrain GATT service/characteristics or
  non-AutoBrain firmware; report `remoteId`/MAC, advertised name, service UUIDs,
  and firmware string. Do not rely on MAC prefix alone.
- **NodeMCU-32S / DOIT devkit clones** — check pin labels and layout against
  the build guide; wrong pin maps can leave CAN/RTC/GPS non-functional even
  though the board flashes.

## Detecting and reporting a clone

1. Scan from the AutoBrain OBD screen and record the advertised name,
   `remoteId`/MAC, and whether the AutoBrain service UUID is present.
2. On a real AutoBrain dongle, check the 115200 serial boot banner for
   `AutoBrain-Tripper v0.2.0` and confirm provisioning/sync works.
3. On an ELM327 adapter (never the AutoBrain dongle), send `ATI` and `ATZ` to
   record the firmware string.
4. Report suspected clones with evidence (device ID, firmware string, behavior,
   vehicle model/year) so the next catalog revision can add a confirmed entry.

Update this file with a new version row and date whenever an adapter is tested,
a status changes, or a clone indicator is confirmed.
