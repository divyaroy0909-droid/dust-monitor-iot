# Dust Monitor — Smart Air Quality Monitoring Platform

Dust Monitor is an IoT-based air-quality monitoring platform designed to help individuals, institutions, industries, and local authorities understand their surrounding environmental conditions. The product combines an ESP32-based sensor device, a web dashboard, cloud data storage, and a planned AI-assisted environmental insight system.

The long-term goal is to build a product that can be deployed at multiple locations, associate each device with a customer account, monitor sensor readings over time, and provide useful reports and recommendations.

> **Project status:** The repository currently contains an early end-to-end prototype for customer authentication, ESP32 Bluetooth Low Energy (BLE) connectivity, live readings, and MongoDB storage. The AI assistant, RAG knowledge base, automated compliance reports, and production deployment described below are planned development—not features to assume are already operational.

---

## Contents

- [Project vision](#project-vision)
- [What the platform will do](#what-the-platform-will-do)
- [System architecture](#system-architecture)
- [Hardware](#hardware)
- [Software stack](#software-stack)
- [Current implementation](#current-implementation)
- [Repository layout](#repository-layout)
- [ESP32 BLE protocol](#esp32-ble-protocol)
- [Data flow](#data-flow)
- [Local development setup](#local-development-setup)
- [API overview](#api-overview)
- [Development roadmap](#development-roadmap)
- [Important engineering notes](#important-engineering-notes)
- [Contributing](#contributing)

---

## Project vision

We want to develop a connected air-quality monitoring product—not just a sensor demo. A customer should be able to:

1. Purchase or receive a Dust Monitor device.
2. Create an account and sign in to the web portal.
3. Scan for and connect their ESP32-powered device.
4. View live environmental readings and device status.
5. Store readings against their account and review historical trends.
6. Receive understandable insights, alerts, and periodic reports as those capabilities are developed.

The platform is being developed collaboratively across embedded systems/electronics and software. The embedded side is responsible for sensor interfacing, ESP32 firmware, and BLE communication. The software side is responsible for the web application, backend services, databases, and AI integration.

## What the platform will do

### 1. Device and sensor monitoring

The device is planned around an ESP32 and environmental sensors. The initial hardware design includes:

- **Dust sensor:** Sharp GP2Y series sensor for dust-related measurements.
- **Temperature and humidity:** DHT22.
- **Gas sensor:** MQ-series gas sensor. The current firmware notes refer to MQ-135; earlier hardware planning also mentioned MQ137. Confirm the actual fitted module before calibration or interpretation.

The ESP32 reads the sensors, performs the required processing, and makes readings available to the customer portal. BLE is the initial connection method for setup and live demonstration. A hybrid connectivity approach may be explored as the product matures.

### 2. Customer web portal

The portal is intended to provide:

- Customer registration and login.
- Device discovery and BLE connection from a supported browser.
- Live sensor readings and connection status.
- Device registration and account-wise device management.
- Historical readings and trend visualisation.
- Clear indication of missing, invalid, or unavailable sensor values.

Each customer's devices and readings must remain isolated from other customers' accounts.

### 3. Data storage and history

MongoDB is the primary application database. It is intended to store:

- User accounts and authentication-related data.
- Device records and ownership.
- Time-stamped sensor readings.
- Report and notification metadata as those features are added.

### 4. AI environmental assistant — planned

A future AI assistant is planned to help users understand readings in plain language. It may:

- Explain changes and unusual patterns in sensor readings.
- Give practical, context-aware suggestions for improving air quality.
- Answer questions about the device, readings, and environmental topics.
- Summarise trends without presenting unverified sensor outputs as certified measurements.

The planned language-model integration is through the **Sarvam API** (the project has discussed the Sarvam 105B model/API). The exact model, API contract, cost, and deployment approach must be confirmed during implementation.

### 5. Knowledge base and RAG — planned

A Retrieval-Augmented Generation (RAG) layer is planned so that AI answers can use a curated knowledge base rather than relying only on the model's general knowledge.

- **Pinecone:** planned vector database for embeddings and semantic retrieval.
- **MongoDB:** application data such as users, devices, readings, and report metadata.
- **RAG service:** retrieve relevant reference material and provide it as context to the AI assistant.

The knowledge base may include relevant environmental guidance, device documentation, and applicable standards. Regulatory or compliance claims must be grounded in authoritative, current sources and clearly distinguish measured values from estimates.

### 6. Reports and authority-facing features — planned

A later phase is expected to add:

- Daily or periodic PDF summaries.
- Configurable report recipients, including authorised stakeholders or authorities.
- Email delivery of generated reports.
- A dashboard for reviewing monitoring locations and historical data.
- AI-assisted explanations and recommendations attached to reports, with traceable supporting data.

Access to customer and location data must be permission-controlled. Report delivery and authority access should be designed with explicit customer/admin authorisation.

---

## System architecture

### High-level architecture

```text
┌──────────────────────────────────────┐
│       Dust Monitor Hardware          │
│ ESP32 + GP2Y + DHT22 + MQ-series     │
└──────────────────┬───────────────────┘
                   │ BLE GATT notifications
                   ▼
┌──────────────────────────────────────┐
│       Customer Web Application       │
│ React + Vite + Web Bluetooth         │
│ Device scan, live dashboard, history│
└──────────────────┬───────────────────┘
                   │ HTTPS / REST + JWT
                   ▼
┌──────────────────────────────────────┐
│          Node.js / Express API       │
│ Authentication, device ownership,   │
│ validation, ingestion, read APIs    │
└───────────────┬──────────────────────┘
                │
                ▼
┌──────────────────────────────────────┐
│                MongoDB               │
│ Users, devices, sensor readings     │
└──────────────────────────────────────┘

        Planned extension (future)
        ┌─────────────────────────────┐
        │ AI / RAG service            │
        │ Sarvam API + Pinecone       │
        │ Insights, Q&A, explanations │
        └──────────────┬──────────────┘
                       ▼
        ┌─────────────────────────────┐
        │ Reports and notifications   │
        │ PDF generation + email      │
        └─────────────────────────────┘
```

### Main data path

1. Sensors are sampled by the ESP32 firmware.
2. The ESP32 packages a reading into the defined BLE notification frame.
3. The customer opens the portal in a supported browser and connects to the device.
4. The frontend decodes and validates the BLE frame.
5. After authentication, the frontend sends the reading to the backend API.
6. The backend validates the payload and verifies that the device belongs to the signed-in user.
7. The reading is saved in MongoDB and can be requested later for history and analysis.

**Current prototype limitation:** the browser tab is the BLE data bridge. If the tab is closed or disconnected, browser-based collection stops. Continuous background monitoring requires a separate always-on gateway/desktop agent or another device-to-cloud transport and is not implied by the current browser implementation.

---

## Hardware

| Component | Planned role |
|---|---|
| ESP32 | Main microcontroller and BLE connectivity |
| Sharp GP2Y series | Dust sensing |
| DHT22 | Temperature and relative humidity |
| MQ-series gas sensor | Gas-sensitive analogue output; exact module to be confirmed |
| Power supply and enclosure | Stable operation and product packaging |

### Sensor measurement and calibration

Raw sensor readings are not automatically equivalent to certified PM2.5, PM10, or gas concentration measurements. Before presenting values as regulatory or health-grade measurements, the team must establish the exact sensor model, calibration procedure, units, operating conditions, and validation against an appropriate reference instrument.

---

## Software stack

| Layer | Technology | Responsibility |
|---|---|---|
| Firmware | ESP32 / PlatformIO / Arduino framework | Sensor sampling and BLE GATT service |
| Frontend | React, Vite, JavaScript | Customer portal and live dashboard |
| Device connection | Web Bluetooth API | Browser-to-ESP32 BLE connection |
| Backend | Node.js, Express | REST APIs, authentication, ingestion |
| Authentication | JWT, bcryptjs | Signed-in sessions and password hashing |
| Main database | MongoDB, Mongoose | Users, devices, readings |
| AI assistant (planned) | Sarvam API | Natural-language explanations and Q&A |
| Vector database (planned) | Pinecone | RAG embeddings and retrieval |
| Reports (planned) | PDF generation and email service | Scheduled summaries and delivery |

---

## Current implementation

The current repository prototype includes:

- React + Vite frontend.
- Customer sign-up and sign-in flow.
- Web Bluetooth device scan/connect flow for supported browsers.
- BLE frame decoding and CRC-8 validation.
- Node.js + Express backend.
- JWT-protected API routes.
- MongoDB models for users, devices, and readings.
- Device ownership checks before storing or returning customer data.
- Sensor reading ingestion and history endpoint.

The AI assistant, Pinecone RAG pipeline, compliance monitoring, scheduled PDF reports, email delivery, and production-grade always-on collection are future work.

## Repository layout

The repository is organised into separate firmware, frontend, and backend applications:

```text
dust-monitor-iot/
├── backend/
│   ├── src/
│   │   ├── config/          # Database configuration
│   │   ├── middleware/      # Authentication middleware
│   │   ├── models/          # User, device, reading models
│   │   └── server.js        # Express API entry point
│   ├── .env.example
│   └── package.json
├── frontend/
│   ├── src/
│   │   ├── components/      # Dashboard/device UI
│   │   └── dustmon-ble.js   # BLE connection and decoding
│   └── package.json
├── firmware/
│   ├── src/
│   │   ├── main.cpp
│   │   ├── ble_service.h
│   │   └── ble_service.cpp
│   └── platformio.ini
├── shared/
│   └── protocols/           # Shared protocol definitions (to be completed)
├── docker-compose.yml
└── README.md
```

The exact contents may evolve as modules are added.

---

## ESP32 BLE protocol

The current firmware and frontend use the following BLE contract. Keep the UUIDs and byte layout in sync whenever either side is changed.

| Item | Value |
|---|---|
| Advertised device name | `DustMon-0001` (use a unique identifier per physical unit) |
| Custom service UUID | `6d757374-0000-4d6f-6e00-000000000000` |
| Notify characteristic UUID | `6d757374-0001-4d6f-6e00-000000000001` |
| Frame size | 11 bytes |
| Byte order | Little-endian for multi-byte values |
| CRC | CRC-8, polynomial `0x07`, calculated over bytes 0–9 |
| Current publish cadence | One reading approximately every 5 seconds |

### 11-byte notification frame

| Byte(s) | Field | Type | Meaning |
|---|---|---|---|
| 0 | Magic | uint8 | `0xA5`; frame synchronisation marker |
| 1 | Sequence | uint8 | Wraps at 256; can help detect missing frames |
| 2–3 | Dust | uint16 | Current firmware range: 0–1500 |
| 4 | Gas | uint8 | 0–100; `0xFF` means no signal |
| 5–6 | Temperature × 100 | int16 | For example, 2740 means 27.40 °C; `-32768` means unavailable |
| 7–8 | Relative humidity × 100 | uint16 | For example, 5800 means 58.00 %RH; `0xFFFF` means unavailable |
| 9 | Flags | uint8 | Bit 0: baseline learning; bit 1: gas valid |
| 10 | CRC-8 | uint8 | Checksum over bytes 0–9 |

The current 11-byte frame fits within the default 20-byte BLE notification payload, so the browser does not need to reassemble fragments.

### Standard Environmental Sensing service

The firmware notes also describe the standard BLE Environmental Sensing service:

| Characteristic | UUID | Format |
|---|---|---|
| Temperature | `0x2A6E` | sint16, 0.01 °C |
| Humidity | `0x2A6F` | uint16, 0.01 %RH |

### Browser compatibility

Web Bluetooth requires a secure context:

- Supported development origin: `http://localhost:5173`.
- Deployed site: HTTPS is required.
- Use a supported desktop Chrome/Edge browser or supported Android Chrome.
- Safari, Firefox, and iOS browser support should not be assumed for this Web Bluetooth implementation.
- The user must grant Bluetooth permission and keep the page open while receiving readings.

---

## Data flow

### Authentication and ownership

- Passwords are hashed using bcryptjs; plain-text passwords must never be stored.
- The backend issues JWTs after successful registration/login.
- Protected routes require an `Authorization: Bearer <token>` header.
- A device must be registered to the signed-in account.
- The backend must verify device ownership before accepting readings or returning device history.

### Reading payload

The current backend ingestion endpoint validates the following fields:

| Field | Meaning | Validation in current API |
|---|---|---|
| `dustUgm3` | Dust reading | 0–1500 |
| `gasPct` | Gas sensor percentage | 0–100 |
| `tempC` | Temperature in °C | -40–85 |
| `rhPct` | Relative humidity | 0–100 |
| `seq` | BLE frame sequence | Integer, 0–255 |

These are prototype validation ranges. They do not certify the sensor's accuracy or measurement units.

---

## Local development setup

### Prerequisites

Install the following before starting:

- Node.js (LTS recommended) and npm.
- Git.
- Docker Desktop with Docker Compose, or a local MongoDB Community Server installation.
- Chrome or Edge for Web Bluetooth testing.
- PlatformIO (VS Code extension or PlatformIO CLI) for firmware builds.

### 1. Get the repository

```powershell
git clone https://github.com/divyaroy0909-droid/dust-monitor-iot.git
cd dust-monitor-iot
```

If you have already downloaded or cloned the repository, open PowerShell in that project folder.

### 2. Start MongoDB

From the repository root, check the available Compose services:

```powershell
docker compose config --services
```

If the Compose file lists a service named `mongodb`, start it:

```powershell
docker compose up -d mongodb
docker ps
```

Alternatively, start MongoDB Community Server locally and use the connection URI below.

### 3. Configure and start the backend

Open a new terminal:

```powershell
cd backend
Copy-Item .env.example .env
```

Edit `backend/.env` and set values appropriate for your machine:

```env
BACKEND_PORT=5000
MONGODB_URI=mongodb://localhost:27017/dust_monitor
JWT_SECRET=replace_with_a_long_random_secret_at_least_32_characters
FRONTEND_ORIGIN=http://localhost:5173
```

Keep `.env` private. Do not commit real secrets, credentials, or production database URIs.

Install dependencies and run the API:

```powershell
npm install
npm run dev
```

Health check:

- Open http://localhost:5000/api/health
- Confirm the API responds and the database status is connected.

### 4. Configure and start the frontend

Open another terminal:

```powershell
cd frontend
npm install
npm run dev
```

Open the Vite URL shown in the terminal, normally:

http://localhost:5173

Create a test account and sign in.

### 5. Build and test ESP32 firmware

Connect the ESP32 to USB and check the selected board and serial port in PlatformIO. From the firmware directory:

```powershell
cd firmware
pio run
pio run -t upload
pio device monitor
```

Use the correct PlatformIO environment and serial port for your specific ESP32 board. Do not flash until the firmware compiles successfully and the BLE service implementation is consistent.

### 6. Test BLE independently

Before debugging the web application, verify that the device advertises and sends notifications:

1. Power the ESP32.
2. Scan for the device name, such as `DustMon-0001`, using a BLE inspection app.
3. Connect to the custom service UUID listed above.
4. Subscribe to the characteristic ending in `0001`.
5. Confirm an 11-byte notification arrives approximately every five seconds.
6. Verify the magic byte and CRC before testing end-to-end ingestion.

### 7. Test the complete application

1. Keep MongoDB, backend, and frontend running.
2. Open the portal in Chrome or Edge.
3. Sign in to a test account.
4. Scan for and connect to the ESP32.
5. Confirm live readings appear.
6. Confirm readings are stored and returned by the history endpoint.
7. Test with a second account and verify that it cannot access the first account's devices or readings.

---

## API overview

All protected endpoints require a valid JWT bearer token.

| Method | Endpoint | Purpose |
|---|---|---|
| POST | `/api/auth/register` | Create a customer account |
| POST | `/api/auth/login` | Sign in |
| GET | `/api/auth/me` | Get the authenticated user |
| GET | `/api/devices` | List devices belonging to the user |
| POST | `/api/devices/register` | Register a device to the user |
| POST | `/api/ingest` | Submit a sensor reading |
| GET | `/api/readings?limit=50` | Retrieve the user's readings |

Health endpoint:

- `GET /api/health` — API and database status.

For exact request and response schemas, refer to the backend route implementation. Keep frontend and backend validation aligned when the API changes.

---

## Development roadmap

The following roadmap describes the intended project direction. Items are not considered complete until implemented, tested, and documented.

### Phase 1 — Embedded hardware and BLE

- [ ] Finalise the exact sensor modules and wiring.
- [ ] Stabilise ESP32 sensor sampling and filtering.
- [ ] Confirm BLE service, characteristic, frame layout, and CRC.
- [ ] Give every physical device a unique identity.
- [ ] Validate readings against suitable reference instruments.

### Phase 2 — Customer portal and backend

- [x] Initial React/Vite frontend and Express backend structure.
- [x] Basic authentication and JWT-protected API.
- [x] MongoDB user, device, and reading models.
- [x] Initial BLE frame decoder and reading ingestion flow.
- [ ] Complete end-to-end hardware/browser testing.
- [ ] Improve device onboarding, reconnection, and error handling.
- [ ] Add historical charts, filters, and device status.
- [ ] Add password reset and account-management flows.

### Phase 3 — Reliable data collection and deployment

- [ ] Decide and implement the production connectivity architecture (BLE gateway, Wi-Fi, or hybrid).
- [ ] Add secure device provisioning and device-level authentication.
- [ ] Add robust offline buffering, retry, and duplicate-reading handling.
- [ ] Deploy backend and frontend with HTTPS.
- [ ] Add monitoring, backups, logging, and operational alerts.
- [ ] Perform security and multi-customer isolation testing.

### Phase 4 — AI assistant and RAG

- [ ] Curate trusted environmental and product documentation.
- [ ] Build document ingestion and chunking pipeline.
- [ ] Generate embeddings and store/search them with Pinecone.
- [ ] Connect the RAG service to the Sarvam API.
- [ ] Add a user-facing chatbot grounded in account data and retrieved references.
- [ ] Evaluate answer quality, citations, safety, and hallucination handling.

### Phase 5 — Compliance insights and reports

- [ ] Define supported standards, locations, and applicable thresholds using authoritative sources.
- [ ] Build trend and threshold analysis.
- [ ] Generate daily/periodic PDF reports.
- [ ] Add configurable email recipients and delivery.
- [ ] Build authorised stakeholder/authority reporting views.
- [ ] Add audit logs, consent, access controls, and report history.

### Phase 6 — Product readiness

- [ ] Finalise enclosure, power, thermal, and field reliability.
- [ ] Establish calibration and quality-control procedures.
- [ ] Test multiple devices and simultaneous customers.
- [ ] Document installation, maintenance, and troubleshooting.
- [ ] Review privacy, security, and applicable regulatory requirements before commercial release.

---

## Important engineering notes

1. **BLE and browser support:** Web Bluetooth is permission-based and browser-dependent. Use localhost during development and HTTPS in deployment.
2. **Browser lifecycle:** The current browser-based implementation is not an always-on background monitoring service. A persistent gateway or direct network connectivity is needed for reliable continuous collection.
3. **Sensor calibration:** Do not describe prototype sensor outputs as certified PM2.5/PM10 or ppm values without calibration and validation.
4. **MQ sensor identity:** Confirm whether the assembled hardware uses MQ-135 or MQ137. They are not interchangeable calibration profiles.
5. **Secrets:** Keep JWT secrets, database credentials, and AI API keys in environment variables. Never commit them.
6. **Customer data isolation:** Every device and reading query must be scoped to the authenticated user or an explicitly authorised administrator.
7. **AI and compliance:** AI-generated advice must not be presented as official regulatory certification. Compliance logic should use verified standards, traceable calculations, and appropriate human review.
8. **Protocol changes:** If the BLE frame changes, update firmware, frontend decoder, and shared protocol documentation together.

## Contributing

Contributions are welcome from the embedded, frontend, backend, and AI/RAG workstreams.

- Keep firmware and frontend BLE protocol definitions in sync.
- Describe API changes and update this README when endpoints or payloads change.
- Test authentication and account-level data isolation when changing backend routes.
- Do not commit `.env` files, API keys, passwords, or customer data.
- Use focused commits and include reproduction steps for bug fixes.

---

## Project repository

[GitHub — dust-monitor-iot](https://github.com/divyaroy0909-droid/dust-monitor-iot)

**Dust Monitor: sensing the environment, understanding the data, and turning measurements into actionable insight.**
