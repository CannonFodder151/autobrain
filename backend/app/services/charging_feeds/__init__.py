"""Electric Spy charging-price pipeline package (AUT-412)."""

from app.services.charging_feeds.charging_feeds import (
    ingest_all_charging,
    ingest_wa_charging,
    ingest_qld_charging,
    arbitrate_all_recent,
    arbitrate_station_day,
    DEFAULT_CONNECTOR_TYPES,
    PRICE_HISTORY_DAYS,
    BRAND_LOGOS,
    haversine_km,
    _normalise_connector_type,
    _parse_qld,
    _parse_wa_prices,
    _parse_wa_sites,
    _to_dt,
)

from app.services.charging_source_arbitration import (
    RawSourceObservation,
    ArbitrationResult,
    arbitrate,
    source_authority,
    WEIGHT_AUTHORITY,
    WEIGHT_FRESHNESS,
    WEIGHT_SPREAD,
    FRESHNESS_WINDOW_HOURS,
    SPREAD_THRESHOLD_CPKWH,
)

from app.services.charging_servo import (
    annotate_price,
    annotate_station,
)

__all__ = [
    "ingest_all_charging",
    "ingest_wa_charging",
    "ingest_qld_charging",
    "arbitrate_all_recent",
    "arbitrate_station_day",
    "DEFAULT_CONNECTOR_TYPES",
    "PRICE_HISTORY_DAYS",
    "BRAND_LOGOS",
    "haversine_km",
    "RawSourceObservation",
    "ArbitrationResult",
    "arbitrate",
    "source_authority",
    "WEIGHT_AUTHORITY",
    "WEIGHT_FRESHNESS",
    "WEIGHT_SPREAD",
    "FRESHNESS_WINDOW_HOURS",
    "SPREAD_THRESHOLD_CPKWH",
    "annotate_price",
    "annotate_station",
]
