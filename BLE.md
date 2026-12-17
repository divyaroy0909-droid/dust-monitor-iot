# Step 2 — the device goes on Bluetooth

Your sketch keeps doing exactly what it does now: reads the sensors, prints the three-line block every 5 seconds. The only change is that each block is **also** pushed out as one 11-byte Bluetooth notification.

Three lines were added to `main.cpp`:

```cpp
#include "ble_service.h"          // line 42
bleBegin(BLE_NAME);               // in setup(), after selfTest()
blePublish(ugAvg, gasPct, tC, rh, warm);   // at the end of the 5-second block
```

`BLE_NAME` is `"DustMon-0001"`. **Give every unit its own number** — that is how the portal tells two devices apart.

Nothing was added to `platformio.ini`: the BLE stack ships inside the ESP32 Arduino core, so there is no library to install and no version to get wrong.

---

## Files

```
firmware/src/main.cpp          your sketch + the 3 lines above
firmware/src/ble_service.cpp   the Bluetooth service
firmware/src/ble_service.h     the three functions you can call
```

---

## What the portal sees

| Item | Value |
|---|---|
| Device name | `DustMon-0001` (change per unit) |
| Service UUID | `6d757374-0000-4d6f-6e00-000000000000` |
| Frame characteristic | `6d757374-0001-4d6f-6e00-000000000001` (read + notify) |
| Standard service | `0x181A` Environmental Sensing |
| &nbsp;&nbsp;Temperature | `0x2A6E`, sint16, 0.01 °C |
| &nbsp;&nbsp;Humidity | `0x2A6F`, uint16, 0.01 %RH |

### The frame — 11 bytes, little-endian, one notification

| Byte | Field | Type | Meaning |
|---|---|---|---|
| 0 | magic | `0xA5` | lets the portal resync after a dropped frame |
| 1 | seq | uint8 | wraps at 256; use it to spot gaps |
| 2–3 | dust_ugm3 | uint16 | 0–1500 |
| 4 | gas_pct | uint8 | 0–100, **0xFF = no signal** |
| 5–6 | temp_c_x100 | int16 | 2740 = 27.40 °C, **-32768 = no reading** |
| 7–8 | rh_x100 | uint16 | 5800 = 58.00 %, **0xFFFF = no reading** |
| 9 | flags | uint8 | bit0 = still learning baseline, bit1 = gas valid |
| 10 | crc8 | uint8 | over bytes 0–9, polynomial 0x07 |

11 bytes fits inside the 20-byte default BLE payload, so there is no chunking and no reassembly in the browser. JSON appears again at the HTTP boundary, where nothing is size-limited.

---

## Test it before touching any web code

1. Flash: `cd firmware && pio run -t upload`
2. Install **nRF Connect** (Android) or **LightBlue** (iOS) on a phone.
3. Scan — `DustMon-0001` should appear within a few seconds.
4. Connect, open service `6d757374-...`, tap the characteristic ending `0001`, press the three-arrow **subscribe** icon.
5. A new 11-byte value arrives every 5 seconds.

You can also read temperature and humidity straight from the standard service — any BLE app decodes those, no code of yours needed.

**Serial monitor** shows `[ble] advertising as DustMon-0001` at boot and `[ble] connected` / `[ble] disconnected - advertising again` as clients come and go.

---

## For your web dev friend

The browser side, in five steps:

```js
const device = await navigator.bluetooth.requestDevice({
  filters: [{ namePrefix: 'DustMon' }],
  optionalServices: ['6d757374-0000-4d6f-6e00-000000000000']
});

const server = await device.gatt.connect();
const service = await server.getPrimaryService('6d757374-0000-4d6f-6e00-000000000000');
const ch = await service.getCharacteristic('6d757374-0001-4d6f-6e00-000000000001');

await ch.startNotifications();
ch.addEventListener('characteristicvaluechanged', (e) => {
  const v = e.target.value;              // DataView, 11 bytes
  if (v.getUint8(0) !== 0xA5) return;    // resync

  const dust   = v.getUint16(2, true);
  const gasRaw = v.getUint8(4);
  const temp   = v.getInt16(5, true) / 100;
  const rh     = v.getUint16(7, true) / 100;
  const flags  = v.getUint8(9);

  const gas = gasRaw === 0xFF ? null : gasRaw;
  const warming = (flags & 0x01) !== 0;
  // POST this to /api/ingest
});
```

Three things he must know:

- **HTTPS or `localhost`.** Web Bluetooth does not exist on a plain `http://` page.
- **Chrome and Edge on desktop, Chrome on Android.** No Safari, no Firefox, no iOS.
- **The tab must stay open.** The browser is the pipe. Close it and the stream stops — this is fine for setup and demos, not for 24/7 monitoring.

---

## Not in this step

- WiFi — the device is Bluetooth-only for now
- a write characteristic for changing the interval (that is step 2b, when you actually need it)
- storing anything — the portal is still the only place a reading goes
