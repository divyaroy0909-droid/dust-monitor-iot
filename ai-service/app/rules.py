"""Compliance rules — deterministic. The LLM explains, never decides.

Bands match the firmware (main.cpp): dust in ug/m3, gas in percent.
"""
from __future__ import annotations

import statistics
from datetime import datetime, timedelta, timezone

# ---- bands ---------------------------------------------------------------
DUST_GOOD = 100.0
DUST_MODERATE = 250.0
DUST_HIGH = 400.0

GAS_LITTLE = 5.0
GAS_DETECTED = 20.0
GAS_SEVERE = 50.0

# hysteresis: a device leaves a verdict only after falling below this
HYSTERESIS = 0.75

# a sudden rise must not wait for the 15-minute mean to move: the last
# SPIKE_WINDOW_SEC of readings is checked against the peak limits directly
SPIKE_WINDOW_SEC = 60

VERDICTS = ("OK", "WATCH", "BREACH", "NO_DATA")


def dust_band(v: float | None) -> str:
    if v is None:
        return "n/a"
    if v < DUST_GOOD:
        return "GOOD"
    if v < DUST_MODERATE:
        return "MODERATE"
    if v < DUST_HIGH:
        return "HIGH"
    return "SEVERE"


def gas_band(v: float | None) -> str:
    if v is None:
        return "n/a"
    if v < GAS_LITTLE:
        return "CLEAN"
    if v < GAS_DETECTED:
        return "LITTLE"
    if v < GAS_SEVERE:
        return "DETECTED"
    return "SEVERE"


def _p95(values: list[float]) -> float:
    if not values:
        return 0.0
    s = sorted(values)
    idx = min(len(s) - 1, int(round(0.95 * (len(s) - 1))))
    return s[idx]


def compute_stats(rows: list[dict]) -> dict:
    """Summary of a window of Mongo readings (dicts from pymongo)."""
    n = len(rows)
    if n == 0:
        return {"n": 0}

    dust = [float(r["dustUgm3"]) for r in rows if r.get("dustUgm3") is not None]
    gas = [float(r["gasPct"]) for r in rows if r.get("gasPct") is not None]
    temp = [float(r["tempC"]) for r in rows if r.get("tempC") is not None]
    rh = [float(r["rhPct"]) for r in rows if r.get("rhPct") is not None]

    def mean(xs):
        return round(statistics.fmean(xs), 1) if xs else None

    return {
        "n": n,
        "dustMean": mean(dust),
        "dustMax": round(max(dust), 1) if dust else None,
        "dustP95": round(_p95(dust), 1) if dust else None,
        "gasMean": mean(gas),
        "gasMax": round(max(gas), 1) if gas else None,
        "tempMean": mean(temp),
        "rhMean": mean(rh),
    }


def recent(rows: list[dict], seconds: int = SPIKE_WINDOW_SEC) -> list[dict]:
    """The rows from the last `seconds` — the sudden-change window."""
    cutoff = datetime.now(timezone.utc) - timedelta(seconds=seconds)
    out = []
    for r in rows:
        c = r.get("createdAt")
        if c is None:
            continue
        if getattr(c, "tzinfo", None) is None:
            c = c.replace(tzinfo=timezone.utc)
        if c >= cutoff:
            out.append(r)
    return out


def judge(stats: dict, previous: str = "OK", spike: dict | None = None) -> tuple[str, list[str]]:
    """Return (verdict, reasons). Deterministic, reproducible, no LLM."""
    if stats.get("n", 0) == 0:
        return "NO_DATA", ["no readings in the window"]

    reasons: list[str] = []

    # sudden change: a peak inside the short window is a BREACH at once,
    # no hysteresis — waiting for the mean would hide a gas leak
    if spike and spike.get("n"):
        if (spike.get("dustMax") or 0) >= DUST_HIGH:
            reasons.append(f"sudden dust peak {spike['dustMax']} ug/m3 in the last {SPIKE_WINDOW_SEC}s")
        if (spike.get("gasMax") or 0) >= GAS_SEVERE:
            reasons.append(f"sudden gas peak {spike['gasMax']}% in the last {SPIKE_WINDOW_SEC}s")
        if reasons:
            return "BREACH", reasons

    dust = stats.get("dustMean") or 0.0
    gas = stats.get("gasMean") or 0.0

    # to leave BREACH the value must fall below 0.75 x the entry threshold
    breach_dust = DUST_HIGH if previous != "BREACH" else DUST_HIGH * HYSTERESIS
    breach_gas = GAS_SEVERE if previous != "BREACH" else GAS_SEVERE * HYSTERESIS

    if dust >= breach_dust:
        reasons.append(f"dust mean {dust} ug/m3 >= {breach_dust:.0f}")
    if gas >= breach_gas:
        reasons.append(f"gas mean {gas}% >= {breach_gas:.0f}%")
    if reasons:
        return "BREACH", reasons

    watch_dust = DUST_MODERATE if previous != "WATCH" else DUST_MODERATE * HYSTERESIS
    watch_gas = GAS_DETECTED if previous != "WATCH" else GAS_DETECTED * HYSTERESIS
    if dust >= watch_dust:
        reasons.append(f"dust mean {dust} ug/m3 >= {watch_dust:.0f}")
    if gas >= watch_gas:
        reasons.append(f"gas mean {gas}% >= {watch_gas:.0f}%")
    if reasons:
        return "WATCH", reasons

    return "OK", ["within limits"]


RULE_VERSION = "rules-v1.1"
