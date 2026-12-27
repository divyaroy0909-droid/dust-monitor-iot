# Dust & Compliance Monitor

An end-to-end air-quality monitoring system: an ESP32 device measures dust, gas,
temperature and humidity and streams them over Bluetooth LE to a web portal; a
Node backend stores the readings in MongoDB; a Python AI service runs a
compliance monitor every 20 seconds and a LangGraph chatbot that answers from
stored daily summaries, a glossary and the live readings.

![Dashboard](Dashboard.png)

*The portal after connecting the device: live tiles with tags, the rolling
live chart (dust on the left Y axis, gas % on the right), the daily summary
from AstraDB, the compliance monitor with its alerts, and the Sahayak chatbot
answering with a chart.*

---

## 1. What is on the screen

| Section | What it shows |
|---|---|
| **Device link** | Scan & connect / Disconnect, BLE state (`disconnected` → `connected` → `receiving live data`), device name `DustMon-0001` |
| **Tiles** | Dust µg/m³ (GOOD / MODERATE / HIGH / SEVERE), gas % (CLEAN / LITTLE / DETECTED / SEVERE), temperature °C, humidity % |
| **Live readings** | Rolling chart of the last 40 readings — dust (blue, left axis) and gas % (orange, right axis), updated on every BLE frame |
| **Daily summary** | Chart of daily mean dust from AstraDB + the latest summary sentence (written at IST day change) |
| **Compliance monitor** | Current verdict (OK / WATCH / BREACH), the LLM narrative, scrollable alert history |
| **Sahayak · assistant** | Chat: answers history, knowledge and readings questions; draws charts; refuses off-topic questions |

The whole page fits one screen — the left column scrolls, the right column
stacks the compliance panel over the chat, and alerts / summary / chat each
have their own scroll area.

---

## 2. The prototype circuit

![Circuit diagram](circuit.png)

The build starts from a **30-pin ESP32 WROOM dev board** on a breadboard,
powered over USB: the 5 V rail comes from the board's `VIN` pin for the two
sensors that need it, and the 3.3 V pin feeds the DHT22.

**Dust sensor — Sharp GP2Y1010AU0F (6 pins).** `V-LED` goes to 5 V through a
150 Ω resistor; `LED` (the LED-drive pin) goes to **GPIO 25**; `Vo` goes to
**GPIO 34**; `LED-GND` and `S-GND` go to the common ground; `Vcc` goes to 5 V.
A **220 µF capacitor** sits across 5 V and GND right at the sensor, because the
internal LED draws a short, sharp current pulse every 10 ms and the capacitor
keeps that pulse from dipping the supply.

**Gas sensor — MQ-135 (4 pins).** Heater `VCC` → 5 V, `GND` → ground. Its `A0`
analog output is **not** wired straight to the board: it passes through a
two-resistor divider first (the code assumes a ratio of 2.6) and then to
**GPIO 35**. The divider matters — the MQ-135 output can rise above 3.3 V and
the ESP32 pin would not survive it. `DO` is left unconnected.

**DHT22 (4 pins).** `VCC` → 3.3 V, `GND` → ground, `DATA` → **GPIO 4** with a
10 kΩ pull-up to 3.3 V (needed for the bare 4-pin package).

**Status LED** — GPIO 2 (the onboard LED), driven by the sketch.

Two decisions came out of getting it wrong first. The first wired build gave a
flat **0.000 V** from the dust sensor on every reading, so the whole thing was
stripped and re-wired stage by stage — power rails, then the LED side, then the
analog output — and the LED-drive pin was moved to GPIO 25. And both analog
inputs were kept on **ADC1** (GPIO 34 and 35) on purpose: ADC2 pins stop working
as soon as the radio is on, and this device runs Bluetooth — an ADC2 pin would
have silently stopped reading the moment BLE started.

### Pin map

| Signal | GPIO |
|---|---|
| dust LED drive (active LOW) | 25 |
| dust Vo (analog, ADC1) | 34 |
| MQ-135 A0 (analog, ADC1, via divider) | 35 |
| DHT22 data | 4 |
| status LED | 2 |

The constants live at the top of `firmware/src/main.cpp`; `include/pins.h` and
`include/config.h` are empty leftovers.

---

## 3. Prototype vs a reference-grade station

This build is a **prototype**: cheap sensors, a 5-second cadence, a single
compliance verdict. It is honest about what it can and cannot claim.

| | This prototype | A reference-grade station |
|---|---|---|
| Dust | one optical-scattering value (GP2Y1010AU0F), a relative fine-particle proxy | optical particle counter that sizes particles → separate **PM1 / PM2.5 / PM10** |
| Gas | MQ-135 — a relative **percent above the sensor's own baseline**, not selective | electrochemical cells per gas: NH₃, NO₂, SO₂, CO, O₃, with ppm/ppb calibration |
| Temp / RH | DHT22 | calibrated, used to correct the dust reading |
| Averaging | 1-minute window, 60-second spike check | CPCB 24-hour standards, 8 pollutants |
| Calibration | self-learned clean-air baseline | reference instrument, scheduled calibration |

What carries over unchanged: the architecture — `device → BLE → portal → API →
MongoDB → AI service → AstraDB` — and every layer above the sensor. A better
device only changes the sensing layer: a different sensor board, a wider frame
(two more `uint16` fields for PM2.5 and PM10), and per-pollutant limits in
`rules.py`. The portal, the compliance loop, the summaries and the chatbot do
not change.

---

## 4. Repository layout

```
firmware/          ESP32 firmware (PlatformIO): GP2Y1010 dust, MQ-135 gas, DHT22,
                   BLE GATT service, 11-byte frame every ~5 s
backend/           Node + Express API: auth (JWT), devices, ingest, readings  (port 5000)
ai-service/        FastAPI + LangGraph: compliance monitor, chatbot          (port 8000)
frontend/          React + Vite portal: sign-in, live BLE, charts, alerts, chat (port 5173)
shared/protocols/  JSON schemas for the serial / BLE message shapes
BLE.md             the BLE contract (UUIDs + byte layout)
```

---

## 5. Run locally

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

Everything else has a working default (see §10).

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

## 6. Data flow, stage by stage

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

## 7. Firmware — how it runs inside the ESP32

**Build and flash** (PlatformIO, folder `firmware/`):

```powershell
cd firmware
pio run -t upload
pio device monitor        # 115200 baud
```

`platformio.ini`: `espressif32@6.9.0`, board `esp32dev`, framework `arduino`,
`lib_deps` = Adafruit DHT sensor library + Adafruit Unified Sensor.

**The loop** (`src/main.cpp`):

1. **Dust read** — 100 LED pulses (~1 s): pull GPIO 25 low, wait 280 µs, read the
   analog pin, LED off for the rest of the 10 ms cycle (40 µs then 9480 µs).
2. **Baseline** — the minimum Vo of the last 300 samples (~5 minutes) is the
   clean-air baseline; the reading is the rise above it (`UG_PER_V 200`), then
   an EMA (`DUST_EMA 0.25`).
3. **Gas** — MQ-135 `Rs` from the divider-corrected voltage; percent above the
   cleanest air seen (`MQ_AUTO_R0`); `MQ_DIV 2.6`, `MQ_RL 10 kΩ`, `MQ_VCC 5 V`.
4. **DHT22** — temperature and humidity every 2 s.
5. **Every 5 s (`AVG_SECONDS`)** — average the window, tag it, print the block,
   and publish the BLE frame.

**Bands** (same values the AI rules use): dust GOOD <100 · MODERATE <250 ·
HIGH <400 · SEVERE ≥400 µg/m³; gas LITTLE <5 · DETECTED <20 · SEVERE ≥50 %.

**Serial output** — three lines every 5 s:

```
DUST   420 ug/m3   SEVERE    Heavy dust - avoid staying here.
GAS     63%        SEVERE    Strong gas - leave the area.
AIR   27.4 C   58 %RH
```

`CSV_MODE = true` switches to one machine-readable line:
`t_s,dust_ugm3,dust_tag,gas_pct,gas_tag,temp_c,rh_pct`.

**Bluetooth** — `bleBegin(BLE_NAME)` in `setup()`, `blePublish(ugAvg, gasPct, tC, rh, warm)`
at the end of each block. Change `BLE_NAME` per unit. The 11-byte frame:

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

## 8. The agentic workflows (LangGraph)

Two separate graphs, both in `ai-service/app/`.

### 8.1 Compliance monitor — a LangGraph loop, every 20 seconds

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

### 8.2 Chatbot — self-retrieval, `POST /api/chat`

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

### 8.3 AstraDB collections

| Collection | Written by | Holds |
|---|---|---|
| `compliance_alerts` | `record` node | verdict, severity, stats, reasons, narrative, ruleVersion, createdAt |
| `daily_summaries` | day change / shutdown | deviceId, date, n, dustMean, dustMax, gasMax, watch/breach cycles, verdict, summary |
| `chat_messages` | chatbot | role, content, deviceId, createdAt |

Collections are created on first run.

---

## 9. APIs

### AI service (FastAPI, port 8000)

| Method | Path | Purpose |
|---|---|---|
| GET | `/health` | mongo, store backend, llm |
| GET | `/api/compliance/status` | per-device verdict, stats, narrative, cycle count |
| POST | `/api/compliance/run` | run one compliance cycle now |
| GET | `/api/compliance/alerts?deviceId=&limit=` | alert history |
| GET | `/api/compliance/summaries?deviceId=&limit=` | daily summaries |
| POST | `/api/chat` | `{ "message": "...", "deviceId": "DustMon-0001" }` → answer, sources, intent, chart |
| GET | `/api/chat/history?deviceId=&limit=` | stored messages |

### Backend (Node, port 5000)

- `POST /api/auth/register`, `POST /api/auth/login`, `GET /api/auth/me`
- `GET /api/devices`, `POST /api/devices/register`
- `POST /api/ingest`, `GET /api/readings?limit=50`

All device and reading endpoints need a `Bearer` token; readings are scoped to their owner.

---

## 10. Configuration (`.env`)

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

## 11. Notes and limits

- Web Bluetooth needs HTTPS or `http://localhost`, Chrome/Edge desktop or Chrome
  Android. Not Safari, not Firefox, not iOS.
- The browser tab is the pipe: close it and the stream stops. This is a demo path,
  not 24/7 background monitoring.
- One BLE connection at a time; a phone holding it blocks the browser picker.
- Dust and gas values are prototype sensor outputs, not certified PM2.5/PM10 or ppm.
- The compliance monitor calls the LLM every 20 s per device (~4,300 calls/day);
  the rules — not the model — decide the verdict.
- The `daily_summaries` chart is approximate: one point per day summary.
