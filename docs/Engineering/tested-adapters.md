# Tested OBD2 Adapter Catalog v1.0

Date: 2026-12-24
Tested by: AutoBrain Documentation Manager
Scope: Adapters evaluated for AutoBrain OBD2 support (AUT-398-1).

> **Direction (AUT-427):** AutoBrain supports only the custom AutoBrain OBD2
> adapter (DIY ESP32 + Freematics ONE+ reference). Generic ELM327 adapters
> (VGate iCar Pro, OBDLink, etc.) are **not supported** and listed as avoid.

## Catalog

| Model | Transport | Firmware Tested | Status | Known Issues |
|---|---|---|---|---|
| AutoBrain DIY ESP32 (TWAI CAN + DS3231) | BLE (phone) / standalone | PoC (compile-verified) | recommended | Phone-free logging only; requires build; see firmware repo |
| Freematics ONE+ | BLE/WiFi | reference unit | recommended | Cost (~US$135); reference path |
| VGate iCar Pro (ELM327 clone) | BT | various | avoid | Generic ELM327 path removed (AUT-427) |
| OBDLink MX+ | BT/BLE | various | avoid | Generic ELM327 path removed (AUT-427) |
| Generic "ELM327 v1.5" dongles | BT | unknown | avoid | Unreliable; clone firmware |

## Purchase Links (non-affiliate)
- AutoBrain DIY ESP32 build: https://github.com/CannonFodder151/autobrain-obd2-diy
- Freematics ONE+: https://freematics.com/products/freematics-one-plus/
- ESP32 dev boards: manufacturer sites (Espressif) / major retailers (Amazon, AliExpress) — search "ESP32-WROOM-32 dev board"
- DS3231 RTC module: major retailers (Amazon, AliExpress)

## Known-Bad Clones
Detectable identifiers:
- MAC OUI prefixes commonly seen on clones: `00:1D:A5`, `00:0E:0E`, `A4:CF:12` (verify per unit).
- Firmware string reports `ELM327 v1.5` / `v2.1` while actual chip is PIC18F25K80 clone; AT commands hang on `ATI`.
- Behavior: returns `?` for `01 00`, drops connection under load, no CAN ACK on HS-CAN.

Action: reject on detection; do not pair; log to diagnostics.

## Upgrade Path
Add new adapters here with a version bump and re-test notes. ponytail: catalog is manual; automate validation when >10 adapters.