"""The chatbot — a LangGraph workflow over AstraDB summaries + knowledge + web.

    classify ──(irrelevant)──▶ refuse
        │
        └─(relevant)──▶ retrieve ──▶ maybe_web ──▶ generate

History questions ("what was the status last month") are answered from the
daily summaries the compliance monitor wrote to AstraDB. Knowledge questions
fall back to a built-in glossary and, if enabled, a web search.
"""
from __future__ import annotations

import html
import logging
import re
from datetime import date, datetime, timedelta, timezone
from typing import TypedDict

from langgraph.graph import END, START, StateGraph

from . import config
from .llm import get_llm, text_of
from .store import now_iso

log = logging.getLogger("ai.chat")

REFUSAL = (
    "Sorry, I can only answer questions about dust, air quality, your device "
    "readings and compliance limits — this question looks irrelevant."
)

# ---- a small built-in glossary (works with no internet, no key) ----------
GLOSSARY: dict[str, str] = {
    "pm2.5": "PM2.5 is fine particulate matter up to 2.5 micrometres across. It reaches the deepest "
             "parts of the lungs. India's 24-hour CPCB standard is 60 ug/m3.",
    "pm10": "PM10 is particulate matter up to 10 micrometres. India's 24-hour CPCB standard is 100 ug/m3.",
    "aqi": "AQI (Air Quality Index) is a 0-500 scale that turns pollutant concentrations into one number: "
           "0-50 Good, 51-100 Satisfactory, 101-200 Moderate, 201-300 Poor, 301-400 Very Poor, 401-500 Severe.",
    "cpcb": "CPCB is India's Central Pollution Control Board. It sets the National Ambient Air Quality "
            "Standards under the Air (Prevention and Control of Pollution) Act, 1981.",
    "naaqs": "NAAQS are the National Ambient Air Quality Standards notified by CPCB in 2009 — the "
             "24-hour limits for PM2.5, PM10, NO2, SO2, CO, O3, NH3 and Pb.",
    "dust": "Dust is airborne particulate matter. In this device it is measured by an optical sensor "
            "(GP2Y1010AU0F) that scatters infrared light off particles.",
    "gas": "The gas channel uses an MQ-135 sensor. It reports a percentage above the clean-air baseline, "
           "not ppm — the sensor cannot give a calibrated concentration.",
    "humidity": "Relative humidity (RH) is the amount of water vapour in the air as a percentage of the "
                "maximum it can hold at that temperature. High RH makes optical dust sensors read high.",
    "ppm": "ppm is parts per million — one part of a gas in a million parts of air. "
           "1 ppm of ammonia is about 696 ug/m3.",
}

RELEVANT_WORDS = (
    "dust", "air", "aqi", "pm2", "pm10", "particulate", "gas", "ammonia", "nh3", "humidity",
    "temperature", "temp", "compliance", "cpcb", "naaqs", "limit", "reading", "sensor",
    "pollution", "device", "dustmon", "monitor", "alert", "verdict", "status", "report",
    "yesterday", "today", "month", "week", "day", "history", "summary", "trend", "peak",
    "smoke", "exposure", "quality", "weather", "health", "safe", "standard", "index",
)


class ChatState(TypedDict, total=False):
    question: str
    device_id: str
    relevant: bool
    intent: str          # history | knowledge | general | irrelevant
    needs_readings: bool # self-retrieval decision: does this question need the raw readings?
    readings_minutes: int
    readings_rows: list[dict]
    chart: dict | None
    context: list[str]
    sources: list[str]
    answer: str


IST = timezone(timedelta(hours=5, minutes=30))


def _fmt_ts(dt) -> str:
    if dt is None:
        return "?"
    if getattr(dt, "tzinfo", None) is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(IST).strftime("%H:%M:%S IST")


# ---- helpers -------------------------------------------------------------

def _looks_relevant(question: str) -> bool:
    q = question.lower()
    return any(w in q for w in RELEVANT_WORDS)


def _date_window(question: str) -> tuple[date, date]:
    """Which days does the question ask about? (start, end) inclusive."""
    q = question.lower()
    today = date.today()
    if "yesterday" in q:
        d = today - timedelta(days=1)
        return d, d
    if "last week" in q:
        return today - timedelta(days=7), today
    if "last month" in q:
        first = today.replace(day=1)
        prev_end = first - timedelta(days=1)
        return prev_end.replace(day=1), prev_end
    if "this month" in q:
        return today.replace(day=1), today
    if "this week" in q:
        return today - timedelta(days=today.weekday()), today
    if "today" in q:
        return today, today
    m = re.search(r"(\d+)\s+days?", q)
    if m:
        n = int(m.group(1))
        return today - timedelta(days=n), today
    return today - timedelta(days=7), today


def web_search(query: str, n: int = 3) -> list[dict]:
    """DuckDuckGo HTML endpoint — no API key. Returns [] on any failure."""
    if not config.WEB_SEARCH_ENABLED:
        return []
    try:
        import httpx

        r = httpx.get(
            "https://html.duckduckgo.com/html/",
            params={"q": query},
            headers={"User-Agent": "Mozilla/5.0 (dust-monitor assistant)"},
            timeout=8.0,
        )
        r.raise_for_status()
        text = r.text
        titles = re.findall(r'class="result__a"[^>]*href="([^"]+)"[^>]*>(.*?)</a>', text, re.S)
        snippets = re.findall(r'class="result__snippet"[^>]*>(.*?)</a>', text, re.S)
        out = []
        for i, (url, title) in enumerate(titles[:n]):
            clean = lambda s: html.unescape(re.sub(r"<[^>]+>", "", s)).strip()
            out.append({
                "title": clean(title),
                "url": url,
                "snippet": clean(snippets[i]) if i < len(snippets) else "",
            })
        return out
    except Exception as exc:
        log.info("web search skipped: %s", exc)
        return []


# ---- nodes ---------------------------------------------------------------

def node_classify(state: ChatState) -> ChatState:
    q = state.get("question", "").strip()
    if not q:
        return {"relevant": False, "intent": "irrelevant"}

    llm = get_llm(temperature=0.0, max_tokens=40)
    if llm is not None:
        try:
            prompt = (
                "Classify the user question about a dust & air-quality monitoring device. "
                'Reply with JSON only: {"relevant": true|false, "intent": "history"|"knowledge"|"general"}. '
                "relevant = about dust, air quality, sensors, compliance, the user's readings or device. "
                "Anything else (coding help, jokes, politics, personal chat) is relevant=false.\n"
                f"Question: {q}"
            )
            raw = text_of(llm.invoke([("human", prompt)]))
            m = re.search(r"\{.*\}", raw, re.S)
            if m:
                import json

                data = json.loads(m.group(0))
                return {"relevant": bool(data.get("relevant", True)), "intent": str(data.get("intent", "general"))}
        except Exception as exc:
            log.info("classify via llm failed: %s", exc)

    # fallback: keyword check
    if not _looks_relevant(q):
        return {"relevant": False, "intent": "irrelevant"}
    if any(w in q.lower() for w in ("yesterday", "month", "week", "today", "history", "status", "trend", "peak", "summary")):
        return {"relevant": True, "intent": "history"}
    return {"relevant": True, "intent": "knowledge"}


def node_refuse(state: ChatState) -> ChatState:
    return {"answer": REFUSAL, "sources": [], "context": []}


def make_retrieve(store):
    """Pull the day summaries for the asked date range, and the glossary entries."""

    def node_retrieve(state: ChatState) -> ChatState:
        device_id = state.get("device_id")
        q_lower = state.get("question", "").lower()
        asks_time = any(w in q_lower for w in ("yesterday", "today", "month", "week", "days", "history", "status", "trend", "peak", "summary", "report"))
        start, end = _date_window(state.get("question", ""))
        context: list[str] = []
        sources: list[str] = []

        try:
            rows = store.summaries(device_id=device_id, limit=200) if asks_time else []
            for r in rows:
                d = r.get("date")
                if d and start.isoformat() <= d <= end.isoformat():
                    context.append(f"[{d}] {r.get('summary')} (verdict {r.get('verdict')})")
                    sources.append(f"summary {d}")
        except Exception as exc:
            log.info("summary read failed: %s", exc)

        q = state.get("question", "").lower()
        for term, definition in GLOSSARY.items():
            if term in q:
                context.append(f"Glossary — {term}: {definition}")
                sources.append("glossary")

        return {"context": context, "sources": sources}

    return node_retrieve


READING_WORDS = ("last", "minute", "minutes", "recent", "now", "current", "live", "latest",
                 "hour", "today", "breach", "spike", "high", "peak", "crossed", "reading")


def _parse_minutes(question: str) -> int:
    q = question.lower()
    m = re.search(r"(\d+)\s*(?:min|minute|minutes)", q)
    if m:
        return max(1, min(int(m.group(1)), 1440))
    if "hour" in q:
        return 60
    if "day" in q or "today" in q:
        return 1440
    return 5


def node_self_retrieve(state: ChatState) -> ChatState:
    """Self-retrieval: the model decides whether this question needs the raw
    readings, and over how many minutes. Falls back to keywords."""
    q = state.get("question", "")
    minutes = _parse_minutes(q)
    llm = get_llm(temperature=0.0, max_tokens=120)
    if llm is not None:
        try:
            prompt = (
                "You decide whether a question about a dust monitor needs the recent raw readings "
                "(last minutes) or is answered from day summaries and glossary. "
                'Reply JSON only: {"needs_readings": true|false, "minutes": <int>}.\n'
                f"Question: {q}"
            )
            raw = text_of(llm.invoke([("human", prompt)]))
            m = re.search(r"\{.*\}", raw, re.S)
            if m:
                import json

                data = json.loads(m.group(0))
                return {
                    "needs_readings": bool(data.get("needs_readings", False)),
                    "readings_minutes": int(data.get("minutes") or minutes),
                }
        except Exception as exc:
            log.info("self-retrieve via llm failed: %s", exc)

    low = q.lower()
    return {
        "needs_readings": any(w in low for w in READING_WORDS),
        "readings_minutes": minutes,
    }


def describe_readings(rows: list[dict], minutes: int) -> list[str]:
    """Turn raw readings into a few context lines the model can quote."""
    if not rows:
        return [f"No readings in the last {minutes} minutes."]

    from . import rules

    stats = rules.compute_stats(rows)
    first, last = rows[0].get("createdAt"), rows[-1].get("createdAt")
    lines = [
        f"Readings {_fmt_ts(first)} to {_fmt_ts(last)} ({minutes} min, {stats['n']} rows): "
        f"dust mean {stats.get('dustMean')} ug/m3, max {stats.get('dustMax')}, p95 {stats.get('dustP95')}; "
        f"gas mean {stats.get('gasMean')}%, max {stats.get('gasMax')}%; "
        f"temp {stats.get('tempMean')} C, RH {stats.get('rhMean')}%."
    ]

    high = [r for r in rows
            if (r.get("dustUgm3") or 0) >= rules.DUST_HIGH or (r.get("gasPct") or 0) >= rules.GAS_SEVERE]
    if high:
        first_high, last_high = high[0].get("createdAt"), high[-1].get("createdAt")
        lines.append(
            f"{len(high)} of {stats['n']} readings crossed a peak limit "
            f"(dust >= {rules.DUST_HIGH:.0f} ug/m3 or gas >= {rules.GAS_SEVERE:.0f}%). "
            f"First at {_fmt_ts(first_high)}, last at {_fmt_ts(last_high)}."
        )
        top = sorted(high, key=lambda r: (r.get("dustUgm3") or 0) + (r.get("gasPct") or 0) * 8, reverse=True)[:5]
        for r in top:
            lines.append(
                f"  {_fmt_ts(r.get('createdAt'))}: dust {r.get('dustUgm3')} ug/m3, gas {r.get('gasPct')}%"
            )
    else:
        lines.append(f"No reading crossed a peak limit in the last {minutes} minutes.")
    return lines


def node_readings(state: ChatState) -> ChatState:
    from . import mongo

    minutes = int(state.get("readings_minutes") or 5)
    try:
        rows = mongo.window(minutes, state.get("device_id"))
    except Exception as exc:
        log.info("readings fetch failed: %s", exc)
        return {"context": state.get("context", []) + [f"Could not read recent readings: {exc}"]}
    if not rows:
        return {"context": state.get("context", []) + [f"No readings in the last {minutes} minutes."],
                "readings_rows": []}
    return {
        "context": state.get("context", []) + describe_readings(rows, minutes),
        "sources": state.get("sources", []) + [f"readings last {minutes} min"],
        "readings_rows": rows,
    }


CHART_WORDS = ("graph", "chart", "plot", "trend", "visual", "draw", "curve", "histogram", "show me the readings")


def _wants_chart(question: str) -> bool:
    q = question.lower()
    return any(w in q for w in CHART_WORDS)


def _bucket(values: list[float], max_points: int = 24) -> list[float]:
    if len(values) <= max_points:
        return [round(v, 1) for v in values]
    step = len(values) / max_points
    out = []
    for i in range(max_points):
        chunk = values[int(i * step): max(int((i + 1) * step), int(i * step) + 1)]
        out.append(round(sum(chunk) / len(chunk), 1))
    return out


def _time_labels(rows: list[dict], max_points: int = 24) -> list[str]:
    """Labels for bucketed rows: HH:MM IST of each bucket's first row."""
    n = len(rows)
    if n <= max_points:
        return [_fmt_ts(r.get("createdAt"))[0:5] for r in rows]
    step = n / max_points
    return [_fmt_ts(rows[int(i * step)].get("createdAt"))[0:5] for i in range(max_points)]


def make_chart(store):
    def node_chart(state: ChatState) -> ChatState:
        if not _wants_chart(state.get("question", "")):
            return {}
        rows = state.get("readings_rows") or []
        if rows:
            dust = _bucket([float(r.get("dustUgm3") or 0) for r in rows])
            gas = _bucket([float(r.get("gasPct") or 0) for r in rows])
            return {"chart": {
                "title": f"Live readings — last {state.get('readings_minutes', 5)} min",
                "x": _time_labels(rows),
                "series": [
                    {"name": "Dust µg/m³", "values": dust},
                    {"name": "Gas %", "values": gas},
                ],
                "note": "from raw readings in MongoDB",
            }}

        # otherwise: the daily summaries in AstraDB, newest last
        try:
            summaries = store.summaries(device_id=state.get("device_id"), limit=60)
        except Exception as exc:
            log.info("chart summaries failed: %s", exc)
            return {}
        summaries = sorted([x for x in summaries if x.get("date")], key=lambda x: x["date"])[-30:]
        if not summaries:
            return {}
        return {"chart": {
            "title": "Dust — daily mean by day (µg/m³)",
            "x": [s["date"][5:] for s in summaries],
            "series": [{"name": "Dust mean µg/m³", "values": [s.get("dustMean") or 0 for s in summaries]}],
            "note": "approximate — one point per daily summary",
        }}
    return node_chart


def node_web(state: ChatState) -> ChatState:
    """Only for a knowledge question the glossary could not answer."""
    if state.get("context") or state.get("intent") != "knowledge":
        return {}
    results = web_search(state.get("question", ""))
    if not results:
        return {}
    extra = [f"{r['title']}: {r['snippet']} ({r['url']})" for r in results]
    return {"context": state.get("context", []) + extra,
            "sources": state.get("sources", []) + [r["url"] for r in results]}


def node_generate(state: ChatState) -> ChatState:
    question = state.get("question", "")
    context = state.get("context", [])

    if not context:
        return {
            "answer": (
                "I don't have anything on that for this device yet. "
                "The compliance monitor writes one summary per day, so check back after a full day of readings."
            ),
            "sources": state.get("sources", []),
        }

    llm = get_llm(temperature=0.2, max_tokens=600)
    ctx_text = "\n".join(f"- {c}" for c in context[:12])
    if llm is None:
        # no key: answer from the context directly
        return {"answer": "Here is what I have:\n" + ctx_text, "sources": state.get("sources", [])}

    chart = state.get("chart")
    system = (
        "You are the Dust Monitor assistant. Answer ONLY from the context below. "
        "If the context does not contain the answer, say so plainly. "
        "Keep it short (max 90 words). No markdown headings."
    )
    if chart:
        names = ", ".join(s.get("name", "") for s in chart.get("series", []))
        system += (
            f" A chart is drawn under your answer: '{chart.get('title')}' ({names}). "
            "Refer to it as shown below; never say you cannot draw a graph."
        )
    try:
        msg = llm.invoke([("system", system), ("human", f"Context:\n{ctx_text}\n\nQuestion: {question}")])
        return {"answer": text_of(msg), "sources": state.get("sources", [])}
    except Exception as exc:
        log.warning("generate failed: %s", exc)
        return {"answer": "Here is what I have:\n" + ctx_text, "sources": state.get("sources", [])}


def _route_after_classify(state: ChatState) -> str:
    return "retrieve" if state.get("relevant") else "refuse"


def _route_after_self_retrieve(state: ChatState) -> str:
    return "readings" if state.get("needs_readings") else "web"


def build_graph(store):
    g = StateGraph(ChatState)
    g.add_node("classify", node_classify)
    g.add_node("refuse", node_refuse)
    g.add_node("retrieve", make_retrieve(store))
    g.add_node("self_retrieve", node_self_retrieve)
    g.add_node("readings", node_readings)
    g.add_node("web", node_web)
    g.add_node("chart", make_chart(store))
    g.add_node("generate", node_generate)

    g.add_edge(START, "classify")
    g.add_conditional_edges("classify", _route_after_classify, {"retrieve": "retrieve", "refuse": "refuse"})
    g.add_edge("retrieve", "self_retrieve")
    g.add_conditional_edges("self_retrieve", _route_after_self_retrieve, {"readings": "readings", "web": "web"})
    g.add_edge("readings", "web")
    g.add_edge("web", "chart")
    g.add_edge("chart", "generate")
    g.add_edge("refuse", END)
    g.add_edge("generate", END)
    return g.compile()


class Chatbot:
    def __init__(self, store) -> None:
        self.store = store
        self.graph = build_graph(store)

    async def ask(self, question: str, device_id: str | None = None) -> dict:
        state: ChatState = {"question": question, "device_id": device_id}
        try:
            result: ChatState = await self.graph.ainvoke(state)
        except Exception as exc:
            log.warning("chat graph failed: %s", exc)
            return {"answer": "The assistant hit an error. Try again in a moment.", "sources": [], "intent": "error"}

        answer = result.get("answer", "")
        try:
            self.store.add_message({"role": "user", "content": question, "deviceId": device_id, "createdAt": now_iso()})
            self.store.add_message({"role": "assistant", "content": answer, "deviceId": device_id, "createdAt": now_iso()})
        except Exception as exc:
            log.info("message save failed: %s", exc)

        return {
            "answer": answer,
            "sources": result.get("sources", []),
            "intent": result.get("intent", "general"),
            "relevant": bool(result.get("relevant", True)),
            "chart": result.get("chart"),
        }
