"""Versioned diagnostics coverage registry (AUT-401 Phase 0)."""

import json
from pathlib import Path
from typing import Any

_REGISTRY_PATH = Path(__file__).resolve().parent.parent / "registry" / "coverage_matrix.v1.json"


def get_coverage_matrix() -> dict[str, Any]:
    """Return the published coverage matrix version."""
    return json.loads(_REGISTRY_PATH.read_text(encoding="utf-8"))
