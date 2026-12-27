"""Where the AI service keeps what it produces.

AstraDB when ASTRADB_API_KEY + ASTRADB_ENDPOINT are set; an in-memory list
otherwise, so the whole service still runs before the keys are added.
Collections: compliance_alerts, daily_summaries, chat_messages.
"""
from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any

from . import config

log = logging.getLogger("ai.store")

ALERTS = "compliance_alerts"
SUMMARIES = "daily_summaries"
MESSAGES = "chat_messages"


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class MemoryStore:
    backend = "memory"

    def __init__(self) -> None:
        self._data: dict[str, list[dict]] = {ALERTS: [], SUMMARIES: [], MESSAGES: []}

    def _add(self, name: str, doc: dict) -> dict:
        self._data[name].append(doc)
        return doc

    def _list(self, name: str, limit: int, **filters: Any) -> list[dict]:
        rows = self._data[name]
        for k, v in filters.items():
            if v is not None:
                rows = [r for r in rows if r.get(k) == v]
        return sorted(rows, key=lambda r: r.get("createdAt", ""), reverse=True)[:limit]

    def add_alert(self, doc: dict) -> dict:
        return self._add(ALERTS, doc)

    def alerts(self, device_id: str | None = None, limit: int = 50) -> list[dict]:
        return self._list(ALERTS, limit, deviceId=device_id)

    def add_summary(self, doc: dict) -> dict:
        return self._add(SUMMARIES, doc)

    def summaries(self, device_id: str | None = None, limit: int = 100) -> list[dict]:
        return self._list(SUMMARIES, limit, deviceId=device_id)

    def add_message(self, doc: dict) -> dict:
        return self._add(MESSAGES, doc)

    def messages(self, device_id: str | None = None, limit: int = 50) -> list[dict]:
        return self._list(MESSAGES, limit, deviceId=device_id)


class AstraStore:
    backend = "astra"

    def __init__(self) -> None:
        from astrapy import DataAPIClient

        self.client = DataAPIClient(config.ASTRADB_API_KEY)
        self.db = self.client.get_database(
            config.ASTRADB_ENDPOINT,
            token=config.ASTRADB_API_KEY,
            keyspace=config.ASTRADB_KEYSPACE,
        )
        self._ensure()

    def _ensure(self) -> None:
        existing = set(self.db.list_collection_names())
        for name in (ALERTS, SUMMARIES, MESSAGES):
            if name not in existing:
                try:
                    self.db.create_collection(name)
                    log.info("created Astra collection %s", name)
                except Exception as exc:  # already created by a race, or permission
                    log.warning("could not create %s: %s", name, exc)

    def _coll(self, name: str):
        return self.db.get_collection(name)

    def _insert(self, name: str, doc: dict) -> dict:
        self._coll(name).insert_one(doc)
        return doc

    def _find(self, name: str, limit: int, **filters: Any) -> list[dict]:
        flt = {k: v for k, v in filters.items() if v is not None}
        return list(
            self._coll(name).find(flt, sort={"createdAt": -1}, limit=limit)
        )

    def add_alert(self, doc: dict) -> dict:
        return self._insert(ALERTS, doc)

    def alerts(self, device_id: str | None = None, limit: int = 50) -> list[dict]:
        return self._find(ALERTS, limit, deviceId=device_id)

    def add_summary(self, doc: dict) -> dict:
        return self._insert(SUMMARIES, doc)

    def summaries(self, device_id: str | None = None, limit: int = 100) -> list[dict]:
        return self._find(SUMMARIES, limit, deviceId=device_id)

    def add_message(self, doc: dict) -> dict:
        return self._insert(MESSAGES, doc)

    def messages(self, device_id: str | None = None, limit: int = 50) -> list[dict]:
        return self._find(MESSAGES, limit, deviceId=device_id)


def make_store():
    """AstraDB if configured, otherwise memory — never crash the service."""
    if config.ASTRADB_API_KEY and config.ASTRADB_ENDPOINT:
        try:
            store = AstraStore()
            log.info("store: AstraDB (%s)", config.ASTRADB_KEYSPACE)
            return store
        except Exception as exc:
            log.warning("AstraDB unreachable (%s) — falling back to memory", exc)
    log.info("store: memory (add ASTRADB_API_KEY + ASTRADB_ENDPOINT to .env)")
    return MemoryStore()
