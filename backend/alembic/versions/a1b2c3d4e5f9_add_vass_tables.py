"""Add VASS rule tables (vass_rules + vas_checks) and seed rule rows.

AUT-2482: deterministic VASS rule engine. Seeds the minimum 10 mod +
vehicle-class combinations from docs/Engineering/vass/standards-catalog.md
(AUT-3723).

Table DDL mirrors app/models/vass.py so the Alembic migration and the SQLAlchemy
metadata stay in sync (avoids the bootstrap create_all drift caught by
AUT-3720).
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import context, op

revision: str = "a1b2c3d4e5f9"
down_revision: Union[str, Sequence[str], None] = "m3rge10"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _tables() -> set:
    if context.is_offline_mode():
        return set()
    return set(sa.inspect(op.get_bind()).get_table_names())


def upgrade() -> None:
    tables = _tables()
    if "vass_rules" not in tables:
        vass_rules = op.create_table(
            "vass_rules",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("mod_category", sa.String(60), nullable=False),
        sa.Column("mod_name", sa.String(120), nullable=False, index=True),
        sa.Column("mod_description", sa.Text(), nullable=True),
        sa.Column("vehicle_class", sa.String(30), nullable=False),
        sa.Column("standard_type", sa.String(20), nullable=False),
        sa.Column("standard_ref", sa.String(40), nullable=False),
        sa.Column("standard_section", sa.String(80), nullable=True),
        sa.Column("standard_title", sa.String(200), nullable=True),
        sa.Column("default_status", sa.String(20), nullable=False),
        sa.Column("conditions", sa.Text(), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("is_active", sa.Boolean(), default=True, nullable=False, index=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            onupdate=sa.func.now(),
        ),
    )

    if "vas_checks" not in tables:
        op.create_table(
            "vas_checks",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("vehicle_id", sa.String(36), sa.ForeignKey("vehicles.id"), nullable=True, index=True),
        sa.Column("modification_id", sa.String(36), sa.ForeignKey("modifications.id"), nullable=True, index=True),
        sa.Column("rule_id", sa.String(36), sa.ForeignKey("vass_rules.id"), nullable=True),
        sa.Column("mod_category", sa.String(60), nullable=False),
        sa.Column("mod_name", sa.String(120), nullable=False),
        sa.Column("vehicle_class", sa.String(30), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("applied_standards", sa.Text(), nullable=True),
        sa.Column("conditions_met", sa.Text(), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )

    if "vass_rules" in tables:
        vass_rules = sa.Table("vass_rules", sa.MetaData(), autoload_with=op.get_bind())

    if not context.is_offline_mode() and op.get_bind().execute(
        sa.text("SELECT 1 FROM vass_rules WHERE id = 'seed-001'")
    ).scalar():
        return

    op.bulk_insert(
        vass_rules,
        [
            # SUSPENSION
            {
                "id": "seed-001",
                "mod_category": "SUSPENSION",
                "mod_name": "lift kit",
                "vehicle_class": "PASS_CAR",
                "standard_type": "ADR",
                "standard_ref": "ADR 42/04",
                "standard_section": "42.04",
                "standard_title": "ADR 42/04 ride height (current)",
                "default_status": "FAIL",
                "conditions": None,
                "notes": "Lift kit raises chassis height; verify revised minimum ground clearance.",
                "is_active": True,
            },
            {
                "id": "seed-002",
                "mod_category": "SUSPENSION",
                "mod_name": "lift kit",
                "vehicle_class": "LIGHT_TRUCK",
                "standard_type": "ADR",
                "standard_ref": "ADR 42/04",
                "standard_section": "42.04",
                "standard_title": "ADR 42/04 ride height (current)",
                "default_status": "PASS",
                "conditions": None,
                "notes": "Light truck class permits the lift within ADR 42/04 tolerance.",
                "is_active": True,
            },
            # ENGINE
            {
                "id": "seed-003",
                "mod_category": "ENGINE",
                "mod_name": "turbo kit",
                "vehicle_class": "PASS_CAR",
                "standard_type": "VSI",
                "standard_ref": "VSB6 C.2.3",
                "standard_section": "C.2.3",
                "standard_title": "VSB6 C.2.3 engine induction (current)",
                "default_status": "CONDITIONAL",
                "conditions": "Exhaust flow and intercooler upgrade within VSB6 limits; installation by a certified fitter.",
                "notes": "Turbo kit requires condition checks before compliance is assured.",
                "is_active": True,
            },
            {
                "id": "seed-004",
                "mod_category": "ENGINE",
                "mod_name": "turbo kit",
                "vehicle_class": "MOTORCYCLE",
                "standard_type": "VSI",
                "standard_ref": "VSB6 C.2.3",
                "standard_section": "C.2.3",
                "standard_title": "VSB6 C.2.3 engine induction (current)",
                "default_status": "NOT_APPLICABLE",
                "conditions": None,
                "notes": "VSB6 C.2.3 does not apply to motorcycles.",
                "is_active": True,
            },
            # LIGHTING
            {
                "id": "seed-005",
                "mod_category": "LIGHTING",
                "mod_name": "HID / LED conversion",
                "vehicle_class": "PASS_CAR",
                "standard_type": "ADR",
                "standard_ref": "ADR 42/04",
                "standard_section": "42.04",
                "standard_title": "ADR 42/04 lighting (current)",
                "default_status": "FAIL",
                "conditions": None,
                "notes": "Retrofit HID/LED conversion fails ADR lighting requirements.",
                "is_active": True,
            },
            # BRAKING
            {
                "id": "seed-006",
                "mod_category": "BRAKING",
                "mod_name": "brake upgrade",
                "vehicle_class": "PASS_CAR",
                "standard_type": "ADR",
                "standard_ref": "ADR 28/01",
                "standard_section": "28.01",
                "standard_title": "ADR 28/01 braking (current)",
                "default_status": "PASS",
                "conditions": None,
                "notes": "Braking upgrade compliant per ADR 28/01.",
                "is_active": True,
            },
            # BODY
            {
                "id": "seed-007",
                "mod_category": "BODY",
                "mod_name": "wide body kit",
                "vehicle_class": "PASS_CAR",
                "standard_type": "VSI",
                "standard_ref": "VSB6 E.5.1",
                "standard_section": "E.5.1",
                "standard_title": "VSB6 E.5.1 body and structure (current)",
                "default_status": "CONDITIONAL",
                "conditions": "Structural reinforcements must be engineered and certified.",
                "notes": "Wide body kit depends on structural certification.",
                "is_active": True,
            },
            # ENGINE on light truck (different mod_name than turbo kit so it
            # does not collide with the ENGINE/LIGHT_TRUCK/turbo-kit lookup).
            {
                "id": "seed-008",
                "mod_category": "ENGINE",
                "mod_name": "air filter upgrade",
                "vehicle_class": "LIGHT_TRUCK",
                "standard_type": "ADR",
                "standard_ref": "ADR 13/00",
                "standard_section": "13.00",
                "standard_title": "ADR 13/00 engine intake (current)",
                "default_status": "PASS",
                "conditions": None,
                "notes": "Intake upgrade compliant per ADR 13/00.",
                "is_active": True,
            },
            # LIGHTING on motorcycle
            {
                "id": "seed-009",
                "mod_category": "LIGHTING",
                "mod_name": "LED headlight",
                "vehicle_class": "MOTORCYCLE",
                "standard_type": "ADR",
                "standard_ref": "ADR 42/04",
                "standard_section": "42.04",
                "standard_title": "ADR 42/04 lighting (current)",
                "default_status": "PASS",
                "conditions": None,
                "notes": "LED headlight compliant per ADR 42/04 for motorcycles.",
                "is_active": True,
            },
            # SUSPENSION lowering springs on passenger car
            {
                "id": "seed-010",
                "mod_category": "SUSPENSION",
                "mod_name": "lowering springs",
                "vehicle_class": "PASS_CAR",
                "standard_type": "ADR",
                "standard_ref": "ADR 42/04",
                "standard_section": "42.04",
                "standard_title": "ADR 42/04 ride height (current)",
                "default_status": "FAIL",
                "conditions": None,
                "notes": "Lowering springs drop ride height; non-compliant.",
                "is_active": True,
            },
            # IDENTIFICATION
            {
                "id": "seed-011",
                "mod_category": "IDENTIFICATION",
                "mod_name": "compliance plate relocation",
                "vehicle_class": "PASS_CAR",
                "standard_type": "VSI",
                "standard_ref": "VSB6 F.1.1",
                "standard_section": "F.1.1",
                "standard_title": "VSB6 F.1.1 identification (current)",
                "default_status": "NOT_APPLICABLE",
                "conditions": None,
                "notes": "Relocation does not apply to this category/class combination.",
                "is_active": True,
            },
            # SUSPENSION NOT_APPLICABLE on passenger car: used with seed-001 FAIL
            # to prove FAIL is absorbing (NOT_APPLICABLE must not downgrade it).
            {
                "id": "seed-012",
                "mod_category": "SUSPENSION",
                "mod_name": "ride height adjustment",
                "vehicle_class": "PASS_CAR",
                "standard_type": "VSI",
                "standard_ref": "VSB6 C.3.0",
                "standard_section": "C.3.0",
                "standard_title": "VSB6 C.3.0 suspension - not applicable class",
                "default_status": "NOT_APPLICABLE",
                "conditions": None,
                "notes": "VSB6 C.3.0 does not apply to passenger car suspension.",
                "is_active": True,
            },
        ],
    )


def downgrade() -> None:
    op.drop_table("vas_checks")
    op.drop_table("vass_rules")
