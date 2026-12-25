"""Household sharing API tests: CRUD, vehicle links, members, invites.

Requires the compose Postgres (same as the rest of the suite).
"""

import os

os.environ.setdefault("DATABASE_URL", "postgresql+asyncpg://test-user:test-password@postgres:5432/autobrain")
os.environ.setdefault("SECRET_KEY", "test-secret")
os.environ.setdefault("ADMIN_API_KEY", "test-admin-key-0123456789-0123456789")

import uuid  # noqa: E402

import pytest  # noqa: E402
from httpx import ASGITransport, AsyncClient  # noqa: E402
from sqlalchemy import select  # noqa: E402

from app.core.security import create_access_token, hash_password  # noqa: E402
from app.db.session import SessionLocal  # noqa: E402
from app.main import app  # noqa: E402
from app.models.household import Household, HouseholdInvite, HouseholdMember, HouseholdVehicle  # noqa: E402
from app.models.user import User  # noqa: E402
from app.models.vehicle import Vehicle  # noqa: E402


async def _create_user(db, email: str, display_name: str) -> User:
    user = User(
        email=email,
        display_name=display_name,
        hashed_password=hash_password("hunter22"),
        max_vehicles=3,
    )
    db.add(user)
    await db.commit()
    await db.refresh(user)
    return user


@pytest.mark.asyncio
async def test_household_crud_end_to_end() -> None:
    suffix = uuid.uuid4().hex[:8]
    owner_email = f"owner-{suffix}@example.com"
    member_email = f"member-{suffix}@example.com"

    async with SessionLocal() as db:
        owner = await _create_user(db, owner_email, "Owner")
        member = await _create_user(db, member_email, "Member Person")
        vehicle = Vehicle(user_id=owner.id, nickname="R34 Skyline")
        db.add(vehicle)
        await db.commit()
        await db.refresh(vehicle)
        owner_id = owner.id
        member_id = member.id
        vehicle_id = vehicle.id

    owner_token = create_access_token(owner.id)
    member_token = create_access_token(member.id)

    transport = ASGITransport(app=app)
    headers = {"Authorization": f"Bearer {owner_token}"}

    async with AsyncClient(transport=transport, base_url="http://test") as client:
        # create
        resp = await client.post("/api/v1/households", json={"name": "Family Garage"}, headers=headers)
        assert resp.status_code == 201, resp.text
        household = resp.json()
        assert household["name"] == "Family Garage"
        assert household["owner_user_id"] == owner_id
        household_id = household["id"]

        # list (owner sees it)
        listed = await client.get("/api/v1/households", headers=headers)
        assert listed.status_code == 200
        assert [h["id"] for h in listed.json()] == [household_id]

        # member cannot see it
        other = await client.get(
            "/api/v1/households", headers={"Authorization": f"Bearer {member_token}"}
        )
        assert other.status_code == 200
        assert other.json() == []

        # rename (owner only)
        renamed = await client.patch(
            f"/api/v1/households/{household_id}", json={"name": "Family Garage 2"}, headers=headers
        )
        assert renamed.status_code == 200, renamed.text
        assert renamed.json()["name"] == "Family Garage 2"

        # add vehicle
        added = await client.post(
            f"/api/v1/households/{household_id}/vehicles",
            json={"vehicle_id": vehicle_id},
            headers=headers,
        )
        assert added.status_code == 201, added.text
        assert added.json()["vehicle_count"] == 1

        # invite member (202 generic)
        invited = await client.post(
            f"/api/v1/households/{household_id}/members",
            json={"email": member_email, "role": "viewer"},
            headers=headers,
        )
        assert invited.status_code == 202, invited.text
        invite_id = invited.json()["id"]

        # members (owner)
        members = await client.get(
            f"/api/v1/households/{household_id}/members", headers=headers
        )
        assert members.status_code == 200

        # remove vehicle
        removed = await client.delete(
            f"/api/v1/households/{household_id}/vehicles/{vehicle_id}", headers=headers
        )
        assert removed.status_code == 204, removed.text

    # member sees pending invite
    transport2 = ASGITransport(app=app)
    async with AsyncClient(transport=transport2, base_url="http://test") as client:
        invites = await client.get(
            "/api/v1/household-invites", headers={"Authorization": f"Bearer {member_token}"}
        )
        assert invites.status_code == 200, invites.text
        assert [i["id"] for i in invites.json()] == [invite_id]

        # accept invite
        accepted = await client.post(
            f"/api/v1/household-invites/{invite_id}/accept",
            headers={"Authorization": f"Bearer {member_token}"},
        )
        assert accepted.status_code == 200, accepted.text
        assert accepted.json()["status"] == "accepted"

        # re-accept -> 409
        again = await client.post(
            f"/api/v1/household-invites/{invite_id}/accept",
            headers={"Authorization": f"Bearer {member_token}"},
        )
        assert again.status_code == 409, again.text

    async with SessionLocal() as db:
        accepted_invite = (
            await db.execute(select(HouseholdInvite).where(HouseholdInvite.id == invite_id))
        ).scalar()
        assert accepted_invite.status == "accepted"
        member_row = (
            await db.execute(
                select(HouseholdMember).where(
                    HouseholdMember.household_id == household_id,
                    HouseholdMember.user_id == member_id,
                )
            )
        ).scalar()
        assert member_row is not None
        assert member_row.status == "accepted"

    # delete household (owner)
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        deleted = await client.delete(
            f"/api/v1/households/{household_id}", headers=headers
        )
        assert deleted.status_code == 204, deleted.text

    async with SessionLocal() as db:
        gone = await db.get(Household, household_id)
        assert gone is None
        links = (
            await db.execute(select(HouseholdVehicle).where(HouseholdVehicle.household_id == household_id))
        ).scalars().all()
        assert links == []
        members = (
            await db.execute(select(HouseholdMember).where(HouseholdMember.household_id == household_id))
        ).scalars().all()
        assert members == []
        invites = (
            await db.execute(select(HouseholdInvite).where(HouseholdInvite.household_id == household_id))
        ).scalars().all()
        assert invites == []


@pytest.mark.asyncio
async def test_household_rename_delete_rejected_for_non_owner() -> None:
    suffix = uuid.uuid4().hex[:8]
    owner_email = f"owner2-{suffix}@example.com"
    member_email = f"member2-{suffix}@example.com"

    async with SessionLocal() as db:
        owner = await _create_user(db, owner_email, "Owner")
        member = await _create_user(db, member_email, "Member Person")
        household = Household(owner_user_id=owner.id, name="G")
        db.add(household)
        await db.commit()
        await db.refresh(household)
        household_id = household.id

    member_token = create_access_token(member.id)

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        headers = {"Authorization": f"Bearer {member_token}"}
        renamed = await client.patch(
            f"/api/v1/households/{household_id}", json={"name": "Hacked"}, headers=headers
        )
        assert renamed.status_code == 403, renamed.text
        deleted = await client.delete(
            f"/api/v1/households/{household_id}", headers=headers
        )
        assert deleted.status_code == 403, deleted.text
        addv = await client.post(
            f"/api/v1/households/{household_id}/vehicles",
            json={"vehicle_id": "does-not-exist"},
            headers=headers,
        )
        assert addv.status_code == 403, addv.text
