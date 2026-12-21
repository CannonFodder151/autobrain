"""Celery application."""

from celery import Celery
from celery.schedules import crontab

from app.core.config import settings

celery_app = Celery(
    "autobrain",
    broker=settings.CELERY_BROKER_URL,
    backend=settings.CELERY_RESULT_BACKEND,
    include=["app.workers.tasks"],
)

celery_app.conf.update(
    task_serializer="json",
    accept_content=["json"],
    result_serializer="json",
    timezone="Australia/Sydney",
    # AUT-2402 B1: enable_utc=False so crontab(hour=2) is 02:00 Australia/Sydney,
    # not 02:00 UTC (= 13:00 AEST). enable_utc=True forces Celery to interpret
    # crontab schedules in UTC regardless of the `timezone` setting.
    enable_utc=False,
    task_track_started=True,
    beat_schedule={
        "refresh-valuations-daily": {
            "task": "app.workers.tasks.refresh_valuations",
            "schedule": 60 * 60 * 24,
        },
        "daily-notification-checks": {
            "task": "app.workers.tasks.run_daily_notification_checks",
            "schedule": 60 * 60 * 6,
        },
        "scheduled-backup": {
            "task": "app.workers.tasks.scheduled_backup",
            "schedule": 60 * 60 * 24,
        },
        # AUT-3827: hourly off-site push to autobrain-backup (replaces the
        # standalone backup-agent container). Deterministic, no AI, no spend.
        "offsite-backup-hourly": {
            "task": "app.workers.tasks.backup_offsite_hourly",
            "schedule": crontab(minute=0),
        },
        "embedding-backfill": {
            "task": "app.workers.tasks.backfill_entity_embeddings",
            "schedule": 60 * 60 * 24,
        },
        "purge-stale-pending-accounts": {
            "task": "app.workers.tasks.purge_stale_pending_accounts",
            "schedule": 60 * 60 * 6,
        },
        # AUT-2375: once-per-day fuel ingest — server hits each upstream feed
        # ONCE per day and serves cached DB rows to /fuel/stations and
        # /fuel/stations/{id}/history. Off-peak 02:00 AEST (16:00 UTC the day
        # before); the per-source tasks remain triggerable by hand for retries.
        "fuel-ingest-all-daily": {
            "task": "app.workers.tasks.ingest_fuel_all",
            "schedule": crontab(hour=2, minute=0),
        },
        "poll-nsw-fuel-prices": {
            "task": "app.workers.tasks.poll_nsw_fuel_prices",
            "schedule": 60 * 60 * 24,
        },
        # AUT-428: daily EV charging price ingest (WA + QLD), off-peak.
        # Refreshes cached charging_stations/charging_prices + arbitration.
        "charging-ingest-all-daily": {
            "task": "app.workers.tasks.ingest_charging_all",
            "schedule": crontab(hour=2, minute=10),
        },
        # AUT-731: check EV charging price watchlist every 30 minutes for
        # threshold-crossing prices (push + email alerts). Mirrors the
        # on-demand /charging/watchlist/notify endpoint.
        "check-charging-price-alerts": {
            "task": "app.workers.tasks.check_charging_price_alerts",
            "schedule": 60 * 30,
        },
        "refresh-sca-parts-cache": {
            "task": "app.workers.tasks.refresh_sca_parts_cache",
            "schedule": crontab(hour=0, minute=0),
        },
        # AUT-4113: daily market-data cache refresh — re-scrape CarsGuide/BikesGuide
        # for every distinct make/model/year in the fleet so valuations stay fresh.
        # Deterministic-first (no AI, no spend); a single vehicle failure is logged
        # and skipped, never aborting the rest of the sweep.
        "refresh-market-data-daily": {
            "task": "app.workers.tasks.refresh_market_data",
            "schedule": crontab(hour=3, minute=0),
        },
    },
)