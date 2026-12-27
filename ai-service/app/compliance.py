"""Compliance monitor — a LangGraph workflow on a loop.

    fetch ──▶ evaluate ──▶ explain ──▶ record   (the model runs every cycle)
                      └────────────── no ─────────────────▶ record

Rules decide the verdict. The LLM only writes the sentence, and only when
every cycle — the loop calls the model every COMPLIANCE_INTERVAL_SEC (20 s),
whatever the verdict is.
A day's history is carried in memory and written to AstraDB at day change.
"""
from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timedelta, timezone
from typing import Any, TypedDict

from langgraph.graph import END, START, StateGraph

from . import config, mongo, rules
from .llm import get_llm, text_of
from .store import now_iso

log = logging.getLogger("ai.compliance")

IST = timezone(timedelta(hours=5, minutes=30))

SYSTEM = (
    "You are a dust and gas compliance monitor for Indian air-quality limits. "
    "Write ONE short sentence (max 30 words) telling an operator what the readings show. "
    "Use the numbers given. Do not invent values. Plain English, no markdown."
)


class ComplianceState(TypedDict, total=False):
    device_id: str
    previous: str
    rows: list[dict]
    stats: dict[str, Any]
    spike: dict[str, Any]
    verdict: str
    reasons: list[str]
    changed: bool
    narrative: str
    alert: dict | None


# ---- nodes ---------------------------------------------------------------

def node_fetch(state: ComplianceState) -> ComplianceState:
    rows = mongo.window(config.COMPLIANCE_WINDOW_MIN, state["device_id"])
    return {"rows": rows}


def node_evaluate(state: ComplianceState) -> ComplianceState:
    rows = state.get("rows", [])
    stats = rules.compute_stats(rows)
    spike = rules.compute_stats(rules.recent(rows))
    verdict, reasons = rules.judge(stats, state.get("previous", "OK"), spike)
    return {
        "stats": stats,
        "spike": spike,
        "verdict": verdict,
        "reasons": reasons,
        "changed": verdict != state.get("previous", "OK"),
    }


def node_explain(state: ComplianceState) -> ComplianceState:
    """One LLM sentence. Falls back to the rule text if Groq is unavailable."""
    stats = state.get("stats", {})
    fallback = (
        f"Dust mean {stats.get('dustMean')} ug/m3, gas mean {stats.get('gasMean')}% — "
        f"verdict {state.get('verdict')} ({'; '.join(state.get('reasons', []))})."
    )
    llm = get_llm(temperature=0.1, max_tokens=200)
    if llm is None:
        return {"narrative": fallback}
    try:
        prompt = (
            f"Device {state['device_id']} over the last {config.COMPLIANCE_WINDOW_MIN} minutes.\n"
            f"Stats: {stats}\n"
            f"Previous verdict: {state.get('previous')} → new verdict: {state.get('verdict')}\n"
            f"Reasons: {state.get('reasons')}\n"
            "Write the operator sentence."
        )
        msg = llm.invoke([("system", SYSTEM), ("human", prompt)])
        return {"narrative": text_of(msg) or fallback}
    except Exception as exc:
        log.warning("explain failed: %s", exc)
        return {"narrative": fallback}


def node_record(state: ComplianceState) -> ComplianceState:
    if not state.get("changed"):
        return {"alert": None}
    verdict = state.get("verdict", "OK")
    if verdict not in ("WATCH", "BREACH"):
        return {"alert": None}
    alert = {
        "deviceId": state["device_id"],
        "verdict": verdict,
        "severity": "high" if verdict == "BREACH" else "medium",
        "stats": state.get("stats", {}),
        "reasons": state.get("reasons", []),
        "narrative": state.get("narrative") or "",
        "windowMin": config.COMPLIANCE_WINDOW_MIN,
        "ruleVersion": rules.RULE_VERSION,
        "createdAt": now_iso(),
        "acknowledged": False,
    }
    return {"alert": alert}


def build_graph():
    g = StateGraph(ComplianceState)
    g.add_node("fetch", node_fetch)
    g.add_node("evaluate", node_evaluate)
    g.add_node("explain", node_explain)
    g.add_node("record", node_record)

    g.add_edge(START, "fetch")
    g.add_edge("fetch", "evaluate")
    g.add_edge("evaluate", "explain")      # the model is called every cycle, no condition
    g.add_edge("explain", "record")
    g.add_edge("record", END)
    return g.compile()


# ---- the monitor ---------------------------------------------------------

def _today() -> str:
    return datetime.now(IST).date().isoformat()


class ComplianceMonitor:
    """Holds per-device state in memory and runs the graph on a timer."""

    def __init__(self, store) -> None:
        self.store = store
        self.graph = build_graph()
        self._devices: dict[str, dict] = {}
        self._lock = asyncio.Lock()
        self.last_cycle: str | None = None
        self.cycles = 0

    # -- state -------------------------------------------------------------
    def _slot(self, device_id: str) -> dict:
        if device_id not in self._devices:
            self._devices[device_id] = {
                "deviceId": device_id,
                "verdict": "OK",
                "stats": {},
                "reasons": [],
                "narrative": "",
                "updatedAt": None,
                "lastLlmAt": None,
                "day": {"date": _today(), "n": 0, "dustSum": 0.0, "dustMax": 0.0,
                        "gasMax": 0.0, "watch": 0, "breach": 0},
            }
        return self._devices[device_id]

    # -- one pass ----------------------------------------------------------
    async def cycle(self) -> None:
        async with self._lock:
            try:
                device_ids = mongo.device_ids()
            except Exception as exc:
                log.warning("mongo unavailable: %s", exc)
                return

            for device_id in device_ids:
                await self._check(device_id)
            self.cycles += 1
            self.last_cycle = now_iso()

    async def _check(self, device_id: str) -> None:
        slot = self._slot(device_id)
        previous = slot["verdict"]

        state: ComplianceState = {"device_id": device_id, "previous": previous}
        result: ComplianceState = await self.graph.ainvoke(state)

        verdict = result.get("verdict", "NO_DATA")
        stats = result.get("stats", {})
        changed = result.get("changed", False)

        # the model is called on every cycle (every COMPLIANCE_INTERVAL_SEC)
        if result.get("narrative"):
            slot["lastLlmAt"] = now_iso()

        slot.update({
            "verdict": verdict,
            "stats": stats,
            "spike": result.get("spike", {}),
            "reasons": result.get("reasons", []),
            "narrative": result.get("narrative") or slot.get("narrative", ""),
            "updatedAt": now_iso(),
        })

        # day accumulator
        day = slot["day"]
        if day["date"] != _today():
            self._close_day(slot)
            slot["day"] = {"date": _today(), "n": 0, "dustSum": 0.0, "dustMax": 0.0,
                           "gasMax": 0.0, "watch": 0, "breach": 0}
            day = slot["day"]
        day["n"] += stats.get("n", 0)
        day["dustSum"] += (stats.get("dustMean") or 0) * (stats.get("n") or 0)
        day["dustMax"] = max(day["dustMax"], stats.get("dustMax") or 0)
        day["gasMax"] = max(day["gasMax"], stats.get("gasMax") or 0)
        if verdict == "BREACH":
            day["breach"] += 1
        elif verdict == "WATCH":
            day["watch"] += 1

        alert = result.get("alert")
        if alert:
            try:
                self.store.add_alert(alert)
            except Exception as exc:
                log.warning("alert write failed: %s", exc)

    def _cooldown_ok(self, slot: dict) -> bool:
        last = slot.get("lastLlmAt")
        if not last:
            return True
        try:
            then = datetime.fromisoformat(last)
        except ValueError:
            return True
        return (datetime.now(timezone.utc) - then).total_seconds() >= config.LLM_COOLDOWN_SEC

    def _close_day(self, slot: dict) -> None:
        day = slot["day"]
        if not day.get("n"):
            return
        mean_dust = round(day["dustSum"] / day["n"], 1) if day["n"] else 0.0
        doc = {
            "deviceId": slot["deviceId"],
            "date": day["date"],
            "n": day["n"],
            "dustMean": mean_dust,
            "dustMax": day["dustMax"],
            "gasMax": day["gasMax"],
            "watchCycles": day["watch"],
            "breachCycles": day["breach"],
            "verdict": "BREACH" if day["breach"] else ("WATCH" if day["watch"] else "OK"),
            "summary": (
                f"{day['date']}: mean dust {mean_dust} ug/m3, peak {day['dustMax']} ug/m3, "
                f"peak gas {day['gasMax']}%. {day['breach']} breach and {day['watch']} watch cycles."
            ),
            "createdAt": now_iso(),
        }
        try:
            self.store.add_summary(doc)
        except Exception as exc:
            log.warning("summary write failed: %s", exc)

    def flush_day(self) -> None:
        """Write the current day's summary now (called on shutdown)."""
        for slot in self._devices.values():
            self._close_day(slot)

    # -- read side ---------------------------------------------------------
    def status(self) -> dict:
        return {
            "cycles": self.cycles,
            "lastCycle": self.last_cycle,
            "intervalSec": config.COMPLIANCE_INTERVAL_SEC,
            "windowMin": config.COMPLIANCE_WINDOW_MIN,
            "store": getattr(self.store, "backend", "unknown"),
            "devices": [
                {k: v for k, v in slot.items() if k != "day"}
                for slot in self._devices.values()
            ],
        }


# ---- background task -----------------------------------------------------

async def run_loop(monitor: ComplianceMonitor) -> None:
    """One pass every COMPLIANCE_INTERVAL_SEC. Cancelled on shutdown."""
    while True:
        try:
            await monitor.cycle()
        except asyncio.CancelledError:
            raise
        except Exception as exc:  # never kill the loop
            log.warning("cycle failed: %s", exc)
        await asyncio.sleep(config.COMPLIANCE_INTERVAL_SEC)
