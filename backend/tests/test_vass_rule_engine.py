"""Unit tests for the VASS deterministic rule engine (AUT-3721).

Covers: normalisation, the status fold for every rule type, FAIL absorbing,
NOT_APPLICABLE-only-when-PASS, de-duped applied_standards, and the no-rows
CONDITIONAL case. Pure functions — no DB required.
"""

import pytest

from app.services import vass as vass_service


class _Rule:
    def __init__(self, ref, status, conditions=None):
        self.id = ref
        self.standard_ref = ref
        self.standard_section = None
        self.standard_title = None
        self.default_status = status
        self.conditions = conditions
        self.notes = None


def test_normalize_category_aliases():
    assert vass_service.normalize_category("susp") == "SUSPENSION"
    assert vass_service.normalize_category("suspension") == "SUSPENSION"
    assert vass_service.normalize_category("lowering") == "SUSPENSION"
    assert vass_service.normalize_category("engine") == "ENGINE"
    assert vass_service.normalize_category("ENGINE") == "ENGINE"
    assert vass_service.normalize_category("garbage") is None


def test_normalize_vehicle_class_aliases():
    assert vass_service.normalize_vehicle_class("light truck") == "LIGHT_TRUCK"
    assert vass_service.normalize_vehicle_class("na") == "LIGHT_TRUCK"
    assert vass_service.normalize_vehicle_class("car") == "PASS_CAR"
    assert vass_service.normalize_vehicle_class("passenger") == "PASS_CAR"
    assert vass_service.normalize_vehicle_class("ma") == "PASS_CAR"
    assert vass_service.normalize_vehicle_class("heavy vehicle") is None
    assert vass_service.normalize_vehicle_class("garbage") is None


def test_fold_pass():
    r = [_Rule("ADR 42/04", "PASS")]
    f = vass_service.fold_status(r)
    assert f.status == "PASS"
    assert f.applied_standards == ["ADR 42/04"]
    assert len(f.matched_rules) == 1


def test_fold_fail_absorbing():
    # FAIL is absorbing: later NOT_APPLICABLE cannot restore PASS.
    r = [_Rule("ADR 28/01", "FAIL"), _Rule("VSB6 C.2.3", "NOT_APPLICABLE")]
    f = vass_service.fold_status(r)
    assert f.status == "FAIL"
    assert f.applied_standards == ["ADR 28/01", "VSB6 C.2.3"]


def test_fold_conditional_collects_conditions():
    r = [_Rule("VSB6 E.5.1", "CONDITIONAL", "VLT >= 35%"),
         _Rule("ADR 13/00", "PASS")]
    f = vass_service.fold_status(r)
    assert f.status == "CONDITIONAL"
    assert f.conditions == ["VLT >= 35%"]
    assert f.applied_standards == ["VSB6 E.5.1", "ADR 13/00"]


def test_fold_not_applicable_only_when_pass():
    # CONDITIONAL then NOT_APPLICABLE stays CONDITIONAL.
    r = [_Rule("VSB6 A.1.2", "CONDITIONAL", "beam ok"),
         _Rule("ADR 43/04", "NOT_APPLICABLE")]
    f = vass_service.fold_status(r)
    assert f.status == "CONDITIONAL"
    # NOT_APPLICABLE with current PASS -> NOT_APPLICABLE
    r = [_Rule("ADR 43/04", "NOT_APPLICABLE")]
    f = vass_service.fold_status(r)
    assert f.status == "NOT_APPLICABLE"


def test_fold_deduped_standards():
    r = [_Rule("ADR 42/04", "FAIL"), _Rule("ADR 42/04", "PASS")]
    f = vass_service.fold_status(r)
    assert f.applied_standards == ["ADR 42/04"]


def test_fold_empty_rules_is_caller_concern():
    # fold_status([]) is not the engine's no-rows behaviour; check() handles it.
    f = vass_service.fold_status([])
    assert f.status == "PASS"
    assert f.applied_standards == []


class _FakeDb:
    def __init__(self, rules):
        self._rules = rules

    async def scalars(self, stmt):
        return self._rules


def test_check_no_rows_conditional():
    import asyncio
    from app.models.vass import VASRule

    r = VASRule(id="r1", mod_category="ENGINE", mod_name="turbo_kit", vehicle_class="PASS_CAR",
                standard_type="ADR", standard_ref="ADR 42/04", default_status="FAIL",
                is_active=True)
    db = _FakeDb([])  # no rows -> CONDITIONAL
    out = asyncio.run(vass_service.check(db, "turbo", "turbo_kit", "car"))
    assert out.status == "CONDITIONAL"
    assert out.applied_standards == []
    assert out.matched_rules == []
    assert out.notes  # explanatory note naming lookup

