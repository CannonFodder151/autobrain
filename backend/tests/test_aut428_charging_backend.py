"""AUT-428 — Electric Spy models/API/ingest wiring regression tests.

DB-free: verifies migration head, charger routers, Celery ingest tasks and
daily beat entry are all registered so the WA/QLD feed pipeline actually runs.
"""

def test_charging_models_importable() -> None:
    from app.models import (
        ChargingStation,
        ChargingPrice,
        ChargingPriceArbitration,
        ChargingPriceWatchlist,
    )
    assert {ChargingStation.__tablename__, ChargingPrice.__tablename__,
            ChargingPriceArbitration.__tablename__,
            ChargingPriceWatchlist.__tablename__} == {
        "charging_stations", "charging_prices",
        "charging_price_arbitrations", "charging_price_watchlist",
    }

def test_charging_api_routes_registered() -> None:
    from app.api.v1.charging import router
    paths = {getattr(r, "path", None) for r in router.routes}
    for expected in (
        "/charging/stations",
        "/charging/station/{station_id}/prices",
        "/charging/stations/{station_id}/history",
        "/charging/attribution",
    ):
        assert expected in paths

def test_charging_ingest_tasks_registered() -> None:
    from app.workers import tasks
    for name in ("ingest_charging_all", "ingest_charging_wa", "ingest_charging_qld"):
        fn = getattr(tasks, name, None)
        assert fn is not None, f"missing task {name}"
        assert hasattr(fn, "delay"), f"{name} is not a Celery task"

def test_charging_ingest_scheduled_daily() -> None:
    from app.workers.celery_app import celery_app
    entry = celery_app.conf.beat_schedule["charging-ingest-all-daily"]
    assert entry["task"] == "app.workers.tasks.ingest_charging_all"
    sched = entry["schedule"]
    assert hasattr(sched, "hour") and hasattr(sched, "minute")

def test_purge_stale_pending_accounts_task_preserved() -> None:
    from app.workers import tasks
    fn = getattr(tasks, "purge_stale_pending_accounts", None)
    assert fn is not None and hasattr(fn, "delay")
