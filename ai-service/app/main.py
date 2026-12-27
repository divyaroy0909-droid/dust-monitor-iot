"""Dust Monitor AI service — FastAPI.

    uvicorn app.main:app --reload --port 8000

Two things live here:
  * the compliance monitor, a background loop every 15 s (LangGraph)
  * the chatbot, POST /api/chat (LangGraph + Groq + AstraDB summaries)
"""
from __future__ import annotations

import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from . import config, mongo
from .chatbot import Chatbot
from .compliance import ComplianceMonitor, run_loop
from .store import make_store

logging.basicConfig(level=logging.INFO, format="[ai] %(message)s")
log = logging.getLogger("ai")

store = make_store()
monitor = ComplianceMonitor(store)
chatbot = Chatbot(store)


@asynccontextmanager
async def lifespan(app: FastAPI):
    task = asyncio.create_task(run_loop(monitor))
    log.info("compliance loop every %ss, window %s min", config.COMPLIANCE_INTERVAL_SEC, config.COMPLIANCE_WINDOW_MIN)
    try:
        yield
    finally:
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass
        monitor.flush_day()


app = FastAPI(title="Dust Monitor AI service", version="1.0.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in config.FRONTEND_ORIGIN.split(",")],
    allow_methods=["*"],
    allow_headers=["*"],
)


class ChatIn(BaseModel):
    message: str = Field(min_length=1, max_length=2000)
    deviceId: str | None = None


# ---- health --------------------------------------------------------------
@app.get("/health")
def health():
    ok, detail = mongo.ping()
    return {
        "ok": True,
        "mongo": "connected" if ok else "unreachable",
        "store": getattr(store, "backend", "unknown"),
        "llm": "groq:" + config.GROQ_MODEL if config.GROQ_API_KEY else "not configured",
    }


# ---- compliance ----------------------------------------------------------
@app.get("/api/compliance/status")
def compliance_status():
    return monitor.status()


@app.post("/api/compliance/run")
async def compliance_run():
    await monitor.cycle()
    return monitor.status()


@app.get("/api/compliance/alerts")
def compliance_alerts(
    deviceId: str | None = Query(None),
    limit: int = Query(50, ge=1, le=500),
):
    rows = store.alerts(deviceId, limit)
    return {"count": len(rows), "alerts": rows}


@app.get("/api/compliance/summaries")
def compliance_summaries(
    deviceId: str | None = Query(None),
    limit: int = Query(100, ge=1, le=500),
):
    rows = store.summaries(deviceId, limit)
    return {"count": len(rows), "summaries": rows}


# ---- chatbot -------------------------------------------------------------
@app.post("/api/chat")
async def chat(body: ChatIn):
    result = await chatbot.ask(body.message, body.deviceId)
    return result


@app.get("/api/chat/history")
def chat_history(
    deviceId: str | None = Query(None),
    limit: int = Query(50, ge=1, le=200),
):
    rows = list(reversed(store.messages(deviceId, limit)))
    return {"count": len(rows), "messages": rows}
