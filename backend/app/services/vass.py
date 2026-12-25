"""VASS deterministic rule engine.

Table lookup + status fold. No LLM in the path.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Iterable

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.vass import VASRule, ModificationCategory, VehicleClass

# Alias maps: free-text -> canonical enum value.
_CATEGORY_ALIASES: dict[str, str] = {
    "lighting": "LIGHTING", "lights": "LIGHTING", "lamp": "LIGHTING",
    "brakes": "BRAKING", "braking": "BRAKING", "brake": "BRAKING",
    "susp": "SUSPENSION", "suspension": "SUSPENSION", "lowering": "SUSPENSION",
    "ride": "SUSPENSION", "ride height": "SUSPENSION",
    "engine": "ENGINE", "drivetrain": "ENGINE", "turbo": "ENGINE", "exhaust": "ENGINE",
    "body": "BODY", "structure": "BODY",
    "identification": "IDENTIFICATION", "compliance plate": "IDENTIFICATION",
    "other": "OTHER",
}

_VEHICLE_CLASS_ALIASES: dict[str, str] = {
    "car": "PASS_CAR", "passenger": "PASS_CAR", "ma": "PASS_CAR", "passenger car": "PASS_CAR",
    "forward control": "FORWARD_CONTROL", "mb": "FORWARD_CONTROL",
    "off road": "OFF_ROAD_PASS", "off-road": "OFF_ROAD_PASS", "mc": "OFF_ROAD_PASS",
    "light truck": "LIGHT_TRUCK", "na": "LIGHT_TRUCK", "truck light": "LIGHT_TRUCK",
    "medium truck": "MEDIUM_TRUCK", "nb": "MEDIUM_TRUCK",
    "heavy truck": "HEAVY_TRUCK", "nc": "HEAVY_TRUCK",
    "motorcycle": "MOTORCYCLE", "bike": "MOTORCYCLE",
    "heavy bus": "HEAVY_BUS", "bus": "HEAVY_BUS", "md": "HEAVY_BUS",
}


def normalize_category(raw: str) -> str | None:
    key = raw.strip().lower()
    if key in _CATEGORY_ALIASES:
        return _CATEGORY_ALIASES[key]
    # direct enum value
    for c in ModificationCategory:
        if c.value == raw.strip().upper():
            return c.value
    return None


def normalize_vehicle_class(raw: str) -> str | None:
    key = raw.strip().lower()
    if key in _VEHICLE_CLASS_ALIASES:
        return _VEHICLE_CLASS_ALIASES[key]
    for v in VehicleClass:
        if v.value == raw.strip().upper():
            return v.value
    return None


@dataclass
class RuleMatch:
    id: str
    standard_ref: str
    standard_section: str | None
    standard_title: str | None
    default_status: str
    conditions: str | None
    notes: str | None


@dataclass
class FoldResult:
    status: str
    matched_rules: list[RuleMatch] = field(default_factory=list)
    applied_standards: list[str] = field(default_factory=list)
    conditions: list[str] = field(default_factory=list)
    notes: str = ""


def fold_status(rules: Iterable[VASRule]) -> FoldResult:
    status = "PASS"
    matched: list[RuleMatch] = []
    standards: list[str] = []
    conditions: list[str] = []
    for r in rules:
        matched.append(RuleMatch(
            id=r.id, standard_ref=r.standard_ref, standard_section=r.standard_section,
            standard_title=r.standard_title, default_status=r.default_status,
            conditions=r.conditions, notes=r.notes,
        ))
        if r.standard_ref not in standards:
            standards.append(r.standard_ref)
        rs = r.default_status
        if rs == "FAIL":
            status = "FAIL"
        elif rs == "CONDITIONAL":
            if status != "FAIL":
                status = "CONDITIONAL"
            if r.conditions:
                conditions.append(r.conditions)
        elif rs == "NOT_APPLICABLE":
            if status == "PASS":
                status = "NOT_APPLICABLE"
        # PASS: no-op
    return FoldResult(status=status, matched_rules=matched, applied_standards=standards, conditions=conditions)


async def check(db: AsyncSession, mod_category: str, mod_name: str, vehicle_class: str,
               mod_description: str | None = None) -> FoldResult:
    cat = normalize_category(mod_category)
    vclass = normalize_vehicle_class(vehicle_class)
    if cat is None or vclass is None:
        # unmatched -> conditional
        return FoldResult(status="CONDITIONAL", notes="manual engineering assessment recommended")
    rows = await db.scalars(
        select(VASRule).where(
            VASRule.mod_category == cat,
            VASRule.vehicle_class == vclass,
            VASRule.is_active == True,  # noqa: E712
        )
    )
    rules = list(rows)
    if not rules:
        return FoldResult(status="CONDITIONAL", notes=f"manual engineering assessment recommended (no rules for {cat}/{vclass})")
    result = fold_status(rules)
    if not result.notes:
        result.notes = ""
    if mod_description:
        if result.notes:
            result.notes = result.notes + " | " + mod_description
        else:
            result.notes = mod_description
    return result


def encode_standards(standards: list[str]) -> str:
    return json.dumps(standards)
