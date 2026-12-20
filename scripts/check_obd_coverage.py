#!/usr/bin/env python3
"""AUT-1577: scoped OBD coverage gate (>=80% per module and combined)."""

import json
import sys

GATE = 80.0
REQUIRED = (
    "app/api/v1/obd.py",
    "app/api/v1/diagnostics.py",
    "app/models/obd.py",
    "app/schemas/obd.py",
    "app/services/obd_dtc.py",
)


def check(path: str) -> int:
    files = json.load(open(path, encoding="utf-8"))["files"]
    failed = False
    covered = stmts = 0
    for name in REQUIRED:
        if name not in files:
            print(f"FAIL {name}: missing from coverage report")
            failed = True
            continue
        summary = files[name]["summary"]
        pct = summary["percent_covered"]
        stmts += summary["num_statements"]
        covered += summary["covered_lines"]
        status = "PASS" if pct >= GATE else "FAIL"
        if pct < GATE:
            failed = True
        print(f"{status} {name}: {pct:.1f}%")
    combined = (covered / stmts * 100) if stmts else 0.0
    status = "PASS" if combined >= GATE else "FAIL"
    if combined < GATE:
        failed = True
    print(f"{status} combined: {combined:.1f}% (gate {GATE:.0f}%)")
    return 1 if failed else 0


if __name__ == "__main__":
    target = sys.argv[1] if len(sys.argv) > 1 else "obd-coverage.json"
    sys.exit(check(target))
