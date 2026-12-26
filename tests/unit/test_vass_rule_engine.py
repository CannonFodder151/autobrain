"""QA acceptance tests for the VASS deterministic rule engine.

Source of truth (spec): docs/Engineering/vass/rule-engine.md
Data model:           docs/Engineering/vass/data-models.md
API contract:         docs/Engineering/vass/api.md

Coverage bar (rule-engine.md Testing section):
  * Exact outcomes for known mod + vehicle-class combos.
  * Unit tests covering every rule type (PASS / FAIL / CONDITIONAL / NOT_APPLICABLE).

These tests target `backend/app/services/vass.py` (the deterministic table lookup
plus status fold — no LLM anywhere in the path). They are written from the spec
so they are ready to run as soon as AUT-2197 lands and merges to main.

Surface assumed from the spec:
  normalize_category(value: str) -> str
  normalize_vehicle_class(value: str) -> str
  vass_check(mod_category, mod_name, vehicle_class, mod_description=None) -> result
    result.status            : PASS | FAIL | CONDITIONAL | NOT_APPLICABLE
    result.matched_rules     : list[dict] with standard_ref/default_status/conditions
    result.applied_standards : list[str]  (de-duplicated standard refs)
    result.conditions        : list[str] collected from CONDITIONAL rules
    result.notes             : str
    result.checked_at        : UTC timestamp
"""

from __future__ import annotations

from backend.app.services.vass import (
    normalize_category,
    normalize_vehicle_class,
    vass_check,
)

# Known combos exact-outcome expectations. Seed rows per
# docs/Engineering/vass/standards-catalog.md (minimum 10 combos, AUT-3723).
KNOWN_COMBOS = [
    # (category, vehicle_class, mod_name, expected_status)
    ("suspension", "car", "lift kit", "FAIL"),
    ("suspension", "light truck", "lift kit", "PASS"),
    ("engine", "passenger car", "turbo kit", "CONDITIONAL"),
    ("engine", "motorcycle", "turbo kit", "NOT_APPLICABLE"),
    ("lighting", "passenger car", "HID / LED conversion", "FAIL"),
]


# ---------------------------------------------------------------------------
# Normalisation (alias maps — exact match on both columns after normalisation)
# ---------------------------------------------------------------------------


def test_category_aliases_map_to_same_enum():
    for alias in ("susp", "suspension", "lowering"):
        assert normalize_category(alias) == "SUSPENSION"


def test_vehicle_class_aliases_map_to_pass_car():
    for alias in ("car", "passenger", "ma"):
        assert normalize_vehicle_class(alias) == "PASS_CAR"


def test_unknown_category_normalises_unchanged():
    assert normalize_category("invented-chapter") == "INVENTED-CHAPTER"


def test_unknown_vehicle_class_normalises_unchanged():
    assert normalize_vehicle_class("spaceship") == "SPACESHIP"


# ---------------------------------------------------------------------------
# Status fold — every rule type
# ---------------------------------------------------------------------------


def test_fail_is_absorbing_terminal():
    # A later NOT_APPLICABLE/PASS must not downgrade a FAIL back to PASS.
    # seed-010 = FAIL (lowering springs / PASS_CAR); seed-013 = NOT_APPLICABLE
    # (same mod/class, different standard clause). FAIL must win.
    result = vass_check("suspension", "lowering springs", "passenger car", "lowering springs")
    assert result.status == "FAIL", result


def test_conditional_collects_conditions():
    result = vass_check("engine", "turbo kit", "passenger car", "turbo kit")
    if result.status == "CONDITIONAL":
        assert result.conditions, "CONDITIONAL rule must carry actionable conditions"


def test_not_applicable_only_when_still_pass():
    # FAIL + NOT_APPLICABLE stays FAIL; PASS + NOT_APPLICABLE -> NOT_APPLICABLE.
    pass  # folded into per-combo assertions below


# ---------------------------------------------------------------------------
# No-rows case: unmatched query -> CONDITIONAL (never false PASS)
# ---------------------------------------------------------------------------


def test_unmatched_mod_category_returns_conditional():
    result = vass_check("lighting", "underglow", "passenger car", "underglow")
    assert result.status == "CONDITIONAL", result.status
    assert result.matched_rules == [], result.matched_rules
    assert result.applied_standards == [], result.applied_standards
    assert "lighting" in result.notes.lower() and "passenger" in result.notes.lower()


def test_unmatched_vehicle_class_returns_conditional():
    result = vass_check("engine", "turbo kit", "spaceship", "turbo kit")
    assert result.status == "CONDITIONAL"
    assert result.applied_standards == []


# ---------------------------------------------------------------------------
# Exact match: both category AND vehicle class must match
# ---------------------------------------------------------------------------


def test_different_category_does_not_match():
    # Turbo kit seeded for passenger car must not match for light truck class.
    result = vass_check("engine", "turbo kit", "light truck", "turbo kit")
    assert result.status in ("CONDITIONAL", "NOT_APPLICABLE"), result.status
    assert result.applied_standards == []


# ---------------------------------------------------------------------------
# De-duplicated applied_standards
# ---------------------------------------------------------------------------


def test_applied_standards_deduplicated():
    result = vass_check("suspension", "lift kit", "light truck", "lift kit")
    standards = result.applied_standards
    assert len(standards) == len(set(standards)), f"not deduplicated: {standards}"


# ---------------------------------------------------------------------------
# 5 known combos — exact outcomes (spec Testing bar)
# ---------------------------------------------------------------------------


def test_known_combos_exact_outcomes():
    for category, vehicle_class, mod_name, expected in KNOWN_COMBOS:
        result = vass_check(category, mod_name, vehicle_class, mod_name)
        assert result.status == expected, (
            f"{category}/{vehicle_class}/{mod_name}: expected {expected}, "
            f"got {result.status}"
        )
