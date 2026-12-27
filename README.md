# Dust & Compliance Monitor

An end-to-end air-quality monitoring system: an ESP32 device measures dust, gas,
temperature and humidity and streams them over Bluetooth LE to a web portal; a
Node backend stores the readings in MongoDB; a Python AI service runs a
compliance monitor every 20 seconds and a LangGraph chatbot that answers from
stored daily summaries, a glossary and the live readings.

```
ESP32 (BLE) ──▶ browser portal ──▶ Express API ──▶ MongoDB ──▶ AI service ──▶ AstraDB
                  (React)            (JWT)          (readings)   (LangGraph)    (summaries)
                                                                      │
                                                                      ▼
                                                              compliance alerts
                                                              + chatbot answers
```

---

## 1. Repository layout

```
firmware/          ESP32 firmware (PlatformIO): GP2Y1010 dust, MQ-135 gas, DHT22,
                   NimBLE/Bluedroid GATT service, 11-byte frame every ~6 s
backend/           Node + Express API: auth (JWT), devices, ingest, readings  (port 5000)
ai-service/        FastAPI + LangGraph: compliance monitor, chatbot          (port 8000)
frontend/          React + Vite portal: sign-in, live BLE, charts, alerts, chat (port 5173)
shared/protocols/  JSON schemas for the serial / BLE message shapes
BLE.md             the BLE contract (UUIDs + byte layout)
```

---

## 2. Run locally

### 0. Prerequisites

- Node.js 20+ (brings `npm`)
- Python 3.11+
- Docker Desktop (for MongoDB) — or a local MongoDB
- Chrome or Edge (Web Bluetooth is not available in Firefox/Safari/iOS)

### 1. MongoDB

```powershell
docker compose up -d mongodb
```

### 2. One `.env` at the repository root

```powershell
Copy-Item .env.example .env
```

Fill in the four blanks:

| Variable | Where to get it |
|---|---|
| `JWT_SECRET` | any long random text |
| `GROQ_API_KEY` | console.groq.com → API Keys |
| `ASTRADB_API_KEY` | AstraDB → Connect → Application Token (`AstraCS:…`, Database Administrator role) |
| `ASTRADB_ENDPOINT` | AstraDB → Connect → API Endpoint (`https://<id>-<region>.apps.astra.datastax.com`) |

Everything else has a working default (see §7).

### 3. Backend

```powershell
cd backend
npm install
npm run dev
```
→ `[api] listening on http://localhost:5000`, `[db] connected: dust_monitor`

### 4. AI service

```powershell
cd ai-service
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```
→ `[ai] store: AstraDB (default_keyspace)`, `[ai] compliance loop every 20s, window 1 min`

Check: `http://localhost:8000/health`
```json
{"ok":true,"mongo":"connected","store":"astra","llm":"groq:openai/gpt-oss-20b"}
```

Without Astra keys the service falls back to an in-memory store (it still runs);
without a Groq key the chatbot answers from context only.

### 5. Frontend

```powershell
cd frontend
npm install
npm run dev
```
Open **http://localhost:5173**, sign in, **Scan & connect**, pick `DustMon-0001`.

---

## 3. Data flow, stage by stage

| Stage | What happens | Where |
|---|---|---|
| Sense | GP2Y1010AU0F dust (optical), MQ-135 gas (%), DHT22 temperature/humidity | `firmware/src/main.cpp` |
| Frame | 11 bytes: magic `0xA5`, seq, dust u16, gas u8 (0xFF = no signal), temp i16×100, rh u16×100, flags, CRC-8 | `firmware/src/ble_service.cpp` |
| BLE | GATT notify, service `6d757374-0000-…`, characteristic `6d757374-0001-…`, name `DustMon-0001` | `firmware/src/ble_service.h` |
| Receive | browser Web Bluetooth → decode → CRC check → tiles + live chart | `frontend/src/lib/dustmon-ble.js` |
| Ingest | `POST /api/ingest` (JWT) → validates → one `readings` document in MongoDB | `backend/src/server.js` |
| Monitor | every 20 s: read last 1 min from MongoDB → rules → verdict → LLM sentence → alert | `ai-service/app/compliance.py` |
| Summarise | at IST day change: one summary document per device → AstraDB | `ai-service/app/compliance.py` |
| Ask | `POST /api/chat` → LangGraph → answer (+ chart) from AstraDB / glossary / readings / web | `ai-service/app/chatbot.py` |

---

## 4. The agentic workflows (LangGraph)

Two separate graphs, both in `ai-service/app/`.

### 4.1 Compliance monitor — a LangGraph loop, every 20 seconds

```
START → fetch → evaluate → explain → record → END
```

| Node | What it does |
|---|---|
| `fetch` | reads the last `COMPLIANCE_WINDOW_MIN` (1 min) of readings from MongoDB |
| `evaluate` | computes stats (n, dust mean/max/p95, gas mean/max) and the verdict from deterministic rules; also computes the 60-second **spike** stats |
| `explain` | calls Groq (`openai/gpt-oss-20b`, `reasoning_effort=low`) for ONE operator sentence — **every cycle, whatever the verdict is** |
| `record` | writes an alert document when the verdict *changed* to WATCH or BREACH |

**Rules** (`rules.py`, deterministic — the model never decides):

- dust: GOOD < 100 · MODERATE < 250 · HIGH < 400 · SEVERE ≥ 400 µg/m³
- gas: CLEAN < 5 · LITTLE < 20 · DETECTED < 50 · SEVERE ≥ 50 %
- verdict: **BREACH** if dust mean ≥ 400 or gas mean ≥ 50; **WATCH** if ≥ 250 / ≥ 20; else OK
- **hysteresis**: to leave a verdict the value must fall below 75 % of the threshold
- **spike window**: any single reading in the last 60 s at dust ≥ 400 or gas ≥ 50 is an
  immediate BREACH — a sudden leak is not averaged away by a quiet minute
- `NO_DATA` when the window is empty

**State carried per device** (in memory): verdict, stats, spike, reasons, narrative,
last LLM time, and the **day accumulator** (count, dust sum/max, gas max, watch/breach
cycles). At the IST date change the accumulator is written to AstraDB
`daily_summaries` and reset. On shutdown `flush_day()` writes the partial day.

### 4.2 Chatbot — self-retrieval, `POST /api/chat`

```
START → classify ──(irrelevant)──▶ refuse → END
             │
             └─(relevant)──▶ retrieve → self_retrieve ──(needs readings?)──▶ readings
                                                     │                          │
                                                     └──────────▶ web ◀─────────┘
                                                                    │
                                                                  chart → generate → END
```

| Node | What it does |
|---|---|
| `classify` | LLM JSON: is the question about dust/air/device at all? (`history` / `knowledge` / `general` / irrelevant). Keyword fallback. Irrelevant → fixed refusal sentence |
| `retrieve` | pulls AstraDB `daily_summaries` for the date range the question asks about ("yesterday", "last month", "this week"…), plus matching glossary entries |
| `self_retrieve` | **the model decides** whether the question needs the raw readings and over how many minutes (`{"needs_readings": true, "minutes": 5}`) — with a keyword fallback |
| `readings` | reads `mongo.window(minutes, deviceId)` and builds context: window stats, how many readings crossed a peak limit, first/last time, top 5 with timestamps |
| `web` | only for a knowledge question the glossary could not answer — DuckDuckGo HTML search (no key), switched by `WEB_SEARCH_ENABLED` |
| `chart` | if the question asks for a graph/trend/plot: builds a chart **spec** from real data — raw readings (bucketed to ≤24 points) or the daily summaries (one point per day) |
| `generate` | Groq answer, strictly from the context; if a chart is attached the model is told so and refers to it |

Every user and assistant message is stored in AstraDB `chat_messages`.

**Chart spec** returned to the portal (rendered by `frontend/src/components/MiniChart.jsx`):

```json
{ "title": "Dust — daily mean by day (µg/m³)",
  "x": ["12-21", "12-22", "…"],
  "series": [{ "name": "Dust mean µg/m³", "values": [120, 140, …] }],
  "note": "approximate — one point per daily summary" }
```

Series 0 is drawn on the left Y axis, series 1 on the right Y axis (dust left,
gas % right), each scaled to its own max.

### 4.3 AstraDB collections

| Collection | Written by | Holds |
|---|---|---|
| `compliance_alerts` | `record` node | verdict, severity, stats, reasons, narrative, ruleVersion, createdAt |
| `daily_summaries` | day change / shutdown | deviceId, date, n, dustMean, dustMax, gasMax, watch/breach cycles, verdict, summary |
| `chat_messages` | chatbot | role, content, deviceId, createdAt |

Collections are created on first run.

---

## 5. AI service API

| Method | Path | Purpose |
|---|---|---|
| GET | `/health` | mongo, store backend, llm |
| GET | `/api/compliance/status` | per-device verdict, stats, narrative, cycle count |
| POST | `/api/compliance/run` | run one compliance cycle now |
| GET | `/api/compliance/alerts?deviceId=&limit=` | alert history |
| GET | `/api/compliance/summaries?deviceId=&limit=` | daily summaries |
| POST | `/api/chat` | `{ "message": "...", "deviceId": "DustMon-0001" }` → answer, sources, intent, chart |
| GET | `/api/chat/history?deviceId=&limit=` | stored messages |

## 6. Backend API (Node)

- `POST /api/auth/register`, `POST /api/auth/login`, `GET /api/auth/me`
- `GET /api/devices`, `POST /api/devices/register`
- `POST /api/ingest`, `GET /api/readings?limit=50`

All device and reading endpoints need a `Bearer` token; readings are scoped to their owner.

---

## 7. Configuration (`.env`)

| Variable | Default | Meaning |
|---|---|---|
| `BACKEND_PORT` | 5000 | Express port |
| `MONGODB_URI` | `mongodb://localhost:27017/dust_monitor` | readings database |
| `JWT_SECRET` | — | signs login tokens (required) |
| `FRONTEND_ORIGIN` | `http://localhost:5173` | CORS origin |
| `AI_PORT` | 8000 | FastAPI port |
| `GROQ_API_KEY` | — | Groq key |
| `GROQ_MODEL` | `openai/gpt-oss-20b` | chat + compliance explanation |
| `ASTRADB_API_KEY` | — | AstraDB application token |
| `ASTRADB_ENDPOINT` | — | AstraDB API endpoint |
| `ASTRADB_KEYSPACE` | `default_keyspace` | Astra keyspace |
| `COMPLIANCE_INTERVAL_SEC` | 20 | compliance loop period |
| `COMPLIANCE_WINDOW_MIN` | 1 | readings window for the mean verdict |
| `LLM_COOLDOWN_SEC` | 300 | kept for reference; the loop now calls the model every cycle |
| `WEB_SEARCH_ENABLED` | 1 | allow DuckDuckGo fallback in the chatbot |

Frontend overrides (optional, `frontend/.env`): `VITE_API_URL` (default
`http://localhost:5000`), `VITE_AI_URL` (default `http://localhost:8000`).

---

## 8. Portal (what is on screen)

- **Device link** — Scan & connect / Disconnect, BLE status
- **Tiles** — dust µg/m³, gas %, temperature, humidity with tags
- **Live readings** — rolling chart of the last 40 readings (dust + gas)
- **Daily summary** — chart of the last days from AstraDB + the latest summary text
- **Compliance monitor** — current verdict, narrative, scrollable alerts list
- **Sahayak (assistant)** — chat with charts; starter questions are compact chips

The page fits one screen: the left column scrolls, the right column stacks the
compliance panel over the chat, alerts and summary have their own scroll areas.

---

## 9. BLE protocol (firmware)

- Device name `DustMon-0001`, service `6d757374-0000-4d6f-6e00-000000000000`,
  notify characteristic `6d757374-0001-4d6f-6e00-000000000001`
- 11-byte frame, little-endian, CRC-8 poly 0x07:

| byte | field |
|---|---|
| 0 | `0xA5` magic |
| 1 | seq (wraps at 256) |
| 2–3 | dust µg/m³ (u16) |
| 4 | gas % (u8, 0xFF = no signal) |
| 5–6 | temperature ×100 (i16, −32768 = none) |
| 7–8 | humidity ×100 (u16, 0xFFFF = none) |
| 9 | flags: bit0 warming up, bit1 gas valid |
| 10 | CRC-8 over bytes 0–9 |

---

## 10. Notes and limits

- Web Bluetooth needs HTTPS or `http://localhost`, Chrome/Edge desktop or Chrome
  Android. Not Safari, not Firefox, not iOS.
- The browser tab is the pipe: close it and the stream stops. This is a demo path,
  not 24/7 background monitoring.
- One BLE connection at a time; a phone holding it blocks the browser picker.
- Dust and gas values are prototype sensor outputs, not certified PM2.5/PM10 or ppm.
- The compliance monitor calls the LLM every 20 s per device (~4,300 calls/day);
  the rules — not the model — decide the verdict.
- The `daily_summaries` chart is approximate: one point per day summary.
