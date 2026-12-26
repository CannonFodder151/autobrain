# AUT-1600 bench capture summary

- Run dir: `example`
- Overall: **PASS**
- Notifies: 12 valid / 0 invalid
- **SYNTHETIC FIXTURE** (parser demo only; not HIL evidence)

| Criterion | Status | Value | Threshold | Note |
|---|---|---|---|---|
| delivery | PASS | `1.0` | >= 0.995 | 1 Hz delivered samples vs expected (excl. planned disconnect downtime) |
| reconnect | NOT_APPLICABLE | `null` | all <= 10 s | no disconnect plan in manifest |
| reboot | PASS | `{"boot_count": 1, "unexpected_reboots": 0, "watchdog_markers": 0, "watchdog_reset_reasons": [], "reset_reasons": [1]}` | unexpected <= 0, watchdog == 0 | source: BOOT reset_reason |
| heap | PASS | `0.597` | <= 10.0 % | ESP.getFreeHeap decline from first to min (n=3) |
| csv_rows | PASS | `{"csv_rows": 12, "notifies": 12, "delta": 0, "dropped_notifies": 0}` | |csv_rows - notifies| <= dropped + 1 | CSV row count vs BLE live notify count |
| live_json | PASS | `{"valid": 12, "invalid": 0}` | valid JSON with rpm,speed,coolant,load,maf,throttle,iat | LIVE-01 payload shape |
| ecu_clear | NOT_APPLICABLE | `null` | ack ok, freeze cleared, live resumes | no ECU-clear trigger configured |
