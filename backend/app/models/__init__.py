"""ORM models. Imported for Alembic autogenerate and app wiring."""

from app.models.user import User
from app.models.device import Device
from app.models.dongle_firmware import DongleFirmware, DongleInstalledFirmware
from app.models.vehicle import Vehicle, VehicleEvent
from app.models.fleet import FleetAlert, FleetTelemetrySample
from app.models.logbook import LogEntry
from app.models.obd import ObdCode, ObdSample, ObdSession, ObdSnapshot
from app.models.service import ServiceRecord, ServiceItem
from app.models.product_event import ProductEvent
from app.models.fuel import FuelLog
from app.models.household import Household, HouseholdMember, HouseholdVehicle
from app.models.household import Household, HouseholdMember, HouseholdVehicle
from app.models.diagnostic import Diagnostic
from app.models.mod import Modification
from app.models.part import Part, PartMovement
from app.models.cart import CartItem
from app.models.receipt import Receipt, ExtractedItem
from app.models.valuation import ValuationSnapshot
from app.models.market_listing import MarketListingCache
from app.models.sca_parts import SCAPartsCache
from app.models.fuel_station import FuelStation, FuelPrice, FuelPriceArbitration
from app.models.fuel_price import FuelPricePollState, FuelPriceSnapshot, FuelPriceWatchlist
from app.models.notification import NotificationPreference, NotificationDelivery
from app.models.share import VehicleShare
from app.models.household import Household, HouseholdMember, HouseholdVehicle, HouseholdInvite
from app.models.refresh_token import RevokedRefreshToken
from app.models.passkey import PasskeyCredential
from app.models.engineer import Engineer, EngineerReview
from app.models.ha import HaIntegration
from app.models.repair_hint import RepairHint, RepairHintFeedback
from app.social.models import (
    SocialBuild,
    SocialComment,
    SocialLike,
    SocialPhoto,
    SocialRemoteTombstone,
    SocialServerConfig,
    SocialShareScope,
)

__all__ = [
    "User",
    "Device",
    "DongleFirmware",
    "DongleInstalledFirmware",
    "Vehicle",
    "VehicleEvent",
    "FleetAlert",
    "FleetTelemetrySample",
    "LogEntry",
    "ObdCode",
    "ObdSession",
    "ObdSample",
    "ObdSnapshot",
    "ServiceRecord",
    "ServiceItem",
    "ProductEvent",
    "FuelLog",
    "Diagnostic",
    "Modification",
    "Part",
    "PartMovement",
    "CartItem",
    "Receipt",
    "ExtractedItem",
    "ValuationSnapshot",
    "MarketListingCache",
    "SCAPartsCache",
    "FuelStation",
    "FuelPrice",
    "FuelPriceArbitration",
    "FuelPriceSnapshot",
    "FuelPriceWatchlist",
    "Household",
    "HouseholdMember",
    "HouseholdVehicle",
    "Household",
    "HouseholdMember",
    "HouseholdVehicle",
    "FuelPricePollState",
    "NotificationPreference",
    "NotificationDelivery",
    "VehicleShare",
    "RevokedRefreshToken",
    "PasskeyCredential",
    "Engineer",
    "EngineerReview",
    "HaIntegration",
    "RepairHint",
    "RepairHintFeedback",
    "SocialBuild",
    "SocialPhoto",
    "SocialComment",
    "SocialLike",
    "SocialShareScope",
    "SocialServerConfig",
    "SocialRemoteTombstone",
]
from app.models.vass import VASRule, VASCheck
