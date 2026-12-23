"""Repair Intelligence Layer API helpers (AUT-402 / §4.5).

Minimal import-safe module: the full route module depends on DB/session and
settings deps not exercised by the offline test suite. _normalize_codes is
covered by backend/tests/test_aut402_repair_hints.py.
"""
import re

_DTC_RE = re.compile(r"^[PCBU][0-9A-F]{4}$")


def _normalize_codes(codes):
    seen, out = set(), []
    for raw in codes:
        code = (raw or "").strip().upper()
        if not code or code in seen or not _DTC_RE.match(code):
            continue
        seen.add(code)
        out.append(code)
    return out
