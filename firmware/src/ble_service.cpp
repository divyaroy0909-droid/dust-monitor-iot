#include "ble_service.h"

#include <BLEDevice.h>
#include <BLEServer.h>
#include <BLEUtils.h>
#include <BLE2902.h>
#include <cstring>

// ---- UUIDs (must match the web portal) ------------------------------
static const char *SERVICE_UUID = "6d757374-0000-4d6f-6e00-000000000000";
static const char *FRAME_UUID   = "6d757374-0001-4d6f-6e00-000000000001";

static BLEServer         *sServer    = nullptr;
static BLECharacteristic *sFrame     = nullptr;
static BLECharacteristic *sTemp      = nullptr;
static BLECharacteristic *sHum       = nullptr;
static volatile bool      sConnected = false;
static uint8_t            sSeq       = 0;
static char               sName[26]  = "DustMon-0000";

// ---- connection events ----------------------------------------------
class ServerCallbacks : public BLEServerCallbacks {
  void onConnect(BLEServer *server) override {
    sConnected = true;
    Serial.println("[ble] connected");
  }

  void onDisconnect(BLEServer *server) override {
    sConnected = false;
    Serial.println("[ble] disconnected - advertising again");
    server->startAdvertising();          // so the portal can reconnect
  }
};

// ---- crc8, polynomial 0x07 ------------------------------------------
static uint8_t crc8(const uint8_t *data, size_t len) {
  uint8_t crc = 0x00;
  for (size_t i = 0; i < len; i++) {
    crc ^= data[i];
    for (int bit = 0; bit < 8; bit++) {
      crc = (crc & 0x80) ? (uint8_t)((crc << 1) ^ 0x07) : (uint8_t)(crc << 1);
    }
  }
  return crc;
}

// ---- little-endian writers ------------------------------------------
static void put16(uint8_t *dst, uint16_t v) {
  dst[0] = (uint8_t)(v & 0xFF);
  dst[1] = (uint8_t)((v >> 8) & 0xFF);
}

// =====================================================================
void bleBegin(const char *deviceName) {
  if (deviceName && deviceName[0]) {
    strncpy(sName, deviceName, sizeof(sName) - 1);
    sName[sizeof(sName) - 1] = '\0';
  }

  BLEDevice::init(sName);

  sServer = BLEDevice::createServer();
  sServer->setCallbacks(new ServerCallbacks());

  // ---- our service: the dust + gas frame ----
  BLEService *svc = sServer->createService(SERVICE_UUID);

  sFrame = svc->createCharacteristic(
      FRAME_UUID,
      BLECharacteristic::PROPERTY_READ | BLECharacteristic::PROPERTY_NOTIFY);
  sFrame->addDescriptor(new BLE2902());       // lets the client enable notifications

  svc->start();

  // ---- standard Environmental Sensing, so any BLE app shows the values ----
  BLEService *ess = sServer->createService(BLEUUID((uint16_t)0x181A));

  sTemp = ess->createCharacteristic(
      BLEUUID((uint16_t)0x2A6E),              // temperature, 0.01 C
      BLECharacteristic::PROPERTY_READ | BLECharacteristic::PROPERTY_NOTIFY);
  sTemp->addDescriptor(new BLE2902());

  sHum = ess->createCharacteristic(
      BLEUUID((uint16_t)0x2A6F),              // humidity, 0.01 %RH
      BLECharacteristic::PROPERTY_READ | BLECharacteristic::PROPERTY_NOTIFY);
  sHum->addDescriptor(new BLE2902());

  ess->start();

  // ---- advertise ----
  BLEAdvertising *adv = BLEDevice::getAdvertising();
  adv->addServiceUUID(SERVICE_UUID);
  adv->setScanResponse(true);
  adv->setMinPreferred(0x06);                 // helps some Android stacks
  adv->setMinPreferred(0x12);
  BLEDevice::startAdvertising();

  Serial.printf("[ble] advertising as %s\n", sName);
}

bool bleConnected() {
  return sConnected;
}

// =====================================================================
void blePublish(float dustUgm3, float gasPct, float tempC, float rhPct, bool warmingUp) {
  if (!sConnected) return;                    // nobody listening, nothing to send

  uint16_t dust = (uint16_t)constrain(lroundf(dustUgm3), 0L, 1500L);
  uint8_t  gas  = (gasPct < 0.0f) ? 0xFF : (uint8_t)constrain(lroundf(gasPct), 0L, 100L);
  int16_t  temp = isnan(tempC) ? (int16_t)-32768 : (int16_t)lroundf(tempC * 100.0f);
  uint16_t rh   = isnan(rhPct) ? (uint16_t)0xFFFF
                               : (uint16_t)constrain(lroundf(rhPct * 100.0f), 0L, 10000L);

  uint8_t frame[11];
  frame[0] = 0xA5;
  frame[1] = sSeq++;
  put16(&frame[2], dust);
  frame[4] = gas;
  put16(&frame[5], (uint16_t)temp);
  put16(&frame[7], rh);
  frame[9] = (uint8_t)((warmingUp ? 0x01 : 0x00) | ((gasPct < 0.0f) ? 0x00 : 0x02));
  frame[10] = crc8(frame, 10);

  sFrame->setValue(frame, sizeof frame);
  sFrame->notify();

  // the two standard characteristics, so nRF Connect / LightBlue show real values
  uint8_t t[2];
  put16(t, (uint16_t)temp);
  sTemp->setValue(t, sizeof t);
  sTemp->notify();

  uint8_t h[2];
  put16(h, rh);
  sHum->setValue(h, sizeof h);
  sHum->notify();
}
