import os
"""Household management routes (AUT-404). All routes return 404 when the flag is off (A8)."""

import csv
import io
import json
import zipfile
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.core.config import settings
from app.db.session import get_db
from app.models.household import Household
from app.models.vehicle import Vehicle
from app.models.user import User
from app.schemas.analytics import DashboardResponse, DashboardTotals, DashboardVehicle
from app.schemas.household import HouseholdCreate, HouseholdInviteCreate, HouseholdMemberOut, HouseholdOut, HouseholdVehicleLink
from app.services.analytics import compute_vehicle_analytics
from app.services.household import (accept_invite, add_vehicle, create_household, delete_household, deny_invite, invite_member, list_households, list_members, remove_member, remove_vehicle, rename_household)
from app.services.rate_limit import require_household_invite_rate_limit

router = APIRouter(prefix="/households", tags=["households"])


def _flag_or_404() -> None:
    if not (settings.HOUSEHOLDS_ENABLED or os.environ.get("HOUSEHOLDS_ENABLED", "").lower() in ("true", "1", "yes")):
        raise HTTPException(status_code=404, detail="Not found")


async def _household_or_404(db: AsyncSession, household_id: str) -> Household:
    household = await db.get(Household, household_id)
    if not household:
        raise HTTPException(status_code=404, detail="Household not found")
    return household


@router.get("", response_model=list[HouseholdOut])
async def list_households_route(db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)) -> list[Household]:
    _flag_or_404()
    return await list_households(db, user)


@router.post("", response_model=HouseholdOut, status_code=201)
async def create_household_route(payload: HouseholdCreate, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)) -> Household:
    _flag_or_404()
    return await create_household(db, user, payload.name)


@router.patch("/{household_id}", response_model=HouseholdOut)
async def rename_household_route(household_id: str, payload: HouseholdCreate, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)) -> Household:
    _flag_or_404()
    household = await _household_or_404(db, household_id)
    return await rename_household(db, household, user, payload.name)


@router.delete("/{household_id}", status_code=204)
async def delete_household_route(household_id: str, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)) -> None:
    _flag_or_404()
    household = await _household_or_404(db, household_id)
    await delete_household(db, household, user)


@router.post("/{household_id}/vehicles", status_code=204)
async def add_household_vehicle(household_id: str, payload: HouseholdVehicleLink, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)) -> None:
    _flag_or_404()
    household = await _household_or_404(db, household_id)
    await add_vehicle(db, household, payload.vehicle_id, user)


@router.delete("/{household_id}/vehicles/{vehicle_id}", status_code=204)
async def remove_household_vehicle(household_id: str, vehicle_id: str, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)) -> None:
    _flag_or_404()
    household = await _household_or_404(db, household_id)
    await remove_vehicle(db, household, vehicle_id, user)


@router.get("/{household_id}/dashboard", response_model=DashboardResponse)
async def household_dashboard(
    household_id: str,
    date_from: str | None = Query(default=None),
    date_to: str | None = Query(default=None),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
) -> DashboardResponse:
    _flag_or_404()
    household = await _household_or_404(db, household_id)
    if household.owner_user_id != user.id:
        from sqlalchemy import select as _sa_select

        membership = await db.scalar(
            _sa_select(HouseholdMember).where(
                HouseholdMember.household_id == household.id,
                HouseholdMember.user_id == user.id,
                HouseholdMember.status == "accepted",
            )
        )
        if membership is None:
            raise HTTPException(status_code=403, detail="Only household members can view the dashboard.")
    vehicle_ids = [
        v.vehicle_id
        for v in await db.scalars(
            select(HouseholdVehicle.vehicle_id).where(
                HouseholdVehicle.household_id == household.id
            )
        )
    ]
    totals = DashboardTotals(fuel=0.0, service=0.0, mods=0.0, tco=0.0, total_km=0.0)
    monthly: dict[str, dict] = {}
    vehicles_out = []
    for vid in vehicle_ids:
        vehicle = await db.get(Vehicle, vid)
        data = await compute_vehicle_analytics(db, vid, date_from=date_from, date_to=date_to)
        s = data["summary"]
        totals.fuel += s["fuel_total"]
        totals.service += s["service_total"]
        totals.mods += s["mod_total"]
        totals.tco += s["total_cost_of_ownership"]
        totals.total_km += s["total_km_tracked"] or 0.0
        for m in data["monthly"]:
            bucket = monthly.setdefault(m["month"], {"fuel": 0.0, "service": 0.0, "mod": 0.0})
            bucket["fuel"] += m["fuel"]
            bucket["service"] += m["service"]
            bucket["mod"] += m["mod"]
        vehicles_out.append(DashboardVehicle(vehicle_id=vid, nickname=vehicle.nickname if vehicle else None, fuel=s["fuel_total"], service=s["service_total"], mods=s["mod_total"], tco=s["total_cost_of_ownership"]))
    totals.fuel = round(totals.fuel, 2)
    totals.service = round(totals.service, 2)
    totals.mods = round(totals.mods, 2)
    totals.tco = round(totals.tco, 2)
    totals.total_km = round(totals.total_km, 1)
    monthly_list = [{"month": k, "fuel": round(v["fuel"], 2), "service": round(v["service"], 2), "mod": round(v["mod"], 2)} for k, v in sorted(monthly.items())]
    return DashboardResponse(totals=totals, monthly=monthly_list, vehicles=vehicles_out)


@router.get("/{household_id}/export")
async def household_export(
    household_id: str,
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user),
) -> Response:
    """Owner-only privacy-safe household export bundle (AUT-404 AC6).

    ZIP of household.json, vehicles/<id>.json and costs.csv using an explicit
    projection — never raw ``serialize_user``. Secrets, attachments and
    location/PII fields are excluded.
    """
    _flag_or_404()
    household = await _household_or_404(db, household_id)
    if household.owner_user_id != user.id:
        raise HTTPException(status_code=403, detail="Only the household owner can export.")
    from app.services.backup import serialize_household_export

    payload = await serialize_household_export(db, household_id)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d")
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("household.json", json.dumps({
            "household": payload["household"],
            "members": payload["members"],
        }, indent=2).encode("utf-8"))
        for v in payload["vehicles"]:
            zf.writestr(f"vehicles/{v['id']}.json", json.dumps(v, indent=2, default=str).encode("utf-8"))
        costs_buf = io.StringIO()
        writer = csv.DictWriter(costs_buf, fieldnames=["vehicle_id", "nickname", "fuel", "service", "mods", "tco"])
        writer.writeheader()
        for c in payload["costs"]:
            writer.writerow(c)
        zf.writestr("costs.csv", costs_buf.getvalue().encode("utf-8"))
    return Response(
        content=buf.getvalue(),
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="household-{household_id}-{stamp}.zip"'},
    )


@router.post("/{household_id}/members", status_code=202)
async def invite_household_member(household_id: str, payload: HouseholdInviteCreate, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user), _rl: User = Depends(require_household_invite_rate_limit)) -> dict:
    _flag_or_404()
    household = await _household_or_404(db, household_id)
    await invite_member(db, household, payload.email, user)
    return {"message": "If an account exists, an invite has been created."}


@router.get("/{household_id}/members", response_model=list[HouseholdMemberOut])
async def list_household_members(household_id: str, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)) -> list[dict]:
    _flag_or_404()
    household = await _household_or_404(db, household_id)
    return await list_members(db, household, user)


@router.delete("/{household_id}/members/{member_id}", status_code=204)
async def remove_household_member(household_id: str, member_id: str, db: AsyncSession = Depends(get_db), user: User = Depends(get_current_user)) -> None:
    _flag_or_404()
    household = await _household_or_404(db, household_id)
    await remove_member(db, household, member_id, user)
