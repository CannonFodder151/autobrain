"""AUT-404 household multi-vehicle acceptance tests (AC1–AC8).

Hit the live FastAPI app against the compose Postgres. Household features are
gated behind ``HOUSEHOLDS_ENABLED``; set it before importing the app so routes
resolve.
"""

import os

os.environ.setdefault("HOUSEHOLDS_ENABLED", "true")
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
from app.models.household import Household, HouseholdMember, HouseholdVehicle  # noqa: E402
from app.models.user import User  # noqa: E402
from app.models.vehicle import Vehicle  # noqa: E402


async def _create_user(db, email, display_name, garage=False):
    user = User(
        email=email,
        display_name=display_name,
        hashed_password=hash_password("hunter22"),
        max_vehicles=5 if garage else 1,
        free_account=not garage,
    )
    db.add(user)
    await db.commit()
    await db.refresh(user)
    return user


async def _authed(token):
    transport = ASGITransport(app=app)
    headers = {"Authorization": f"Bearer {token}"}
    return AsyncClient(transport=transport, base_url="http://test"), headers


@pytest.mark.asyncio
async def test_ac1_invite_flow_and_edge_cases():
    suffix = uuid.uuid4().hex[:8]
    async with SessionLocal() as db:
        owner = await _create_user(db, f"o-{suffix}@example.com", "Owner", garage=True)
        invitee = await _create_user(db, f"i-{suffix}@example.com", "Invitee")
        vehicle = Vehicle(user_id=owner.id, nickname=f"Car {suffix}")
        db.add(vehicle)
        await db.commit()
        await db.refresh(vehicle)
        owner_token = create_access_token(owner.id)
        vehicle_id = vehicle.id
        invitee_email = invitee.email
    client, headers = await _authed(owner_token)

    r = await client.post("/api/v1/households", json={"name": "The Fleet"}, headers=headers)
    assert r.status_code == 201, r.text
    hid = r.json()["id"]

    # generic 202 for known email
    r = await client.post(f"/api/v1/households/{hid}/members", json={"email": invitee_email}, headers=headers)
    assert r.status_code == 202, r.text
    assert r.json()["message"] == "If an account exists, an invite has been created."

    # duplicate -> still 202 no-op
    r = await client.post(f"/api/v1/households/{hid}/members", json={"email": invitee_email}, headers=headers)
    assert r.status_code == 202

    # unknown email -> same 202 (no disclosure); self-invite -> 202 no row
    r = await client.post(f"/api/v1/households/{hid}/members", json={"email": f"nobody-{suffix}@example.com"}, headers=headers)
    assert r.status_code == 202
    r = await client.post(f"/api/v1/households/{hid}/members", json={"email": owner.email}, headers=headers)
    assert r.status_code == 202

    # owner sees pending member with email
    r = await client.get(f"/api/v1/households/{hid}/members", headers=headers)
    assert r.status_code == 200, r.text
    pending = [m for m in r.json() if m["user_id"] == invitee.id]
    assert len(pending) == 1
    assert pending[0]["status"] == "pending"
    assert pending[0].get("email") == invitee_email

    # invitee accepts
    invc, ih = await _authed(create_access_token(invitee.id))
    r = await invc.get("/api/v1/household-invites", headers=ih)
    assert r.status_code == 200 and len(r.json()) == 1
    invite_id = r.json()[0]["id"]
    r = await invc.post(f"/api/v1/household-invites/{invite_id}/accept", headers=ih)
    assert r.status_code == 200, r.text

    # listed in GET /households
    r = await client.get(f"/api/v1/households", headers=headers)
    assert r.status_code == 200
    assert any(h2["id"] == hid for h2 in r.json())


@pytest.mark.asyncio
async def test_ac2_permissions_and_dual_grant():
    suffix = uuid.uuid4().hex[:8]
    async with SessionLocal() as db:
        owner = await _create_user(db, f"o2-{suffix}@example.com", "Owner2", garage=True)
        viewer = await _create_user(db, f"v2-{suffix}@example.com", "Viewer")
        legacy_user = await _create_user(db, f"l2-{suffix}@example.com", "Legacy")
        v1 = Vehicle(user_id=owner.id, nickname=f"V1 {suffix}")
        v2 = Vehicle(user_id=owner.id, nickname=f"V2 {suffix}")
        db.add_all([v1, v2])
        await db.commit()
        await db.refresh(v1)
        await db.refresh(v2)
        owner_token = create_access_token(owner.id)
        viewer_token = create_access_token(viewer.id)
        legacy_token = create_access_token(legacy_user.id)
        v1_id, v2_id = v1.id, v2.id
    oc, oh = await _authed(owner_token)
    vc, vh = await _authed(viewer_token)
    lc, lh = await _authed(legacy_token)

    r = await oc.post("/api/v1/households", json={"name": "H"}, headers=oh)
    assert r.status_code == 201
    hid = r.json()["id"]
    for vid in (v1_id, v2_id):
        r = await oc.post(f"/api/v1/households/{hid}/vehicles", json={"vehicle_id": vid}, headers=oh)
        assert r.status_code == 204, r.text
    r = await oc.post(f"/api/v1/households/{hid}/members", json={"email": viewer.email}, headers=oh)
    assert r.status_code == 202
    r = await vc.get("/api/v1/household-invites", headers=vh)
    inv_id = r.json()[0]["id"]
    r = await vc.post(f"/api/v1/household-invites/{inv_id}/accept", headers=vh)
    assert r.status_code == 200

    # viewer: allowlisted GET works, mutating write -> 403
    r = await vc.get(f"/api/v1/vehicles/{v1_id}", headers=vh)
    assert r.status_code == 200
    r = await vc.post(f"/api/v1/vehicles/{v1_id}/fuel", json={"litres": 10, "price_per_litre": 2, "fill_date": "2026-01-01"}, headers=vh)
    assert r.status_code == 403, r.text

    # legacy share on v2 (not in household) still grants write
    r = await oc.post(f"/api/v1/vehicles/{v2_id}/shares", json={"email": legacy_user.email}, headers=oh)
    assert r.status_code == 201, r.text
    r = await lc.post(f"/api/v1/vehicles/{v2_id}/fuel", json={"litres": 10, "price_per_litre": 2, "fill_date": "2026-01-01"}, headers=lh)
    assert r.status_code == 201, r.text

    # dual-grant: legacy_user accepts household invite for v1 -> legacy row revoked, write on v1 -> 403
    r = await oc.post(f"/api/v1/vehicles/{v1_id}/shares", json={"email": legacy_user.email}, headers=oh)
    assert r.status_code == 201, r.text
    r = await oc.post(f"/api/v1/households/{hid}/members", json={"email": legacy_user.email}, headers=oh)
    assert r.status_code == 202
    r = await lc.get("/api/v1/household-invites", headers=lh)
    inv_id = [i for i in r.json() if i["household_id"] == hid][0]["id"]
    r = await lc.post(f"/api/v1/household-invites/{inv_id}/accept", headers=lh)
    assert r.status_code == 200
    r = await lc.post(f"/api/v1/vehicles/{v1_id}/fuel", json={"litres": 10, "price_per_litre": 2, "fill_date": "2026-01-01"}, headers=lh)
    assert r.status_code == 403, r.text


@pytest.mark.asyncio
async def test_ac4_dashboard_accuracy():
    suffix = uuid.uuid4().hex[:8]
    async with SessionLocal() as db:
        owner = await _create_user(db, f"o4-{suffix}@example.com", "Owner4", garage=True)
        viewer = await _create_user(db, f"v4-{suffix}@example.com", "Viewer4")
        v1 = Vehicle(user_id=owner.id, nickname=f"V1 {suffix}", odometer_km=10000)
        v2 = Vehicle(user_id=owner.id, nickname=f"V2 {suffix}", odometer_km=20000)
        db.add_all([v1, v2])
        await db.commit()
        await db.refresh(v1)
        await db.refresh(v2)
        from app.models.fuel import FuelLog
        from app.models.mod import Modification
        from app.models.service import ServiceRecord
        from datetime import date
        db.add_all([
            FuelLog(vehicle_id=v1.id, litres=50, price_per_litre=2, total_cost=100, fill_date=date(2026,3,1), odometer_km=10000),
            FuelLog(vehicle_id=v2.id, litres=40, price_per_litre=2, total_cost=80, fill_date=date(2026,3,1), odometer_km=20000),
            ServiceRecord(vehicle_id=v1.id, service_date=date(2026,3,1), cost=150, status="completed"),
            ServiceRecord(vehicle_id=v2.id, service_date=date(2026,3,1), cost=50, status="completed"),
            Modification(vehicle_id=v1.id, name="x", cost=200, install_date=date(2026,3,1)),
            Modification(vehicle_id=v2.id, name="y", cost=100, install_date=None),
        ])
        await db.commit()
        owner_token = create_access_token(owner.id)
        viewer_token = create_access_token(viewer.id)
        v1_id, v2_id = v1.id, v2.id
    oc, oh = await _authed(owner_token)
    r = await oc.post("/api/v1/households", json={"name": "H"}, headers=oh)
    assert r.status_code == 201
    hid = r.json()["id"]
    for vid in (v1_id, v2_id):
        r = await oc.post(f"/api/v1/households/{hid}/vehicles", json={"vehicle_id": vid}, headers=oh)
        assert r.status_code == 204
    r = await oc.post(f"/api/v1/households/{hid}/members", json={"email": viewer.email}, headers=oh)
    assert r.status_code == 202
    vc, vh = await _authed(viewer_token)
    r = await vc.get("/api/v1/household-invites", headers=vh)
    inv_id = r.json()[0]["id"]
    r = await vc.post(f"/api/v1/household-invites/{inv_id}/accept", headers=vh)
    assert r.status_code == 200

    r = await oc.get(f"/api/v1/households/{hid}/dashboard?from=2026-03-01&to=2026-03-31", headers=oh)
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["totals"]["fuel"] == 180.0
    assert d["totals"]["service"] == 200.0
    assert d["totals"]["mods"] == 300.0
    assert d["totals"]["tco"] == 680.0
    assert len(d["vehicles"]) == 2
    r = await vc.get(f"/api/v1/households/{hid}/dashboard?from=2026-03-01&to=2026-03-31", headers=vh)
    assert r.status_code == 200
    assert r.json()["totals"] == d["totals"]


@pytest.mark.asyncio
async def test_ac6_export_excludes_secrets():
    suffix = uuid.uuid4().hex[:8]
    async with SessionLocal() as db:
        owner = await _create_user(db, f"o6-{suffix}@example.com", "Owner6", garage=True)
        viewer = await _create_user(db, f"v6-{suffix}@example.com", "Viewer6")
        v1 = Vehicle(user_id=owner.id, nickname=f"V1 {suffix}")
        db.add_all([v1])
        await db.commit()
        await db.refresh(v1)
        from app.models.notification import NotificationPreference
        db.add(NotificationPreference(user_id=viewer.id, vehicle_id=v1.id, discord_webhook_url="https://discord.com/api/webhooks/123/abc", fcm_token="fcm-secret-token"))
        await db.commit()
        owner_token = create_access_token(owner.id)
        viewer_token = create_access_token(viewer.id)
        vid = v1.id
    oc, oh = await _authed(owner_token)
    r = await oc.post("/api/v1/households", json={"name": "H"}, headers=oh)
    hid = r.json()["id"]
    r = await oc.post(f"/api/v1/households/{hid}/vehicles", json={"vehicle_id": vid}, headers=oh)
    assert r.status_code == 204
    vc, vh = await _authed(viewer_token)
    r = await vc.get(f"/api/v1/households/{hid}/export", headers=vh)
    assert r.status_code == 403, r.text
    r = await oc.get(f"/api/v1/households/{hid}/export", headers=oh)
    assert r.status_code == 200, r.text
    text = r.content.decode(errors="ignore")
    assert "fcm_secret_token" not in text
    assert "discord.com/api/webhooks" not in text
    assert "hashed_password" not in text
    assert "fcm_token" not in text
    assert "discord_webhook_url" not in text


@pytest.mark.asyncio
async def test_ac7_delete_vehicle_household_cleanup():
    suffix = uuid.uuid4().hex[:8]
    async with SessionLocal() as db:
        owner = await _create_user(db, f"o7-{suffix}@example.com", "Owner7", garage=True)
        v1 = Vehicle(user_id=owner.id, nickname=f"V1 {suffix}")
        v2 = Vehicle(user_id=owner.id, nickname=f"V2 {suffix}")
        db.add_all([v1, v2])
        await db.commit()
        await db.refresh(v1)
        await db.refresh(v2)
        owner_token = create_access_token(owner.id)
        v1_id, v2_id = v1.id, v2.id
    oc, oh = await _authed(owner_token)
    r = await oc.post("/api/v1/households", json={"name": "H"}, headers=oh)
    hid = r.json()["id"]
    for vid in (v1_id, v2_id):
        r = await oc.post(f"/api/v1/households/{hid}/vehicles", json={"vehicle_id": vid}, headers=oh)
        assert r.status_code == 204
    # delete last remaining vehicle -> household dropped
    r = await oc.delete(f"/api/v1/vehicles/{v1_id}", headers=oh)
    assert r.status_code == 204, r.text
    r = await oc.delete(f"/api/v1/vehicles/{v2_id}", headers=oh)
    assert r.status_code == 204, r.text
    async with SessionLocal() as db:
        assert await db.get(Household, hid) is None
        assert (await db.execute(select(HouseholdVehicle).where(HouseholdVehicle.household_id == hid))).scalars().all() == []
