"""VASS deterministic rule engine (AUT-2482).

Table lookup + status fold. No LLM anywhere in the path. Matches rules on
(mod_category, mod_name, vehicle_class) after free-text normalisation; an
unmatched query returns CONDITIONAL (never a false PASS).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

# Alias maps: free text -> canonical enum value.
_CATEGORY_ALIASES: dict[str, str] = {
    "lighting": "LIGHTING",
    "lights": "LIGHTING",
    "light": "LIGHTING",
    "lamp": "LIGHTING",
    "brakes": "BRAKING",
    "braking": "BRAKING",
    "brake": "BRAKING",
    "susp": "SUSPENSION",
    "suspension": "SUSPENSION",
    "lowering": "SUSPENSION",
    "ride": "SUSPENSION",
    "ride height": "SUSPENSION",
    "engine": "ENGINE",
    "drivetrain": "ENGINE",
    "turbo": "ENGINE",
    "exhaust": "ENGINE",
    "body": "BODY",
    "structure": "BODY",
    "identification": "IDENTIFICATION",
    "compliance plate": "IDENTIFICATION",
    "other": "OTHER",
}

_VEHICLE_CLASS_ALIASES: dict[str, str] = {
    "car": "PASS_CAR",
    "passenger": "PASS_CAR",
    "ma": "PASS_CAR",
    "passenger car": "PASS_CAR",
    "forward control": "FORWARD_CONTROL",
    "mb": "FORWARD_CONTROL",
    "off road": "OFF_ROAD_PASS",
    "off-road": "OFF_ROAD_PASS",
    "mc": "OFF_ROAD_PASS",
    "light truck": "LIGHT_TRUCK",
    "na": "LIGHT_TRUCK",
    "truck light": "LIGHT_TRUCK",
    "medium truck": "MEDIUM_TRUCK",
    "nb": "MEDIUM_TRUCK",
    "heavy truck": "HEAVY_TRUCK",
    "nc": "HEAVY_TRUCK",
    "motorcycle": "MOTORCYCLE",
    "bike": "MOTORCYCLE",
    "heavy bus": "HEAVY_BUS",
    "bus": "HEAVY_BUS",
    "md": "HEAVY_BUS",
}


def normalize_category(raw: str | None) -> str:
    """Map free text to the canonical ModificationCategory value (uppercased)."""
    value = raw or ""
    key = value.strip().lower()
    if key in _CATEGORY_ALIASES:
        return _CATEGORY_ALIASES[key]
    return value.strip().upper()


def normalize_vehicle_class(raw: str | None) -> str:
    """Map free text to the canonical VehicleClass value (uppercased)."""
    value = raw or ""
    key = value.strip().lower()
    if key in _VEHICLE_CLASS_ALIASES:
        return _VEHICLE_CLASS_ALIASES[key]
    return value.strip().upper()


@dataclass
class VASCheckResult:
    status: str
    matched_rules: list[dict[str, Any]] = field(default_factory=list)
    applied_standards: list[str] = field(default_factory=list)
    conditions: list[str] = field(default_factory=list)
    notes: str = ""
    checked_at: datetime | None = None


# Seed rows mirror docs/Engineering/vass/standards-catalog.md (>=10 combos,
# AUT-3723). The DB-backed path reads vass_rules; this in-memory copy keeps the
# pure unit path (and tests) free of a DB dependency.
SEED_RULES: list[dict[str, Any]] = [
    {
        "id": "seed-001", "mod_category": "SUSPENSION", "mod_name": "lift kit",
        "vehicle_class": "PASS_CAR", "standard_type": "ADR",
        "standard_ref": "ADR 42/04", "standard_section": "42.04",
        "standard_title": "ADR 42/04 ride height (current)",
        "default_status": "FAIL", "conditions": None,
        "notes": "Lift kit raises chassis height; verify revised minimum ground clearance.",
        "is_active": True,
    },
    {
        "id": "seed-002", "mod_category": "SUSPENSION", "mod_name": "lift kit",
        "vehicle_class": "LIGHT_TRUCK", "standard_type": "ADR",
        "standard_ref": "ADR 42/04", "standard_section": "42.04",
        "standard_title": "ADR 42/04 ride height (current)",
        "default_status": "PASS", "conditions": None,
        "notes": "Light truck class permits the lift within ADR 42/04 tolerance.",
        "is_active": True,
    },
    {
        "id": "seed-003", "mod_category": "ENGINE", "mod_name": "turbo kit",
        "vehicle_class": "PASS_CAR", "standard_type": "VSI",
        "standard_ref": "VSB6 C.2.3", "standard_section": "C.2.3",
        "standard_title": "VSB6 C.2.3 engine induction (current)",
        "default_status": "CONDITIONAL",
        "conditions": "Exhaust flow and intercooler upgrade within VSB6 limits; installation by a certified fitter.",
        "notes": "Turbo kit requires condition checks before compliance is assured.",
        "is_active": True,
    },
    {
        "id": "seed-004", "mod_category": "ENGINE", "mod_name": "turbo kit",
        "vehicle_class": "MOTORCYCLE", "standard_type": "VSI",
        "standard_ref": "VSB6 C.2.3", "standard_section": "C.2.3",
        "standard_title": "VSB6 C.2.3 engine induction (current)",
        "default_status": "NOT_APPLICABLE", "conditions": None,
        "notes": "VSB6 C.2.3 does not apply to motorcycles.",
        "is_active": True,
    },
    {
        "id": "seed-005", "mod_category": "LIGHTING", "mod_name": "HID / LED conversion",
        "vehicle_class": "PASS_CAR", "standard_type": "ADR",
        "standard_ref": "ADR 42/04", "standard_section": "42.04",
        "standard_title": "ADR 42/04 lighting (current)",
        "default_status": "FAIL", "conditions": None,
        "notes": "Retrofit HID/LED conversion fails ADR lighting requirements.",
        "is_active": True,
    },
    {
        "id": "seed-006", "mod_category": "BRAKING", "mod_name": "brake upgrade",
        "vehicle_class": "PASS_CAR", "standard_type": "ADR",
        "standard_ref": "ADR 28/01", "standard_section": "28.01",
        "standard_title": "ADR 28/01 braking (current)",
        "default_status": "PASS", "conditions": None,
        "notes": "Braking upgrade compliant per ADR 28/01.",
        "is_active": True,
    },
    {
        "id": "seed-007", "mod_category": "BODY", "mod_name": "wide body kit",
        "vehicle_class": "PASS_CAR", "standard_type": "VSI",
        "standard_ref": "VSB6 E.5.1", "standard_section": "E.5.1",
        "standard_title": "VSB6 E.5.1 body and structure (current)",
        "default_status": "CONDITIONAL",
        "conditions": "Structural reinforcements must be engineered and certified.",
        "notes": "Wide body kit depends on structural certification.",
        "is_active": True,
    },
    {
        "id": "seed-008", "mod_category": "ENGINE", "mod_name": "air filter upgrade",
        "vehicle_class": "LIGHT_TRUCK", "standard_type": "ADR",
        "standard_ref": "ADR 13/00", "standard_section": "13.00",
        "standard_title": "ADR 13/00 engine intake (current)",
        "default_status": "PASS", "conditions": None,
        "notes": "Intake upgrade compliant per ADR 13/00.",
        "is_active": True,
    },
    {
        "id": "seed-009", "mod_category": "LIGHTING", "mod_name": "LED headlight",
        "vehicle_class": "MOTORCYCLE", "standard_type": "ADR",
        "standard_ref": "ADR 42/04", "standard_section": "42.04",
        "standard_title": "ADR 42/04 lighting (current)",
        "default_status": "PASS", "conditions": None,
        "notes": "LED headlight compliant per ADR 42/04 for motorcycles.",
        "is_active": True,
    },
    {
        "id": "seed-010", "mod_category": "SUSPENSION", "mod_name": "lowering springs",
        "vehicle_class": "PASS_CAR", "standard_type": "ADR",
        "standard_ref": "ADR 42/04", "standard_section": "42.04",
        "standard_title": "ADR 42/04 ride height (current)",
        "default_status": "FAIL", "conditions": None,
        "notes": "Lowering springs drop ride height; non-compliant.",
        "is_active": True,
    },
    {
        "id": "seed-011", "mod_category": "IDENTIFICATION", "mod_name": "compliance plate relocation",
        "vehicle_class": "PASS_CAR", "standard_type": "VSI",
        "standard_ref": "VSB6 F.1.1", "standard_section": "F.1.1",
        "standard_title": "VSB6 F.1.1 identification (current)",
        "default_status": "NOT_APPLICABLE", "conditions": None,
        "notes": "Relocation does not apply to this category/class combination.",
        "is_active": True,
    },
    {
        "id": "seed-012", "mod_category": "SUSPENSION", "mod_name": "ride height adjustment",
        "vehicle_class": "PASS_CAR", "standard_type": "VSI",
        "standard_ref": "VSB6 C.3.0", "standard_section": "C.3.0",
        "standard_title": "VSB6 C.3.0 suspension - not applicable class",
        "default_status": "NOT_APPLICABLE", "conditions": None,
        "notes": "VSB6 C.3.0 does not apply to passenger car suspension.",
        "is_active": True,
    },
    {
        "id": "seed-013", "mod_category": "SUSPENSION", "mod_name": "lowering springs",
        "vehicle_class": "PASS_CAR", "standard_type": "VSI",
        "standard_ref": "VSB6 C.3.1", "standard_section": "C.3.1",
        "standard_title": "VSB6 C.3.1 lowering springs (current)",
        "default_status": "NOT_APPLICABLE", "conditions": None,
        "notes": "VSB6 C.3.1 does not apply to lowering springs on passenger cars.",
        "is_active": True,
    },
]


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def vass_check(
    mod_category: str,
    mod_name: str,
    vehicle_class: str,
    mod_description: str | None = None,
    db: Any = None,
) -> VASCheckResult:
    """Evaluate a modification against the deterministic rules table.

    Without ``db`` an in-memory seed is used (pure unit path). With ``db`` the
    active ``vass_rules`` rows for the normalised key are loaded and folded.
    """
    cat = normalize_category(mod_category)
    vclass = normalize_vehicle_class(vehicle_class)

    if db is not None:
        from sqlalchemy import select
        from ..models.vass import VASRule

        rows = list(
            db.scalars(
                select(VASRule).where(
                    VASRule.mod_category == cat,
                    VASRule.mod_name == mod_name,
                    VASRule.vehicle_class == vclass,
                    VASRule.is_active.is_(True),
                )
            ).all()
        )
        rule_dicts = [_rule_to_dict(r) for r in rows]
    else:
        rule_dicts = [
            r
            for r in SEED_RULES
            if r["mod_category"] == cat
            and r["mod_name"] == mod_name
            and r["vehicle_class"] == vclass
            and r.get("is_active", True)
        ]

    if not rule_dicts:
        notes = (
            f"No rules matched mod_category={mod_category!r} "
            f"vehicle_class={vehicle_class!r} for mod={mod_name!r}; "
            "manual engineering assessment recommended"
        )
        if mod_description:
            notes += f" | {mod_description}"
        return VASCheckResult(
            status="CONDITIONAL",
            matched_rules=[],
            applied_standards=[],
            conditions=[],
            notes=notes,
            checked_at=_utcnow(),
        )

    status = "PASS"
    standards: list[str] = []
    conditions: list[str] = []
    matched: list[dict[str, Any]] = []
    for r in rule_dicts:
        matched.append(
            {
                "id": r.get("id"),
                "standard_ref": r["standard_ref"],
                "standard_section": r.get("standard_section"),
                "standard_title": r.get("standard_title"),
                "default_status": r["default_status"],
                "conditions": r.get("conditions"),
                "notes": r.get("notes"),
            }
        )
        if r["standard_ref"] not in standards:
            standards.append(r["standard_ref"])
        rs = r["default_status"]
        if rs == "FAIL":
            # FAIL is absorbing and terminal.
            status = "FAIL"
        elif rs == "CONDITIONAL":
            if status != "FAIL":
                status = "CONDITIONAL"
            if r.get("conditions"):
                conditions.append(r["conditions"])
        elif rs == "NOT_APPLICABLE":
            # Only downgrades a still-PASS fold.
            if status == "PASS":
                status = "NOT_APPLICABLE"
        # PASS: no change

    notes = mod_description or ""
    return VASCheckResult(
        status=status,
        matched_rules=matched,
        applied_standards=standards,
        conditions=conditions,
        notes=notes,
        checked_at=_utcnow(),
    )


def _rule_to_dict(row: Any) -> dict[str, Any]:
    return {
        "id": row.id,
        "mod_category": row.mod_category,
        "mod_name": row.mod_name,
        "mod_description": row.mod_description,
        "vehicle_class": row.vehicle_class,
        "standard_type": row.standard_type,
        "standard_ref": row.standard_ref,
        "standard_section": row.standard_section,
        "standard_title": row.standard_title,
        "default_status": row.default_status.value
        if hasattr(row.default_status, "value")
        else row.default_status,
        "conditions": row.conditions,
        "notes": row.notes,
        "is_active": row.is_active,
    }
