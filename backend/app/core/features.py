"""Central feature-flag registry.

AutoBrain toggles features via environment-driven settings booleans scattered
across ``app/core/config.py``. This module consolidates them into one
discoverable registry so the platform can answer "is feature X enabled?" in a
single place, route client-facing config through it, and catch flag-name typos
fail-closed (unknown flags raise rather than silently defaulting).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Final

from app.core.config import settings


@dataclass(frozen=True)
class FeatureFlag:
    name: str
    settings_attr: str
    default: bool
    description: str


KNOWN_FLAGS: Final[tuple[FeatureFlag, ...]] = (
    FeatureFlag(
        "ai.enabled",
        "AI_ENABLED",
        True,
        "Global deterministic-first AI toggle (AUT-3470).",
    ),
    FeatureFlag(
        "self_signup.enabled",
        "SELF_SIGNUP_ENABLED",
        False,
        "Anyone may register via POST /auth/signup.",
    ),
    FeatureFlag(
        "mfa.enforced",
        "MFA_ENFORCED",
        False,
        "Force MFA setup for all accounts except demo.",
    ),
    FeatureFlag(
        "license.enabled",
        "LICENSE_ENABLED",
        False,
        "Shows the licence/upgrade page.",
    ),
    FeatureFlag(
        "social.feature",
        "SOCIAL_FEATURE_ENABLED",
        False,
        "Community Garage feed and social features.",
    ),
    FeatureFlag(
        "social.federation",
        "SOCIAL_FEDERATION_ENABLED",
        False,
        "Community Garage hub federation participation.",
    ),
    FeatureFlag(
        "demo.mode",
        "DEMO_MODE",
        False,
        "Read-only demo account plus sample data.",
    ),
    FeatureFlag(
        "backup.enabled",
        "BACKUP_ENABLED",
        True,
        "Daily scheduled backup to MinIO.",
    ),
    FeatureFlag(
        "backup.offsite",
        "BACKUP_OFFSITE_ENABLED",
        False,
        "Hourly off-site backup push.",
    ),
    FeatureFlag(
        "fuel.nsw.enabled",
        "FUEL_NSW_ENABLED",
        False,
        "NSW FuelCheck ingest.",
    ),
    FeatureFlag(
        "fuel.vic.enabled",
        "FUEL_VIC_ENABLED",
        False,
        "VIC Servo Saver ingest.",
    ),
    FeatureFlag(
        "fuel.qld.open_fallback",
        "FUEL_QLD_USE_OPEN_FALLBACK",
        False,
        "QLD open-data fallback feed.",
    ),
)


def is_enabled(name: str) -> bool:
    """Return whether `name` is enabled; raises ValueError for unknown flags."""
    flag = {f.name: f for f in KNOWN_FLAGS}.get(name)
    if flag is None:
        raise ValueError(f"unknown feature flag: {name!r}")
    return bool(getattr(settings, flag.settings_attr, flag.default))


def snapshot() -> dict[str, bool]:
    """Every known flag resolved against current settings (client-safe)."""
    return {flag.name: is_enabled(flag.name) for flag in KNOWN_FLAGS}
