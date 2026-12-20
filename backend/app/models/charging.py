"""Electric vehicle charge sessions (AUT-459).

First-class parity with FuelLog so PHEV/EV charging can be tracked alongside
fuel fills. Efficiency fields are recomputed after every write by
app.services.electricity.recompute_efficiency.
"""

import uuid
from datetime import date, datetime
from typing import TYPE_CHECKING

from sqlalchemy import Date, DateTime, Float, ForeignKey, Integer, String, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.session import Base

if TYPE_CHECKING:
    from app.models.receipt import Receipt


def _uuid() -> str:
    return str(uuid.uuid4())


class ChargeSession(Base):
    __tablename__ = "charge_sessions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    vehicle_id: Mapped[str] = mapped_column(String(36), ForeignKey("vehicles.id"), index=True)
    charge_date: Mapped[date] = mapped_column(Date, index=True)
    odometer_km: Mapped[int] = mapped_column(Integer)
    kwh: Mapped[float] = mapped_column(Float)
    price_per_kwh: Mapped[float] = mapped_column(Float)
    total_cost: Mapped[float] = mapped_column(Float)
    is_full_charge: Mapped[bool] = mapped_column(default=True)
    notes: Mapped[str | None] = mapped_column(String(500))
    distance_km: Mapped[float | None] = mapped_column(Float)
    km_per_kwh: Mapped[float | None] = mapped_column(Float)
    cost_per_km: Mapped[float | None] = mapped_column(Float)
    receipt_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("receipts.id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    receipt: Mapped["Receipt | None"] = relationship(foreign_keys=[receipt_id], lazy="selectin")
