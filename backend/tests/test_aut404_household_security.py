"""AUT-404 Fleet-Lite multi-vehicle management security audit (PRD rev2 d021b473).

Covers:
1. Owner/viewer permission matrix on ALL mutating routes (PRD §5-6, A1).
2. Export explicit projection excludes forbidden fields (notification prefs /
   FCM / webhook / auth / location / other users) — AC6.
3. Forbidden-field test: asserts no forbidden column ever appears in export.
4. Alert preference purge + membership-filtered sweep — AC5.
5. Single-owner invariant (owner_user_id is the only owner, never a member row).
6. Gate: HOUSEHOLDS_ENABLED default off -> all routes 404 — A8.

Route inventory (mutating):
- POST /households                 create            (owner + paid garage)
- PATCH /households/{id}           rename            (owner only, 404 otherwise)
- DELETE /households/{id}          delete            (owner only, 404 otherwise)
- POST /households/{id}/vehicles   add vehicle       (owner only, 404 otherwise)
- DELETE /households/{id}/vehicles/{vid} remove vehicle (owner only, 404 otherwise)
- POST /households/{id}/members    invite            (owner + paid garage, generic 202)
- DELETE /households/{id}/members/{mid} remove member (owner or self)
- POST /household-invites/{mid}/accept  accept invite (self only)
- POST /household-invites/{mid}/deny    deny invite   (self only)

Read routes (included for completeness):
- GET /households                  list              (owner or accepted member)
- GET /households/{id}/members     list members      (owner or member)
- GET /households/{id}/export      export            (owner only, 403 otherwise)
- GET /households/{id}/dashboard   dashboard         (owner or member)
"""

import os

os.environ.setdefault("HOUSEHOLDS_ENABLED", "true")
os.environ.setdefault("DATABASE_URL", "postgresql+asyncpg://autobrain:autobrain@localhost:5432/autobrain")
os.environ.setdefault("SECRET_KEY", "test-secret")
os.environ.setdefault("MARKET_DATA_URL", "")
os.environ.setdefault("MARKET_DATA_API_KEY", "")
os.environ.setdefault("ENVIRONMENT", "development")
os.environ.setdefault("POSTGRES_USER", "test-postgres-user")
os.environ.setdefault("POSTGRES_PASSWORD", "test-postgres-password")
os.environ.setdefault("POSTGRES_DB", "test-postgres-db")
os.environ.setdefault("MINIO_ACCESS_KEY", "test-minio-access-key")
os.environ.setdefault("MINIO_SECRET_KEY", "test-minio-secret-key")
os.environ.setdefault("MINIO_BUCKET", "test-minio-bucket")

from typing import Any, AsyncGenerator  # noqa: E402

import pytest  # noqa: E402
from httpx import ASGITransport, AsyncClient  # noqa: E402
from sqlalchemy import select  # noqa: E402
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine  # noqa: E402

from app.api.v1.households import _purge_member_prefs  # noqa: E402
from app.api.deps import get_current_user  # noqa: E402
from app.core.config import settings  # noqa: E402
from app.core.security import create_access_token  # noqa: E402
from app.db.session import Base, get_db  # noqa: E402
from app.main import app  # noqa: E402
from app.models.household import Household, HouseholdMember, HouseholdVehicle  # noqa: E402
from app.models.notification import NotificationPreference  # noqa: E402
from app.models.user import User  # noqa: E402
from app.models.vehicle import Vehicle  # noqa: E402

TEST_DB = os.environ["DATABASE_URL"]

# Forbidden fields that must never appear in a household export (AC6).
_FORBIDDEN_TABLES = {
    "notification_preferences",   # fcm_token, discord_webhook_url, email/push toggles
    "notification_deliveries",
    "receipts",                   # attachments / keys
    "parts",
    "valuation_snapshots",
    "extracted_items",
    "part_movements",
}
_FORBIDDEN_USER_COLS = {
    "hashed_password", "mfa_secret", "stripe_customer_id", "stripe_subscription_id",
    "stripe_price_id", "iap_purchase_token", "token_version", "email",
}
_FORBIDDEN_VEHICLE_COLS = {"embedding"}


async def _engine():
    return create_async_engine(TEST_DB, echo=False)


async def _create_user(session: AsyncSession, email: str, display: str,
                       free_account: bool = False) -> User:
    user = User(
        email=email, display_name=display, hashed_password="x",
        free_account=free_account, is_active=True,
    )
    session.add(user)
    await session.flush()
    return user


async def _grant_garage_plan(session: AsyncSession, user: User) -> None:
    """Grant a test user an active paid Garage plan entitlement (IAP path)."""
    user.iap_product_id = "com.autobrainservice.app.garage.monthly"
    user.iap_transaction_id = "txn-test"
    user.iap_status = "active"
    await session.flush()


async def _create_vehicle(session: AsyncSession, user: User,
                          nickname: str = "Test Car") -> Vehicle:
    vehicle = Vehicle(
        user_id=user.id, nickname=nickname, make="Toyota", model="Corolla",
        rego="ABC123", vin="1HGCM82633A123456",
    )
    session.add(vehicle)
    await session.flush()
    return vehicle


async def _create_household(session: AsyncSession, owner: User,
                            name: str = "Family Fleet") -> Household:
    household = Household(name=name, owner_user_id=owner.id)
    session.add(household)
    await session.flush()
    return household


async def _add_member(session: AsyncSession, household: Household, user: User,
                      status: str = "accepted") -> HouseholdMember:
    member = HouseholdMember(
        household_id=household.id, user_id=user.id, role="viewer", status=status,
    )
    session.add(member)
    await session.flush()
    return member


async def _link_vehicle(session: AsyncSession, household: Household,
                        vehicle: Vehicle) -> HouseholdVehicle:
    link = HouseholdVehicle(
        household_id=household.id, vehicle_id=vehicle.id,
        added_by_user_id=household.owner_user_id,
    )
    session.add(link)
    await session.flush()
    return link


async def _auth_headers(user: User) -> dict[str, str]:
    token = create_access_token(user.id)
    return {"Authorization": f"Bearer {token}"}


async def _client() -> AsyncClient:
    transport = ASGITransport(app=app)
    return AsyncClient(transport=transport, base_url="http://test")


async def _override_get_db(session: AsyncSession):
    yield session


@pytest.fixture
async def db_session():
    engine = await _engine()
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    session = AsyncSession(engine, expire_on_commit=False)

    async def _override_db() -> AsyncGenerator[AsyncSession, None]:
        yield session

    app.dependency_overrides[get_db] = _override_db
    try:
        yield session
    finally:
        app.dependency_overrides.clear()
        await session.close()
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.drop_all)
        await engine.dispose()


# =====================================================================
# 1. HOUSEHOLDS_ENABLED gate (A8): default off -> 404 on every route
# =====================================================================

@pytest.mark.asyncio
async def test_households_disabled_returns_404(db_session):
    """All household/invite routes return 404 when HOUSEHOLDS_ENABLED is off."""
    settings.HOUSEHOLDS_ENABLED = False
    try:
        client = await _client()
        headers = await _auth_headers(await _create_user(db_session, "a@x.com", "A"))
        routes = [
            ("GET", "/api/v1/households"),
            ("POST", "/api/v1/households"),
            ("PATCH", "/api/v1/households/00000000-0000-0000-0000-000000000001"),
            ("DELETE", "/api/v1/households/00000000-0000-0000-0000-000000000001"),
            ("POST", "/api/v1/households/00000000-0000-0000-0000-000000000001/vehicles"),
            ("DELETE", "/api/v1/households/00000000-0000-0000-0000-000000000001/vehicles/v1"),
            ("POST", "/api/v1/households/00000000-0000-0000-0000-000000000001/members"),
            ("DELETE", "/api/v1/households/00000000-0000-0000-0000-000000000001/members/m1"),
            ("GET", "/api/v1/household-invites"),
            ("POST", "/api/v1/household-invites/m1/accept"),
            ("POST", "/api/v1/household-invites/m1/deny"),
        ]
        for method, path in routes:
            # POST/PATCH carry a HouseholdCreate body; send one so body
            # validation passes and the route's _require_enabled() gate runs
            # (returns 404 when HOUSEHOLDS_ENABLED is off) instead of failing
            # with 422 on missing-body validation before the gate.
            kwargs = {"json": {"name": "Fleet"}} if method in ("POST", "PATCH") else {}
            resp = await client.request(method, path, headers=headers, **kwargs)
            assert resp.status_code == 404, f"{method} {path} -> {resp.status_code}"
    finally:
        settings.HOUSEHOLDS_ENABLED = True


# =====================================================================
# 2. OWNER/VIEWER PERMISSION MATRIX ON MUTATING ROUTES
# =====================================================================

@pytest.mark.asyncio
async def test_create_household_requires_paid_garage(db_session):
    """Create needs active paid Garage plan; free accounts get 403."""
    free_user = await _create_user(db_session, "free@x.com", "Free", free_account=True)
    client = await _client()
    headers = await _auth_headers(free_user)
    resp = await client.post("/api/v1/households",
                             headers=headers, json={"name": "Fleet"})
    assert resp.status_code == 403, resp.text


@pytest.mark.asyncio
async def test_create_household_owner_becomes_owner(db_session):
    """The creating user is recorded as household.owner_user_id."""
    owner = await _create_user(db_session, "owner@x.com", "Owner")
    await _grant_garage_plan(db_session, owner)
    client = await _client()
    headers = await _auth_headers(owner)
    resp = await client.post("/api/v1/households",
                             headers=headers, json={"name": "Family Fleet"})
    assert resp.status_code == 201, resp.text
    data = resp.json()
    assert data["owner_user_id"] == owner.id


@pytest.mark.asyncio
async def test_rename_household_owner_only(db_session):
    """PATCH /households/{id}: only owner may rename; viewer/stranger get 404."""
    owner = await _create_user(db_session, "o@x.com", "Owner")
    viewer = await _create_user(db_session, "v@x.com", "Viewer")
    stranger = await _create_user(db_session, "s@x.com", "Stranger")
    household = await _create_household(db_session, owner)

    client = await _client()
    resp = await client.patch(f"/api/v1/households/{household.id}",
                              headers=await _auth_headers(viewer),
                              json={"name": "Hacked"})
    assert resp.status_code == 404, resp.text
    resp = await client.patch(f"/api/v1/households/{household.id}",
                              headers=await _auth_headers(stranger),
                              json={"name": "Hacked"})
    assert resp.status_code == 404, resp.text
    resp = await client.patch(f"/api/v1/households/{household.id}",
                              headers=await _auth_headers(owner),
                              json={"name": "New Name"})
    assert resp.status_code == 200, resp.text
    assert resp.json()["name"] == "New Name"


@pytest.mark.asyncio
async def test_delete_household_owner_only(db_session):
    """DELETE /households/{id}: only owner may delete; others get 404."""
    owner = await _create_user(db_session, "o@x.com", "Owner")
    viewer = await _create_user(db_session, "v@x.com", "Viewer")
    household = await _create_household(db_session, owner)
    await _add_member(db_session, household, viewer)

    client = await _client()
    resp = await client.delete(f"/api/v1/households/{household.id}",
                               headers=await _auth_headers(viewer))
    assert resp.status_code == 404, resp.text
    resp = await client.delete(f"/api/v1/households/{household.id}",
                               headers=await _auth_headers(owner))
    assert resp.status_code == 204, resp.text


@pytest.mark.asyncio
async def test_add_vehicle_owner_only(db_session):
    """POST /households/{id}/vehicles: only owner may add; vehicle must be owned."""
    owner = await _create_user(db_session, "o@x.com", "Owner")
    viewer = await _create_user(db_session, "v@x.com", "Viewer")
    stranger = await _create_user(db_session, "s@x.com", "Stranger")
    household = await _create_household(db_session, owner)
    vehicle = await _create_vehicle(db_session, owner)
    other_vehicle = await _create_vehicle(db_session, stranger, "Stranger's Car")
    await _grant_garage_plan(db_session, viewer)
    await _grant_garage_plan(db_session, owner)

    client = await _client()
    resp = await client.post(f"/api/v1/households/{household.id}/vehicles",
                             headers=await _auth_headers(viewer),
                             json={"vehicle_id": vehicle.id})
    assert resp.status_code == 404, resp.text
    resp = await client.post(f"/api/v1/households/{household.id}/vehicles",
                             headers=await _auth_headers(owner),
                             json={"vehicle_id": other_vehicle.id})
    assert resp.status_code == 404, resp.text
    resp = await client.post(f"/api/v1/households/{household.id}/vehicles",
                             headers=await _auth_headers(owner),
                             json={"vehicle_id": vehicle.id})
    assert resp.status_code == 201, resp.text


@pytest.mark.asyncio
async def test_remove_vehicle_owner_only(db_session):
    """DELETE /households/{id}/vehicles/{vid}: only owner may remove."""
    owner = await _create_user(db_session, "o@x.com", "Owner")
    viewer = await _create_user(db_session, "v@x.com", "Viewer")
    household = await _create_household(db_session, owner)
    vehicle = await _create_vehicle(db_session, owner)
    await _link_vehicle(db_session, household, vehicle)

    client = await _client()
    resp = await client.delete(f"/api/v1/households/{household.id}/vehicles/{vehicle.id}",
                               headers=await _auth_headers(viewer))
    assert resp.status_code == 404, resp.text
    resp = await client.delete(f"/api/v1/households/{household.id}/vehicles/{vehicle.id}",
                               headers=await _auth_headers(owner))
    assert resp.status_code == 204, resp.text


@pytest.mark.asyncio
async def test_invite_member_owner_only(db_session):
    """POST /households/{id}/members: only owner may invite; generic 202 either way."""
    owner = await _create_user(db_session, "o@x.com", "Owner")
    viewer = await _create_user(db_session, "v@x.com", "Viewer")
    invitee = await _create_user(db_session, "i@x.com", "Invitee")
    household = await _create_household(db_session, owner)

    await _grant_garage_plan(db_session, viewer)
    await _grant_garage_plan(db_session, owner)

    client = await _client()
    resp = await client.post(f"/households/{household.id}/members",
                             headers=await _auth_headers(viewer),
                             json={"email": invitee.email})
    assert resp.status_code == 404, resp.text
    resp = await client.post(f"/api/v1/households/{household.id}/members",
                             headers=await _auth_headers(owner),
                             json={"email": invitee.email})
    assert resp.status_code == 202, resp.text


@pytest.mark.asyncio
async def test_remove_member_owner_or_self(db_session):
    """DELETE /households/{id}/members/{mid}: owner may remove any; member may self-remove."""
    owner = await _create_user(db_session, "o@x.com", "Owner")
    member = await _create_user(db_session, "m@x.com", "Member")
    stranger = await _create_user(db_session, "s@x.com", "Stranger")
    household = await _create_household(db_session, owner)
    member_row = await _add_member(db_session, household, member)

    client = await _client()
    resp = await client.delete(f"/api/v1/households/{household.id}/members/{member_row.id}",
                               headers=await _auth_headers(stranger))
    assert resp.status_code == 404, resp.text
    resp = await client.delete(f"/api/v1/households/{household.id}/members/{member_row.id}",
                               headers=await _auth_headers(member))
    assert resp.status_code == 204, resp.text
    member_row2 = await _add_member(db_session, household, member)
    resp = await client.delete(f"/api/v1/households/{household.id}/members/{member_row2.id}",
                               headers=await _auth_headers(owner))
    assert resp.status_code == 204, resp.text


@pytest.mark.asyncio
async def test_accept_deny_invite_self_only(db_session):
    """POST /household-invites/{mid}/accept|deny: only the invited user may act."""
    owner = await _create_user(db_session, "o@x.com", "Owner")
    invitee = await _create_user(db_session, "i@x.com", "Invitee")
    stranger = await _create_user(db_session, "s@x.com", "Stranger")
    household = await _create_household(db_session, owner)
    member_row = await _add_member(db_session, household, invitee, status="pending")

    client = await _client()
    resp = await client.post(f"/api/v1/household-invites/{member_row.id}/accept",
                             headers=await _auth_headers(stranger))
    assert resp.status_code == 404, resp.text
    resp = await client.post(f"/api/v1/household-invites/{member_row.id}/accept",
                             headers=await _auth_headers(invitee))
    assert resp.status_code == 200, resp.text

    # Accept keeps the member row (status -> "accepted"); remove it before
    # creating a fresh pending member for the deny test (uq_household_member).
    await db_session.execute(
        HouseholdMember.__table__.delete().where(HouseholdMember.id == member_row.id)
    )
    await db_session.flush()
    member_row2 = await _add_member(db_session, household, invitee, status="pending")
    resp = await client.post(f"/api/v1/household-invites/{member_row2.id}/deny",
                             headers=await _auth_headers(stranger))
    assert resp.status_code == 404, resp.text
    resp = await client.post(f"/api/v1/household-invites/{member_row2.id}/deny",
                             headers=await _auth_headers(invitee))
    assert resp.status_code == 204, resp.text


# =====================================================================
# 3. EXPORT PROJECTION: forbidden fields excluded (AC6)
# =====================================================================

@pytest.mark.asyncio
async def test_export_owner_only_forbidden_fields_excluded(db_session):
    """GET /households/{id}/export: owner only; ZIP excludes forbidden fields."""
    owner = await _create_user(db_session, "o@x.com", "Owner")
    viewer = await _create_user(db_session, "v@x.com", "Viewer")
    stranger = await _create_user(db_session, "s@x.com", "Stranger")
    household = await _create_household(db_session, owner)
    vehicle = await _create_vehicle(db_session, owner)
    await _link_vehicle(db_session, household, vehicle)
    await _add_member(db_session, household, viewer)

    pref = NotificationPreference(
        user_id=owner.id, vehicle_id=vehicle.id,
        fcm_token="fcm-secret-token",
        discord_webhook_url="https://discord.com/api/webhooks/1/abc",
    )
    db_session.add(pref)
    await db_session.flush()

    client = await _client()
    resp = await client.get(f"/api/v1/households/{household.id}/export",
                            headers=await _auth_headers(viewer))
    assert resp.status_code == 403, resp.text
    resp = await client.get(f"/api/v1/households/{household.id}/export",
                            headers=await _auth_headers(stranger))
    assert resp.status_code == 404, resp.text
    resp = await client.get(f"/api/v1/households/{household.id}/export",
                            headers=await _auth_headers(owner))
    assert resp.status_code == 200, resp.text
    assert resp.headers["content-type"] == "application/zip"

    import zipfile, io, json
    zf = zipfile.ZipFile(io.BytesIO(resp.content))
    names = set(zf.namelist())

    household_data = json.loads(zf.read("household.json"))
    assert "notification_preferences" not in str(household_data)
    for m in household_data["members"]:
        for col in _FORBIDDEN_USER_COLS:
            assert col not in m, f"forbidden user col {col} in member {m}"

    users_data = json.loads(zf.read("users.json"))
    for u in users_data:
        assert set(u.keys()) <= {"id", "display_name"}, f"extra user keys: {u.keys()}"

    vehicle_files = [n for n in names if n.startswith("vehicles/")]
    assert vehicle_files, "no vehicle files in export"
    for vf in vehicle_files:
        vdata = json.loads(zf.read(vf))
        assert "embedding" not in vdata, f"embedding leaked in {vf}"

    for table in _FORBIDDEN_TABLES:
        assert f"{table}.json" not in names, f"forbidden table {table} exported"


@pytest.mark.asyncio
async def test_export_forbidden_field_scan(db_session):
    """Explicit scan: none of the forbidden tables/columns appear anywhere in the ZIP."""
    owner = await _create_user(db_session, "o@x.com", "Owner")
    household = await _create_household(db_session, owner)
    vehicle = await _create_vehicle(db_session, owner)
    await _link_vehicle(db_session, household, vehicle)
    pref = NotificationPreference(
        user_id=owner.id, vehicle_id=vehicle.id,
        fcm_token="tok", discord_webhook_url="https://discord.com/api/webhooks/1/x",
    )
    db_session.add(pref)
    await db_session.flush()

    client = await _client()
    resp = await client.get(f"/api/v1/households/{household.id}/export",
                            headers=await _auth_headers(owner))
    assert resp.status_code == 200, resp.text
    import zipfile, io
    zf = zipfile.ZipFile(io.BytesIO(resp.content))
    all_text = ""
    for n in zf.namelist():
        all_text += zf.read(n).decode("utf-8", errors="replace")

    assert "fcm_token" not in all_text, "FCM token label leaked"
    assert "discord_webhook_url" not in all_text, "webhook label leaked"
    assert "hashed_password" not in all_text, "password hash leaked"
    assert "mfa_secret" not in all_text, "MFA secret leaked"


# =====================================================================
# 4. ALERT PREFERENCE PURGE + MEMBERSHIP-FILTERED SWEEP (AC5)
# =====================================================================

@pytest.mark.asyncio
async def test_purge_member_prefs_on_remove_member(db_session):
    """Removing a member purges their NotificationPreference rows for household vehicles."""
    owner = await _create_user(db_session, "o@x.com", "Owner")
    member = await _create_user(db_session, "m@x.com", "Member")
    household = await _create_household(db_session, owner)
    vehicle = await _create_vehicle(db_session, owner)
    await _link_vehicle(db_session, household, vehicle)
    member_row = await _add_member(db_session, household, member)

    pref = NotificationPreference(
        user_id=member.id, vehicle_id=vehicle.id,
        push_enabled=True, email_enabled=True,
    )
    db_session.add(pref)
    await db_session.flush()

    await _purge_member_prefs(db_session, member.id, household.id)
    await db_session.flush()

    remaining = await db_session.scalars(
        select(NotificationPreference).where(
            NotificationPreference.user_id == member.id,
            NotificationPreference.vehicle_id == vehicle.id,
        )
    )
    assert remaining.all() == [], "prefs not purged for removed member"


@pytest.mark.asyncio
async def test_purge_prefs_spared_for_other_household_vehicles(db_session):
    """Purge is membership-filtered: only household vehicle prefs are deleted."""
    owner = await _create_user(db_session, "o@x.com", "Owner")
    member = await _create_user(db_session, "m@x.com", "Member")
    household = await _create_household(db_session, owner)
    vehicle = await _create_vehicle(db_session, owner)
    other_vehicle = await _create_vehicle(db_session, owner, "Other Car")
    await _link_vehicle(db_session, household, vehicle)
    await _add_member(db_session, household, member)

    pref_in = NotificationPreference(user_id=member.id, vehicle_id=vehicle.id)
    pref_out = NotificationPreference(user_id=member.id, vehicle_id=other_vehicle.id)
    db_session.add_all([pref_in, pref_out])
    await db_session.flush()

    await _purge_member_prefs(db_session, member.id, household.id)
    await db_session.flush()

    in_rows = await db_session.scalars(
        select(NotificationPreference).where(
            NotificationPreference.user_id == member.id,
            NotificationPreference.vehicle_id == vehicle.id,
        )
    )
    out_rows = await db_session.scalars(
        select(NotificationPreference).where(
            NotificationPreference.user_id == member.id,
            NotificationPreference.vehicle_id == other_vehicle.id,
        )
    )
    assert in_rows.all() == [], "household vehicle prefs not purged"
    assert len(out_rows.all()) == 1, "non-household vehicle prefs wrongly purged"


# =====================================================================
# 5. SINGLE-OWNER INVARIANT
# =====================================================================

@pytest.mark.asyncio
async def test_single_owner_invariant(db_session):
    """households.owner_user_id is the sole owner; never stored as a member row."""
    owner = await _create_user(db_session, "o@x.com", "Owner")
    member = await _create_user(db_session, "m@x.com", "Member")
    household = await _create_household(db_session, owner)
    await _add_member(db_session, household, member)

    assert household.owner_user_id == owner.id
    member_rows = await db_session.scalars(
        select(HouseholdMember).where(
            HouseholdMember.household_id == household.id,
            HouseholdMember.user_id == owner.id,
        )
    )
    assert member_rows.all() == [], "owner stored as a member row (violates single-owner invariant)"
    for m in await db_session.scalars(
        select(HouseholdMember).where(HouseholdMember.household_id == household.id)
    ):
        assert m.role == "viewer", f"non-viewer role {m.role}"


# =====================================================================
# 6. READ ROUTE PERMISSION MATRIX (for completeness)
# =====================================================================

@pytest.mark.asyncio
async def test_list_households_owner_and_member_see_own(db_session):
    """GET /households: owner sees owned; member sees accepted memberships."""
    owner = await _create_user(db_session, "o@x.com", "Owner")
    member = await _create_user(db_session, "m@x.com", "Member")
    stranger = await _create_user(db_session, "s@x.com", "Stranger")
    household = await _create_household(db_session, owner)
    await _add_member(db_session, household, member)

    client = await _client()
    resp = await client.get("/api/v1/households", headers=await _auth_headers(owner))
    assert resp.status_code == 200, resp.text
    assert len(resp.json()) >= 1
    resp = await client.get("/api/v1/households", headers=await _auth_headers(member))
    assert resp.status_code == 200, resp.text
    assert len(resp.json()) >= 1
    resp = await client.get("/api/v1/households", headers=await _auth_headers(stranger))
    assert resp.status_code == 200, resp.text
    assert resp.json() == []


@pytest.mark.asyncio
async def test_dashboard_owner_and_member_read_only(db_session):
    """GET /households/{id}/dashboard: owner and member read; stranger 404."""
    owner = await _create_user(db_session, "o@x.com", "Owner")
    member = await _create_user(db_session, "m@x.com", "Member")
    stranger = await _create_user(db_session, "s@x.com", "Stranger")
    household = await _create_household(db_session, owner)
    vehicle = await _create_vehicle(db_session, owner)
    await _link_vehicle(db_session, household, vehicle)
    await _add_member(db_session, household, member)

    client = await _client()
    resp = await client.get(f"/api/v1/households/{household.id}/dashboard",
                            headers=await _auth_headers(stranger))
    assert resp.status_code == 404, resp.text
    resp = await client.get(f"/api/v1/households/{household.id}/dashboard",
                            headers=await _auth_headers(member))
    assert resp.status_code == 200, resp.text
    resp = await client.get(f"/api/v1/households/{household.id}/dashboard",
                            headers=await _auth_headers(owner))
    assert resp.status_code == 200, resp.text
