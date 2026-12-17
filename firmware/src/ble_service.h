#pragma once
#include <Arduino.h>

// =====================================================================
//  Bluetooth LE service for the Dust + Gas Monitor.
//
//  The portal connects to this, subscribes to one characteristic, and
//  gets an 11-byte frame every time the sketch prints a block.
//  Frame layout: see BLE.md (or frame note at the bottom of this file).
//
//  Uses the BLE stack that ships inside the ESP32 Arduino core, so
//  there is nothing to add to platformio.ini.
// =====================================================================

// Advertise as "DustMon-<4 digits>". Change the number per unit.
void bleBegin(const char *deviceName);

// True while a browser or phone is connected.
bool bleConnected();

// Send one reading. Call it exactly where the sketch prints its block.
//   dustUgm3  0..1500
//   gasPct    0..100, or -1 when the gas sensor gives no signal
//   tempC     may be NAN if the DHT has never read
//   rhPct     may be NAN
//   warmingUp true while the dust baseline is still filling
void blePublish(float dustUgm3, float gasPct, float tempC, float rhPct, bool warmingUp);

// ---------------------------------------------------------------------
//  Frame: 11 bytes, little-endian, one BLE notification
//    [0]      0xA5 magic, lets the portal resync after a dropped frame
//    [1]      seq, wraps at 256
//    [2..3]   dust_ugm3   uint16
//    [4]      gas_pct     uint8, 0xFF = no signal
//    [5..6]   temp_c_x100 int16, -32768 = no reading
//    [7..8]   rh_x100     uint16, 0xFFFF = no reading
//    [9]      flags       bit0 warming up, bit1 gas valid
//    [10]     crc8 over bytes 0..9, polynomial 0x07
// ---------------------------------------------------------------------
