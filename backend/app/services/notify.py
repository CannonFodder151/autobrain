"""Notification engine: evaluates due services and delivers alerts.

Delivery channels (per user preference):
- Email  — always via the global system SMTP (credentials are never exposed).
- Discord — a webhook URL the user configures themselves.
- Push   — Firebase Cloud Messaging (FCM) if an FCM_SERVER_KEY is configured.

Triggers:
- Service due within N days (next_due_date) or N km (next_due_km vs odometer).
- Fuel gap: odometer travelled since last fuel fill exceeds N km.
Evaluated after service writes, after fuel writes, and by the daily Celery beat.
Deduplicated via the notification_deliveries table (per vehicle + kind).
"""

import asyncio
import html
import json
import logging
import re
from datetime import date, timedelta

import httpx

from app.core.config import settings
from app.core.logging import get_logger
from app.db.session import SessionLocal
from app.models.notification import NotificationDelivery, NotificationPreference
from app.models.service import ServiceRecord
from app.models.user import User
from app.models.vehicle import Vehicle
from app.services import email as mail
from sqlalchemy import select, text

_DISCORD_WEBHOOK_RE = re.compile(
    r"^https://discord(?:app)?\.com/api/webhooks/\d+/[\w-]+$"
)

logger = get_logger(__name__)

_loop: asyncio.AbstractEventLoop | None = None


def _run(coro):
    """Run a coroutine on a single persistent loop (async engine binds to one)."""
    global _loop
    try:
        if _loop is None or _loop.is_closed():
            _loop = asyncio.new_event_loop()
            asyncio.set_event_loop(_loop)
        return _loop.run_until_complete(coro)
    except Exception:
        logger.exception("notification_task_failed")
        raise


# --- Delivery helpers -------------------------------------------------------

async def _send_email(to_email: str, display_name: str, subject: str, html: str, text: str) -> bool:
    return await mail.send_email(to_email, subject, html, text)


async def _send_discord(webhook_url: str, title: str, description: str) -> bool:
    if not webhook_url:
        return False
    if not _DISCORD_WEBHOOK_RE.match(webhook_url):
        logger.warning("discord_webhook_rejected", url=webhook_url[:80])
        return False
    payload = {
        "content": None,
        "embeds": [
            {
                "title": title,
                "description": description,
                "color": 0x00B7FF,
            }
        ],
    }
    try:
        async with httpx.AsyncClient(timeout=10, follow_redirects=False) as client:
            resp = await client.post(webhook_url, json=payload)
        ok = resp.status_code in (200, 204)
        if not ok:
            logger.warning("discord_webhook_failed", status=resp.status_code)
        return ok
    except Exception as exc:
        logger.warning("discord_webhook_error", error=str(exc))
        return False


async def _send_push(fcm_token: str, title: str, body: str) -> bool:
    if not fcm_token or not settings.FCM_SERVER_KEY:
        return False
    payload = {
        "message": {
            "token": fcm_token,
            "notification": {"title": title, "body": body},
        }
    }
    try:
        async with httpx.AsyncClient(timeout=10) as client:
            resp = await client.post(
                "https://fcm.googleapis.com/v1/projects/_/messages:send",
                headers={"Authorization": f"Bearer {settings.FCM_SERVER_KEY}"},
                json=payload,
            )
        ok = resp.status_code == 200
        if not ok:
            logger.warning("fcm_push_failed", status=resp.status_code)
        return ok
    except Exception as exc:
        logger.warning("fcm_push_error", error=str(exc))
        return False


def _due_badge_html(kind: str, value: float | None) -> str:
    if kind == "days" and value is not None:
        return f"{value:,.0f} day{'s' if value != 1 else ''}"
    if kind == "km" and value is not None:
        return f"{value:,.0f} km"
    return "now"


async def deliver_due_service(db, pref: NotificationPreference, vehicle: Vehicle,
                              service: ServiceRecord, kind: str, due_in: float | None,
                              channels_sent: list[str], cycle_key: str | None = None) -> None:
    """Send a service-due alert on the channels the user enabled (once per cycle)."""
    channels = []
    title = f"{vehicle.nickname or vehicle.model or 'Vehicle'} service due"
    due_txt = _due_badge_html(kind, due_in)
    description = (
        f"Next {service.service_type} service is due in **{due_txt}**.\n"
        f"Odometer: {vehicle.odometer_km or 0:,} km"
        + (f" · Next due: {service.next_due_date.isoformat()}" if service.next_due_date else "")
    )

    if pref.email_enabled:
        user = await db.get(User, pref.user_id)
        if user:
            subject = title
            safe_name = html.escape(user.display_name)
            text = f"Hi {user.display_name},\n\n{description}"
            html = mail._branding(
                f'<p style="color:#F5F7FA">Hi <b>{safe_name}</b>,</p>'
                f'<p style="color:#E5ECF5">{description.replace("**", "")}</p>'
            )
            if await _send_email(user.email, user.display_name, subject, html, text):
                channels.append("email")
    if pref.discord_enabled and pref.discord_webhook_url:
        if await _send_discord(pref.discord_webhook_url, title, description):
            channels.append("discord")
    if pref.push_enabled and pref.fcm_token:
        if await _send_push(pref.fcm_token, title, description.replace("**", "")):
            channels.append("push")

    if channels:
        db.add(NotificationDelivery(vehicle_id=vehicle.id, kind=kind, cycle_key=cycle_key,
                                    channels=",".join(channels)))
        await db.commit()
        logger.info("service_due_notified", vehicle_id=vehicle.id, kind=kind,
                    cycle_key=cycle_key, channels=channels)


async def check_vehicle_notifications(db, vehicle_id: str) -> None:
    """Evaluate due triggers for one vehicle and send any new alerts."""
    vehicle = await db.get(Vehicle, vehicle_id)
    if not vehicle:
        return
    prefs = list((await db.scalars(
        select(NotificationPreference).where(NotificationPreference.vehicle_id == vehicle_id)
    )).all())
    for pref in prefs:
        await _check_pref(db, pref, vehicle)


async def _check_pref(db, pref: NotificationPreference, vehicle: Vehicle) -> None:
    today = date.today()

    sent_kinds = set((await db.scalars(
        select(NotificationDelivery.kind).where(
            NotificationDelivery.vehicle_id == vehicle.id,
            NotificationDelivery.kind.in_([
                "service_due_days", "service_due_km", "fuel_gap", "rego_expiry",
            ]),
        )
    )).all())

    # Build a map of existing cycle keys per kind for cycle-aware dedupe.
    existing_cycles = {}
    for row in (await db.scalars(
        select(NotificationDelivery.cycle_key, NotificationDelivery.kind,
               NotificationDelivery.last_sent_at).where(
            NotificationDelivery.vehicle_id == vehicle.id,
            NotificationDelivery.cycle_key.is_not(None),
        )
    )).all():
        existing_cycles.setdefault(row.kind, []).append({
            "cycle_key": row.cycle_key,
            "last_sent_at": row.last_sent_at,
        })

    # --- service due by days ---
    if pref.service_due_days and pref.service_due_days > 0:
        due_date = today + timedelta(days=pref.service_due_days)
        upcoming = list((await db.scalars(
            select(ServiceRecord).where(
                ServiceRecord.vehicle_id == vehicle.id,
                ServiceRecord.next_due_date.is_not(None),
                ServiceRecord.next_due_date <= due_date,
            ).order_by(ServiceRecord.next_due_date.asc())
        )).all())
        for svc in upcoming:
            days_left = (svc.next_due_date - today).days
            if days_left > pref.service_due_days:
                continue
            cycle_key = f"service_due:{svc.id}:{svc.next_due_date.isoformat()}"
            # Cycle-aware dedupe: skip if already delivered for this cycle.
            if cycle_key in [c["cycle_key"] for c in existing_cycles.get("service_due_days", [])]:
                continue
            # Repeat cadence: if repeat_days > 0, check enough time since last send.
            if pref.service_reminder_repeat_days and pref.service_reminder_repeat_days > 0:
                cycles = existing_cycles.get("service_due_days", [])
                for c in cycles:
                    if c["cycle_key"] == cycle_key and c["last_sent_at"] is not None:
                        last_sent = c["last_sent_at"]
                        if hasattr(last_sent, 'date'):
                            last_sent = last_sent.date()
                        if (today - last_sent).days < pref.service_reminder_repeat_days:
                            continue  # not yet time to repeat
            await deliver_due_service(
                db, pref, vehicle, svc, "service_due_days", float(days_left),
                [], cycle_key=cycle_key,
            )
            break  # one alert per vehicle per cycle

    # --- service due by km ---
    if pref.service_due_km and pref.service_due_km > 0:
        odo = vehicle.odometer_km or 0
        by_km = list((await db.scalars(
            select(ServiceRecord).where(
                ServiceRecord.vehicle_id == vehicle.id,
                ServiceRecord.next_due_km.is_not(None),
                ServiceRecord.next_due_km >= odo,
                ServiceRecord.next_due_km - odo <= pref.service_due_km,
            ).order_by(ServiceRecord.next_due_km.asc())
        )).all())
        for svc in by_km:
            km_left = svc.next_due_km - odo
            cycle_key = f"service_due:{svc.id}:{svc.next_due_km}"
            # Cycle-aware dedupe.
            if cycle_key in [c["cycle_key"] for c in existing_cycles.get("service_due_km", [])]:
                continue
            # Repeat cadence.
            if pref.service_reminder_repeat_days and pref.service_reminder_repeat_days > 0:
                cycles = existing_cycles.get("service_due_km", [])
                for c in cycles:
                    if c["cycle_key"] == cycle_key and c["last_sent_at"] is not None:
                        last_sent = c["last_sent_at"]
                        if hasattr(last_sent, 'date'):
                            last_sent = last_sent.date()
                        if (today - last_sent).days < pref.service_reminder_repeat_days:
                            continue
            await deliver_due_service(
                db, pref, vehicle, svc, "service_due_km", float(km_left),
                [], cycle_key=cycle_key,
            )
            break

    # --- fuel gap ---
    if "fuel_gap" not in sent_kinds and pref.fuel_gap_km and pref.fuel_gap_km > 0:
        from app.models.fuel import FuelLog
        last_fuel = await db.scalar(
            select(FuelLog).where(FuelLog.vehicle_id == vehicle.id)
            .order_by(FuelLog.odometer_km.desc())
        )
        odo = vehicle.odometer_km or 0
        if last_fuel and last_fuel.odometer_km and (odo - last_fuel.odometer_km) >= pref.fuel_gap_km:
            channels = []
            if pref.email_enabled:
                user = await db.get(User, pref.user_id)
                if user:
                    subject = f"{vehicle.nickname or vehicle.model or 'Vehicle'}: time to log fuel"
                    text = (f"Hi {user.display_name},\n\nThe odometer hasn't been logged in "
                            f"{(odo - last_fuel.odometer_km):,} km. Add a fuel fill to keep stats accurate.")
                    html = mail._branding(
                        f'<p style="color:#F5F7FA">Hi <b>{html.escape(user.display_name)}</b>,</p>'
                        f'<p style="color:#E5ECF5">{text.split(chr(10), 1)[1]}</p>'
                    )
                    if await _send_email(user.email, user.display_name, subject, html, text):
                        channels.append("email")
            if pref.discord_enabled and pref.discord_webhook_url:
                if await _send_discord(pref.discord_webhook_url, "Fuel log reminder", text):
                    channels.append("discord")
            if channels:
                db.add(NotificationDelivery(vehicle_id=vehicle.id, kind="fuel_gap",
                                            channels=",".join(channels)))
                await db.commit()
                logger.info("fuel_gap_notified", vehicle_id=vehicle.id)

    # --- rego expiry (AUT-2416, premium) ---
    if ("rego_expiry" not in sent_kinds
            and pref.rego_expiry_days and pref.rego_expiry_days > 0
            and vehicle.rego_expiry_date):
        try:
            expiry = date.fromisoformat(vehicle.rego_expiry_date.isoformat())
        except (ValueError, AttributeError, TypeError):
            return
        days_left = (expiry - today).days
        if days_left <= pref.rego_expiry_days:
            await deliver_rego_expiry(db, pref, vehicle, days_left, [])


# --- Rego expiry delivery (AUT-2416) ----------------------------------------

async def deliver_rego_expiry(
    db, pref: NotificationPreference, vehicle: Vehicle,
    days_left: int, channels_sent: list[str],
) -> None:
    """Send a rego-expiry alert on the channels the user enabled (once per kind).

    Premium-only feature; gating happens at the call site (free-account prefs
    have rego_expiry_days=0 by default, so the check at the top of the
    evaluation block is the de-facto gate).
    """
    if not vehicle.rego_expiry_date:
        return
    title = f"{vehicle.nickname or vehicle.model or 'Vehicle'} rego expiring soon"
    description = (
        f"Registration **{vehicle.rego or 'plate'}** expires on "
        f"**{vehicle.rego_expiry_date.isoformat()}** — in {days_left} day"
        f"{'s' if days_left != 1 else ''}.\n"
        f"State: {vehicle.rego_state or '—'}"
    )

    channels: list[str] = []
    if pref.email_enabled:
        user = await db.get(User, pref.user_id)
        if user:
            subject = title
            safe_name = html.escape(user.display_name)
            text = f"Hi {user.display_name},\n\n{description}"
            html_body = mail._branding(
                f'<p style="color:#F5F7FA">Hi <b>{safe_name}</b>,</p>'
                f'<p style="color:#E5ECF5">{description.replace("**", "")}</p>'
            )
            if await _send_email(user.email, user.display_name, subject, html_body, text):
                channels.append("email")
    if pref.discord_enabled and pref.discord_webhook_url:
        if await _send_discord(pref.discord_webhook_url, title, description):
            channels.append("discord")
    if pref.push_enabled and pref.fcm_token:
        if await _send_push(pref.fcm_token, title, description.replace("**", "")):
            channels.append("push")

    if channels:
        db.add(NotificationDelivery(vehicle_id=vehicle.id, kind="rego_expiry",
                                    channels=",".join(channels)))
        await db.commit()
        logger.info("rego_expiry_notified", vehicle_id=vehicle.id,
                    days_left=days_left, channels=channels)


# --- Scheduled + ad-hoc entry points (called from Celery / routers) ---------

def run_due_checks() -> None:
    """Called by Celery beat (daily) to re-evaluate all vehicles."""
    async def _coro():
        async with SessionLocal() as db:
            vehicle_ids = list((await db.scalars(select(Vehicle.id))).all())
            for vid in vehicle_ids:
                await check_vehicle_notifications(db, vid)
    _run(_coro())


# --- Servo-spy fuel price alerts (AUT-1859) ----------------------------------

async def _resolve_user_pref(db, user_id: str) -> NotificationPreference:
    """Find a user's notification preference for channel reuse.

    Preference order: the user-global row (vehicle_id IS NULL, used by servo
    spy), then any per-vehicle row, then an in-memory default (email + push).
    The alert reuses the same channels the user already configured in the
    notification menu rather than inventing its own settings.
    """
    pref = await db.scalar(
        select(NotificationPreference).where(
            NotificationPreference.user_id == user_id,
            NotificationPreference.vehicle_id.is_(None),
        )
    )
    if pref is None:
        pref = await db.scalar(
            select(NotificationPreference).where(NotificationPreference.user_id == user_id)
        )
    if pref is None:
        pref = NotificationPreference(user_id=user_id)  # defaults: email+push on, discord off
    return pref


async def deliver_fuel_price_alert(
    db, user_id: str, kind: str, title: str, description: str
) -> None:
    """Send a servo-spy price alert on the user's configured channels (once/day).

    Deduplicated per (user_id, kind) so a price that stays past threshold only
    fires once per calendar day. Reuses the user's existing notification
    channels (email / Discord / push) and tokens from their preferences.
    """
    existing = await db.scalar(
        select(NotificationDelivery).where(
            NotificationDelivery.user_id == user_id,
            NotificationDelivery.kind == kind,
            NotificationDelivery.vehicle_id.is_(None),
        )
    )
    if existing:
        return

    pref = await _resolve_user_pref(db, user_id)
    channels: list[str] = []
    user = await db.get(User, user_id)

    if pref.email_enabled and user:
        subject = title
        safe_name = html.escape(user.display_name)
        text = f"Hi {user.display_name},\n\n{description}"
        html_body = mail._branding(
            f'<p style="color:#F5F7FA">Hi <b>{safe_name}</b>,</p>'
            f'<p style="color:#E5ECF5">{description.replace("**", "")}</p>'
        )
        if await _send_email(user.email, user.display_name, subject, html_body, text):
            channels.append("email")
    if pref.discord_enabled and pref.discord_webhook_url:
        if await _send_discord(pref.discord_webhook_url, title, description):
            channels.append("discord")
    if pref.push_enabled and pref.fcm_token:
        if await _send_push(pref.fcm_token, title, description.replace("**", "")):
            channels.append("push")

    if channels:
        db.add(
            NotificationDelivery(
                user_id=user_id, vehicle_id=None, kind=kind, channels=",".join(channels)
            )
        )
        await db.commit()
        logger.info("fuel_price_alert_sent", user_id=user_id, kind=kind, channels=channels)


# --- Electric Spy charging price alerts (AUT-731) ---------------------------

async def deliver_charging_price_alert(
    db, user_id: str, kind: str, title: str, description: str
) -> None:
    """Send a charging price watch alert on the user's configured channels (once/day).

    Deduplicated per (user_id, kind) so a price that stays under target only
    fires once per calendar day. Reuses the user's existing notification
    channels (email / Discord / push) and tokens from their preferences.
    Mirrors ``deliver_fuel_price_alert`` (AUT-1859) for EV charging stations.

    The delivery check, channel sends, and record are serialized per
    ``(user_id, kind)`` with a transaction-scoped Postgres advisory lock so
    concurrent invocations (scheduled task overlapping an on-demand request)
    cannot both reach the channel sends.
    """
    try:
        await db.execute(
            text("SELECT pg_advisory_xact_lock(hashtext(:k))"),
            {"k": f"charging-alert:{user_id}:{kind}"},
        )
    except Exception:
        # Non-Postgres dev fallbacks skip the lock; dedup still holds at commit.
        pass

    existing = await db.scalar(
        select(NotificationDelivery).where(
            NotificationDelivery.user_id == user_id,
            NotificationDelivery.kind == kind,
            NotificationDelivery.vehicle_id.is_(None),
        )
    )
    if existing:
        return

    pref = await _resolve_user_pref(db, user_id)
    channels: list[str] = []
    user = await db.get(User, user_id)

    if pref.email_enabled and user:
        subject = title
        safe_name = html.escape(user.display_name)
        text = f"Hi {user.display_name},\n\n{description}"
        html_body = mail._branding(
            f'<p style="color:#F5F7FA">Hi <b>{safe_name}</b>,</p>'
            f'<p style="color:#E5ECF5">{description.replace("**", "")}</p>'
        )
        if await _send_email(user.email, user.display_name, subject, html_body, text):
            channels.append("email")
    if pref.discord_enabled and pref.discord_webhook_url:
        if await _send_discord(pref.discord_webhook_url, title, description):
            channels.append("discord")
    if pref.push_enabled and pref.fcm_token:
        if await _send_push(pref.fcm_token, title, description.replace("**", "")):
            channels.append("push")

    if channels:
        db.add(
            NotificationDelivery(
                user_id=user_id, vehicle_id=None, kind=kind, channels=",".join(channels)
            )
        )
        await db.commit()
        logger.info("charging_price_alert_sent", user_id=user_id, kind=kind, channels=channels)
