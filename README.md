# Dust Monitor — customer portal prototype

A first end-to-end prototype: customers register/sign in, connect a DustMon ESP32 over Bluetooth Low Energy (BLE), view live sensor readings, and save readings in MongoDB.

## Current scope
- React + Vite customer sign-up/sign-in.
- Web Bluetooth BLE scan/connect (Chrome/Edge; localhost or HTTPS).
- Binary 11-byte frame decoding with CRC-8 validation.
- Node/Express API with JWT authentication.
- MongoDB users, customer-owned devices and readings.
- Per-account device/readings access isolation.

AI, RAG, Sarvam, Pinecone, compliance advice and PDF reports are intentionally not included yet.

## Run locally

### 1. Start MongoDB
From repository root:
```powershell
docker compose up -d mongodb
```
Or run MongoDB Community locally.

### 2. Backend
```powershell
cd backend
Copy-Item .env.example .env
```
Edit `backend/.env` and set a long random `JWT_SECRET`, then:
```powershell
npm install
npm run dev
```
Backend: http://localhost:5000/api/health

### 3. Frontend (new terminal)
```powershell
cd frontend
npm install
npm run dev
```
Open http://localhost:5173

## ESP32 BLE protocol
The firmware advertises a BLE GATT service named `DustMon-0001`.
- Service UUID: `6d757374-0000-4d6f-6e00-000000000000`
- Notify characteristic UUID: `6d757374-0001-4d6f-6e00-000000000001`
- Frame size: 11 bytes; little-endian fields; CRC-8 polynomial 0x07.
- Publish cadence in current firmware: one reading per 5 seconds.

The new `firmware/src/ble_service.h` implements the interface already called by `firmware/src/main.cpp`.

## Data flow
ESP32 BLE -> browser Web Bluetooth -> frame decoder -> authenticated Express API -> MongoDB.
The browser sends readings only after a customer has signed in. The backend verifies device ownership before storing readings. Passwords are hashed with bcrypt; JWT secret stays in backend environment variables.

## Browser and hardware notes
- Web Bluetooth requires Chrome/Edge on desktop or supported Android Chrome, and a secure context (localhost is allowed; deployed site must use HTTPS).
- Firefox, Safari and iOS browser support is not available for this approach.
- ESP32 must be powered and advertising. Close other apps already connected to the BLE peripheral.
- This browser-tab prototype stops receiving data when the tab closes. It is not a background monitoring agent.
- Check your ESP32 Arduino core supports the classic `BLEDevice.h` API used by this header. If your core is configured for NimBLE only, adapt the BLE service implementation.
- Existing firmware comments identify the gas module as MQ-135. Confirm the actual fitted module (earlier product planning mentioned MQ137) before interpreting gas values.
- Dust and gas values are prototype sensor outputs, not certified PM2.5/PM10 or ppm measurements.

## API
- `POST /api/auth/register`, `POST /api/auth/login`, `GET /api/auth/me`
- `GET /api/devices`, `POST /api/devices/register`
- `POST /api/ingest`, `GET /api/readings?limit=50`

All device and reading endpoints require a Bearer token.

## Next steps
1. Build and flash firmware; test BLE advertisement and notifications.
2. Register a test account and connect the ESP32 in Chrome/Edge.
3. Confirm readings in MongoDB and verify two accounts cannot see each other's devices.
4. Add password reset, production rate limiting, deployment HTTPS and stronger device provisioning before commercial release.
