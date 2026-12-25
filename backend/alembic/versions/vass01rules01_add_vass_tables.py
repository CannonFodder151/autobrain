"""add vass_rules and vas_checks tables

Revision ID: vass01rules01
Revises: m3rge08
Create Date: 2026-09-20 00:00:00.000000

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "vass01rules01"
down_revision: Union[str, Sequence[str], None] = ("m3rge08", "aut402_repair_hints")
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _vass_rules_table() -> sa.Table:
    return sa.table(
        "vass_rules",
        sa.column("id", sa.String()),
        sa.column("mod_category", sa.String()),
        sa.column("mod_name", sa.String()),
        sa.column("mod_description", sa.Text()),
        sa.column("vehicle_class", sa.String()),
        sa.column("standard_type", sa.String()),
        sa.column("standard_ref", sa.String()),
        sa.column("standard_section", sa.String()),
        sa.column("standard_title", sa.String()),
        sa.column("default_status", sa.String()),
        sa.column("conditions", sa.Text()),
        sa.column("notes", sa.Text()),
        sa.column("is_active", sa.Boolean()),
    )


def upgrade() -> None:
    op.create_table(
        "vass_rules",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("mod_category", sa.String(length=60), nullable=False),
        sa.Column("mod_name", sa.String(length=120), nullable=False),
        sa.Column("mod_description", sa.Text(), nullable=True),
        sa.Column("vehicle_class", sa.String(length=30), nullable=False),
        sa.Column("standard_type", sa.String(length=10), nullable=False),
        sa.Column("standard_ref", sa.String(length=40), nullable=False),
        sa.Column("standard_section", sa.String(length=80), nullable=True),
        sa.Column("standard_title", sa.String(length=200), nullable=True),
        sa.Column("default_status", sa.String(length=20), nullable=False),
        sa.Column("conditions", sa.Text(), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_vass_rules_mod_category", "vass_rules", ["mod_category"])
    op.create_index("ix_vass_rules_mod_name", "vass_rules", ["mod_name"])
    op.create_index("ix_vass_rules_vehicle_class", "vass_rules", ["vehicle_class"])
    op.create_index("ix_vass_rules_is_active", "vass_rules", ["is_active"])
    op.create_table(
        "vas_checks",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("vehicle_id", sa.String(length=36), nullable=True),
        sa.Column("modification_id", sa.String(length=36), nullable=True),
        sa.Column("rule_id", sa.String(length=36), nullable=True),
        sa.Column("mod_category", sa.String(length=60), nullable=False),
        sa.Column("mod_name", sa.String(length=120), nullable=False),
        sa.Column("vehicle_class", sa.String(length=30), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("applied_standards", sa.Text(), nullable=True),
        sa.Column("conditions_met", sa.Text(), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_vas_checks_vehicle_id", "vas_checks", ["vehicle_id"])
    op.create_index("ix_vas_checks_modification_id", "vas_checks", ["modification_id"])

    op.bulk_insert(
        _vass_rules_table(),
        [
            # Turbo kit | passenger car -> ADR 42/04 (engine emissions) FAIL on passenger car
            dict(id="00000000-0000-0000-0000-000000000001", mod_category="ENGINE", mod_name="turbo_kit",
                 mod_description="Aftermarket turbocharger installation",
                 vehicle_class="PASS_CAR", standard_type="ADR", standard_ref="ADR 42/04",
                 standard_section="Clause 11.2", standard_title="ADR 42/04 - Vehicle Emission Control - Amendment 11",
                 default_status="FAIL",
                 conditions=None,
                 notes="Turbocharger not covered by original type approval; requires re-certification",
                 is_active=True),
            # Turbo kit | passenger car -> VSB6 D.4.3 (engine modification) CONDITIONAL
            dict(id="00000000-0000-0000-0000-000000000002", mod_category="ENGINE", mod_name="turbo_kit",
                 mod_description="Aftermarket turbocharger installation",
                 vehicle_class="PASS_CAR", standard_type="VSI", standard_ref="VSI Advisory A1/2020",
                 standard_section="D.4.3", standard_title="VSI Advisory A1/2020 - Engine modifications",
                 default_status="CONDITIONAL",
                 conditions="Certified installer certificate + emissions test report required",
                 notes="Conditional: pass only with installer cert and post-install emissions test",
                 is_active=True),
            # Lift kit | light truck -> VSB6 C.2.3 (suspension/ride height) FAIL
            dict(id="00000000-0000-0000-0000-000000000003", mod_category="SUSPENSION", mod_name="lift_kit",
                 mod_description="Suspension lift raising ride height",
                 vehicle_class="LIGHT_TRUCK", standard_type="VSI", standard_ref="VSB6 C.2.3",
                 standard_section="C.2.3", standard_title="VSB6 Chapter C - Suspension and ride height",
                 default_status="FAIL",
                 conditions=None,
                 notes="Exceeds maximum permitted ride height for NA class",
                 is_active=True),
            # Lift kit | light truck -> ADR 43/04 (vehicle dimensions) NOT_APPLICABLE
            dict(id="00000000-0000-0000-0000-000000000004", mod_category="SUSPENSION", mod_name="lift_kit",
                 mod_description="Suspension lift raising ride height",
                 vehicle_class="LIGHT_TRUCK", standard_type="ADR", standard_ref="ADR 43/04",
                 standard_section=None, standard_title="ADR 43/04 - Vehicle Dimensions",
                 default_status="NOT_APPLICABLE",
                 conditions=None,
                 notes="Dimension limits apply to width/length only, not ride height",
                 is_active=True),
            # HID / LED conversion | heavy vehicle -> VSB6 A.1.2 (lighting) CONDITIONAL
            dict(id="00000000-0000-0000-0000-000000000005", mod_category="LIGHTING", mod_name="hid_led_conversion",
                 mod_description="Headlamp HID/LED bulb conversion",
                 vehicle_class="HEAVY_TRUCK", standard_type="VSI", standard_ref="VSB6 A.1.2",
                 standard_section="A.1.2", standard_title="VSB6 Chapter A - Lighting and signalling",
                 default_status="CONDITIONAL",
                 conditions="Beam pattern must remain compliant; self-levelling required for HID",
                 notes="Conditional: compliant beam pattern and self-levelling for HID",
                 is_active=True),
            # HID / LED conversion | heavy vehicle -> ADR 13/00 PASS
            dict(id="00000000-0000-0000-0000-000000000006", mod_category="LIGHTING", mod_name="hid_led_conversion",
                 mod_description="Headlamp HID/LED bulb conversion",
                 vehicle_class="HEAVY_TRUCK", standard_type="ADR", standard_ref="ADR 13/00",
                 standard_section=None, standard_title="ADR 13/00 - Installation of Lighting and Light-Signalling Devices",
                 default_status="PASS",
                 conditions=None,
                 notes=None,
                 is_active=True),
            # Disc brake upgrade | light truck -> ADR 31/03 PASS
            dict(id="00000000-0000-0000-0000-000000000007", mod_category="BRAKING", mod_name="disc_brake_upgrade",
                 mod_description="Front disc brake upgrade",
                 vehicle_class="LIGHT_TRUCK", standard_type="ADR", standard_ref="ADR 31/03",
                 standard_section=None, standard_title="ADR 31/03 - Brake Systems for Passenger Cars",
                 default_status="PASS",
                 conditions=None,
                 notes=None,
                 is_active=True),
            # Window tint | passenger car -> VSB6 E.5.1 (body/windows) CONDITIONAL
            dict(id="00000000-0000-0000-0000-000000000008", mod_category="BODY", mod_name="window_tint",
                 mod_description="Window tint film application",
                 vehicle_class="PASS_CAR", standard_type="VSI", standard_ref="VSB6 E.5.1",
                 standard_section="E.5.1", standard_title="VSB6 Chapter E - Body and structure",
                 default_status="CONDITIONAL",
                 conditions="Visible light transmission must be >= 35% for front side windows",
                 notes="Conditional: front side windows VLT >= 35%",
                 is_active=True),
            # Non-compliant exhaust | passenger car -> ADR 28/01 FAIL
            dict(id="00000000-0000-0000-0000-000000000009", mod_category="ENGINE", mod_name="non_compliant_exhaust",
                 mod_description="Aftermarket exhaust without muffler certification",
                 vehicle_class="PASS_CAR", standard_type="ADR", standard_ref="ADR 28/01",
                 standard_section=None, standard_title="ADR 28/01 - Exhaust Emission Control",
                 default_status="FAIL",
                 conditions=None,
                 notes="Exhaust system not type-approved for ADR 28/01",
                 is_active=True),
            # Compliance plate | passenger car -> ADR 61/02 PASS
            dict(id="00000000-0000-0000-0000-000000000010", mod_category="IDENTIFICATION", mod_name="compliance_plate",
                 mod_description="Vehicle identification / compliance plate replacement",
                 vehicle_class="PASS_CAR", standard_type="ADR", standard_ref="ADR 61/02",
                 standard_section=None, standard_title="ADR 61/02 - Vehicle Markings",
                 default_status="PASS",
                 conditions=None,
                 notes=None,
                 is_active=True),
            # Retired rule: old suspension rule superseded -> inactive
            dict(id="00000000-0000-0000-0000-000000000011", mod_category="SUSPENSION", mod_name="lowering_springs",
                 mod_description="Lowering springs (retired standard)",
                 vehicle_class="PASS_CAR", standard_type="VSI", standard_ref="VSB6 C.2.3 (superseded)",
                 standard_section="C.2.3", standard_title="VSB6 Chapter C - Superseded",
                 default_status="CONDITIONAL",
                 conditions=None,
                 notes="Superseded row retained for audit; do not match",
                 is_active=False),
        ]
    )
    op.drop_index("ix_vas_checks_modification_id", table_name="vas_checks")
    op.drop_index("ix_vas_checks_vehicle_id", table_name="vas_checks")
    op.drop_table("vas_checks")
    op.drop_index("ix_vass_rules_is_active", table_name="vass_rules")
    op.drop_index("ix_vass_rules_vehicle_class", table_name="vass_rules")
    op.drop_index("ix_vass_rules_mod_name", table_name="vass_rules")
    op.drop_index("ix_vass_rules_mod_category", table_name="vass_rules")
    op.drop_table("vass_rules")
