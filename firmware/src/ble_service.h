#pragma once
#include <Arduino.h>
#include <BLEDevice.h>
#include <BLEServer.h>
#include <BLEUtils.h>
#include <BLE2902.h>

// BLE GATT protocol consumed by frontend/src/lib/dustmon-ble.js.
// Frame: A5, seq, dustLE16, gasPct, tempCentiLE16, humidityCentiLE16, flags, CRC8.
static BLECharacteristic *dustFrameCharacteristic = nullptr;
static uint8_t dustFrameSequence = 0;
static uint8_t dustCrc8(const uint8_t *data, size_t length) {
  uint8_t crc = 0;
  for (size_t i = 0; i < length; ++i) {
    crc ^= data[i];
    for (int bit = 0; bit < 8; ++bit)
      crc = (crc & 0x80) ? (uint8_t)((crc << 1) ^ 0x07) : (uint8_t)(crc << 1);
  }
  return crc;
}
inline void bleBegin(const char *deviceName) {
  BLEDevice::init(deviceName);
  BLEServer *server = BLEDevice::createServer();
  BLEService *service = server->createService("6d757374-0000-4d6f-6e00-000000000000");
  dustFrameCharacteristic = service->createCharacteristic(
    "6d757374-0001-4d6f-6e00-000000000001",
    BLECharacteristic::PROPERTY_READ | BLECharacteristic::PROPERTY_NOTIFY
  );
  dustFrameCharacteristic->addDescriptor(new BLE2902());
  service->start();
  BLEAdvertising *advertising = BLEDevice::getAdvertising();
  advertising->addServiceUUID(service->getUUID());
  advertising->setScanResponse(true);
  BLEDevice::startAdvertising();
}
inline void blePublish(float dustUgm3, float gasPct, float tempC, float rhPct, bool warmingUp) {
  if (!dustFrameCharacteristic) return;
  uint8_t frame[11] = {0};
  frame[0] = 0xA5;
  frame[1] = dustFrameSequence++;
  uint16_t dust = (uint16_t)constrain((int)lroundf(dustUgm3), 0, 1500);
  frame[2] = dust & 0xff; frame[3] = dust >> 8;
  frame[4] = (gasPct < 0 || !isfinite(gasPct)) ? 0xff : (uint8_t)constrain((int)lroundf(gasPct), 0, 100);
  int16_t temp = (!isfinite(tempC)) ? (int16_t)-32768 : (int16_t)constrain((int)lroundf(tempC * 100.0f), -32767, 32767);
  frame[5] = (uint8_t)(temp & 0xff); frame[6] = (uint8_t)(((uint16_t)temp) >> 8);
  uint16_t humidity = (!isfinite(rhPct)) ? 0xffff : (uint16_t)constrain((int)lroundf(rhPct * 100.0f), 0, 10000);
  frame[7] = humidity & 0xff; frame[8] = humidity >> 8;
  frame[9] = (warmingUp ? 0x01 : 0x00) | ((gasPct >= 0 && isfinite(gasPct)) ? 0x02 : 0x00);
  frame[10] = dustCrc8(frame, 10);
  dustFrameCharacteristic->setValue(frame, sizeof(frame));
  dustFrameCharacteristic->notify();
}
