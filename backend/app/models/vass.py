"""VASS (Vehicle Assessment & Standards System) deterministic rule engine models."""

import enum
import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, Enum as SAEnum, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db.session import Base


def _uuid() -> str:
    return str(uuid.uuid4())


class VehicleClass(str, enum.Enum):
    PASS_CAR = "PASS_CAR"
    FORWARD_CONTROL = "FORWARD_CONTROL"
    OFF_ROAD_PASS = "OFF_ROAD_PASS"
    LIGHT_TRUCK = "LIGHT_TRUCK"
    MEDIUM_TRUCK = "MEDIUM_TRUCK"
    HEAVY_TRUCK = "HEAVY_TRUCK"
    MOTORCYCLE = "MOTORCYCLE"
    HEAVY_BUS = "HEAVY_BUS"


class ModificationCategory(str, enum.Enum):
    LIGHTING = "LIGHTING"
    BRAKING = "BRAKING"
    SUSPENSION = "SUSPENSION"
    ENGINE = "ENGINE"
    BODY = "BODY"
    IDENTIFICATION = "IDENTIFICATION"
    OTHER = "OTHER"


class StandardType(str, enum.Enum):
    ADR = "ADR"
    VSI = "VSI"


class ComplianceStatus(str, enum.Enum):
    PASS = "PASS"
    FAIL = "FAIL"
    CONDITIONAL = "CONDITIONAL"
    NOT_APPLICABLE = "NOT_APPLICABLE"


class VASRule(Base):
    __tablename__ = "vass_rules"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    mod_category: Mapped[str] = mapped_column(String(60), nullable=False, index=True)
    mod_name: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    mod_description: Mapped[str | None] = mapped_column(Text, nullable=True)
    vehicle_class: Mapped[str] = mapped_column(String(30), nullable=False, index=True)
    standard_type: Mapped[str] = mapped_column(String(10), nullable=False)
    standard_ref: Mapped[str] = mapped_column(String(40), nullable=False)
    standard_section: Mapped[str | None] = mapped_column(String(80), nullable=True)
    standard_title: Mapped[str | None] = mapped_column(String(200), nullable=True)
    default_status: Mapped[str] = mapped_column(String(20), nullable=False)
    conditions: Mapped[str | None] = mapped_column(Text, nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())


class VASCheck(Base):
    __tablename__ = "vas_checks"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    vehicle_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)
    modification_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)
    rule_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    mod_category: Mapped[str] = mapped_column(String(60), nullable=False)
    mod_name: Mapped[str] = mapped_column(String(120), nullable=False)
    vehicle_class: Mapped[str] = mapped_column(String(30), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False)
    applied_standards: Mapped[str | None] = mapped_column(Text, nullable=True)
    conditions_met: Mapped[str | None] = mapped_column(Text, nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
