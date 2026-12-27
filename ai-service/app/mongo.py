"""Read-only access to the MongoDB the Node backend writes to."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from pymongo import MongoClient
from pymongo.errors import PyMongoError

from . import config

_client_instance: MongoClient | None = None


def get_client() -> MongoClient:
    global _client_instance
    if _client_instance is None:
        _client_instance = MongoClient(config.MONGODB_URI, serverSelectionTimeoutMS=2500)
    return _client_instance


def _db():
    c = get_client()
    try:
        return c.get_default_database()
    except Exception:
        return c["dust_monitor"]


def readings():
    return _db()["readings"]


def devices_col():
    return _db()["devices"]


def ping() -> tuple[bool, str]:
    try:
        get_client().admin.command("ping")
        return True, "connected"
    except PyMongoError as exc:
        return False, str(exc)[:200]


def window(minutes: int = 15, device_id: str | None = None) -> list[dict]:
    """Readings since `minutes` ago, oldest first."""
    since = datetime.now(timezone.utc) - timedelta(minutes=minutes)
    query: dict = {"createdAt": {"$gte": since}}
    if device_id:
        query["deviceId"] = device_id
    return list(readings().find(query).sort("createdAt", 1))


def device_ids() -> list[str]:
    """Devices that have produced at least one reading."""
    return sorted(readings().distinct("deviceId"))


def latest_reading(device_id: str) -> dict | None:
    return readings().find_one({"deviceId": device_id}, sort=[("createdAt", -1)])
