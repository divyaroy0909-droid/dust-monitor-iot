/*
 * ============================================================================
 *  DUST + GAS MONITOR
 *  GP2Y1010AU0F (dust) + MQ-135 (harmful gas presence) + DHT22 (temp/humidity)
 *
 *  Output is only three things:
 *     dust concentration  0 - 1500 ug/m3, tagged GOOD / MODERATE / HIGH / SEVERE
 *     gas presence        in percent above baseline, tagged CLEAN / LITTLE /
 *                         DETECTED / SEVERE
 *     temperature and humidity, plain
 *
 *  No AQI. No PM2.5 label. No CPCB sub-index. No pollutant categories.
 *
 *  WIRING
 *    dust blue   pin1 V-LED   -> VIN (5V) via 140-150 ohm
 *    dust green  pin2 LED-GND -> GND
 *    dust white  pin3 LED     -> GPIO 25
 *    dust yellow pin4 S-GND   -> GND
 *    dust black  pin5 Vo      -> GPIO 34
 *    dust red    pin6 Vcc     -> VIN (5V)
 *    220 uF across VIN and GND
 *
 *    MQ-135  VCC -> VIN (5V) | GND -> GND | A0 -> divider -> GPIO 35
 *    DHT22   + -> 3V3 | S -> GPIO 4 (+10k pull-up if bare sensor) | - -> GND
 *
 *  LIBRARIES: DHT sensor library (Adafruit) + Adafruit Unified Sensor
 *
 *  TWO THINGS TO KNOW ABOUT THE NUMBERS
 *   1. Dust is measured above this sensor's own clean-air baseline, learned
 *      from the last 5 minutes. It answers "is it getting dustier", not
 *      "what is the absolute dust load". A permanently dusty room bakes its
 *      dust into the baseline and reads low.
 *   2. Gas is a percentage, not ppm. The MQ-135 cannot honestly produce ppm.
 *   3. The display scale is 0-1500 ug/m3, but the sensor cannot reach it: with
 *      the Sharp curve and a 3.1 V ADC ceiling the real maximum is about
 *      500 ug/m3. That is why the tag bands sit at 100 / 250 / 400.
 * ============================================================================
 */

#include <Arduino.h>
#include "DHT.h"
#include "ble_service.h"

// ------------------------------------------------------------------- pins ---
const int DUST_LED   = 25;
const int DUST_VO    = 34;
const int MQ_PIN     = 35;
const int DHT_PIN    = 4;
const int STATUS_LED = 2;

// Bluetooth name. Give every unit its own number.
const char *BLE_NAME = "DustMon-0001";

// -------------------------------------------------------------- dust setup ---
const int   DUST_SAMPLES = 100;     // pulses per reading, ~1 s
const int   BASE_SIZE    = 300;     // baseline window, ~5 minutes
const float UG_PER_V     = 200.0;   // Sharp nominal: 0.5 V per 100 ug/m3
const float DUST_EMA     = 0.25;    // smoothing factor
const float DUST_MAX     = 1500.0;  // display scale: 0 - 1500 ug/m3

// dust tags, in ug/m3. These sit inside 0-500 on purpose: the Sharp curve
// plus the ADC's 3.1 V ceiling means this sensor tops out near 500 ug/m3, so
// bands at 800 would never fire. Raise them if you recalibrate UG_PER_V.
const float DUST_GOOD     = 100.0;
const float DUST_MODERATE = 250.0;
const float DUST_HIGH     = 400.0;

// --------------------------------------------------------------- gas setup ---
const bool  USE_GAS    = true;
const float MQ_VCC     = 5.0;       // heater supply
const float MQ_RL      = 10.0;      // load resistor on the module, kOhm
const float MQ_DIV     = 2.6;       // 2.6 = divider | 1.0 = A0 straight to pin
const bool  MQ_AUTO_R0 = true;      // learn R0 from the cleanest air seen
const float MQ_R0      = 35.0;      // used only when MQ_AUTO_R0 = false

// gas tags, in percent
const float GAS_LITTLE   = 5.0;
const float GAS_DETECTED = 20.0;
const float GAS_SEVERE   = 50.0;

// ------------------------------------------------------------------ output ---
const int  AVG_SECONDS = 5;         // one printed block every 5 s
const int  WARMUP_SEC  = 60;        // baseline learning time
const bool CSV_MODE    = false;     // true = one machine-readable line

// ------------------------------------------------------------------ state ---
DHT dht(DHT_PIN, DHT22);

float baseWin[BASE_SIZE];
int   baseIdx = 0, baseCount = 0;

float rsWin[BASE_SIZE];
int   rsIdx = 0, rsCount = 0;

float pmEma = 0;
bool  pmInit = false;

float winSum = 0;
int   winCount = 0;
unsigned long winStart = 0;

float tC = NAN, rh = NAN;
unsigned long lastDht = 0, startMs = 0;

// --------------------------------------------------------------- dust read ---
float readDustVo() {
  float sum = 0;
  for (int i = 0; i < DUST_SAMPLES; i++) {
    digitalWrite(DUST_LED, LOW);         // LED on
    delayMicroseconds(280);              // datasheet settle time
    sum += analogReadMilliVolts(DUST_VO) / 1000.0;
    delayMicroseconds(40);
    digitalWrite(DUST_LED, HIGH);        // LED off
    delayMicroseconds(9480);             // rest of the 10 ms cycle
  }
  return sum / DUST_SAMPLES;
}

float baselineMin() {
  float m = baseWin[0];
  for (int i = 1; i < baseCount; i++) if (baseWin[i] < m) m = baseWin[i];
  return m;
}

float rsMax() {
  float m = rsWin[0];
  for (int i = 1; i < rsCount; i++) if (rsWin[i] > m) m = rsWin[i];
  return m;
}

// ---------------------------------------------------------------- gas read ---
// percent above baseline, 0 = cleanest air seen; -1 = no signal
float readGasPercent(float &rsOut) {
  float vOut = (analogReadMilliVolts(MQ_PIN) / 1000.0) * MQ_DIV;
  rsOut = 0;
  if (vOut <= 0.02 || vOut >= MQ_VCC) return -1;

  float rs = MQ_RL * (MQ_VCC - vOut) / vOut;   // kOhm
  rsOut = rs;

  float r0 = MQ_AUTO_R0 ? (rsCount ? rsMax() : rs) : MQ_R0;
  if (r0 <= 0) return -1;

  float pct = (1.0 - rs / r0) * 100.0;
  if (pct < 0)   pct = 0;
  if (pct > 100) pct = 100;
  return pct;
}

// ------------------------------------------------------------------ tags ---
const char *dustTag(float ug) {
  if (ug < DUST_GOOD)     return "GOOD";
  if (ug < DUST_MODERATE) return "MODERATE";
  if (ug < DUST_HIGH)     return "HIGH";
  return "SEVERE";
}

const char *dustQuote(float ug) {
  if (ug < DUST_GOOD)     return "Air is clear.";
  if (ug < DUST_MODERATE) return "Some dust in the air.";
  if (ug < DUST_HIGH)     return "Dusty - open a window or mask up.";
  return "Heavy dust - avoid staying here.";
}

const char *gasTag(float pct) {
  if (pct < 0)             return "n/a";
  if (pct < GAS_LITTLE)    return "CLEAN";
  if (pct < GAS_DETECTED)  return "LITTLE";
  if (pct < GAS_SEVERE)    return "DETECTED";
  return "SEVERE";
}

const char *gasQuote(float pct) {
  if (pct < 0)             return "Gas sensor not connected.";
  if (pct < GAS_LITTLE)    return "No gas detected.";
  if (pct < GAS_DETECTED)  return "Faint gas smell.";
  if (pct < GAS_SEVERE)    return "Gas present - open the windows.";
  return "Strong gas - leave the area.";
}

// -------------------------------------------------------------- self test ---
void selfTest() {
  Serial.println("--- sensor check ---");

  float vo = readDustVo();
  bool dustOk = (vo > 0.05 && vo < 3.20);
  Serial.printf("dust   : Vo=%.3f V          %s\n", vo, dustOk ? "OK" : "CHECK WIRING");

  float rs = 0;
  float g = USE_GAS ? readGasPercent(rs) : -1;
  Serial.printf("MQ-135 : Rs=%.1f kOhm      %s\n", rs,
                (g >= 0) ? "OK" : "NO SIGNAL (5V? A0 on GPIO 35?)");

  dht.readTemperature();
  delay(500);
  float t = dht.readTemperature();
  float h = dht.readHumidity();
  bool dhtOk = !isnan(t) && !isnan(h);
  if (dhtOk) Serial.printf("DHT22  : %.1f C  %.0f %%     OK\n", t, h);
  else       Serial.println("DHT22  : no reading        CHECK (3V3? pull-up on data?)");

  Serial.println("--------------------");
  Serial.println();
}

// ------------------------------------------------------------------ setup ---
void setup() {
  Serial.begin(115200);
  delay(300);

  pinMode(DUST_LED, OUTPUT);
  digitalWrite(DUST_LED, HIGH);
  pinMode(STATUS_LED, OUTPUT);
  digitalWrite(STATUS_LED, LOW);

  analogReadResolution(12);
  analogSetPinAttenuation(DUST_VO, ADC_11db);
  analogSetPinAttenuation(MQ_PIN, ADC_11db);

  dht.begin();

  Serial.println();
  Serial.println("=== Dust + Gas Monitor ===");
  selfTest();

  bleBegin(BLE_NAME);

  if (CSV_MODE)
    Serial.println("t_s,dust_ugm3,dust_tag,gas_pct,gas_tag,temp_c,rh_pct");

  startMs = winStart = millis();
}

// ------------------------------------------------------------------- loop ---
void loop() {
  // ---------- dust ----------
  float vo = readDustVo();

  baseWin[baseIdx] = vo;
  baseIdx = (baseIdx + 1) % BASE_SIZE;
  if (baseCount < BASE_SIZE) baseCount++;

  float baseline = baselineMin();

  float ug = (vo - baseline) * UG_PER_V;
  if (ug < 0) ug = 0;
  if (ug > DUST_MAX) ug = DUST_MAX;

  if (!pmInit) { pmEma = ug; pmInit = true; }
  pmEma = DUST_EMA * ug + (1.0 - DUST_EMA) * pmEma;

  // ---------- gas ----------
  float rs = 0;
  float gasPct = -1;

  if (USE_GAS) {
    gasPct = readGasPercent(rs);
    if (rs > 0) {
      rsWin[rsIdx] = rs;
      rsIdx = (rsIdx + 1) % BASE_SIZE;
      if (rsCount < BASE_SIZE) rsCount++;
    }
  }

  // ---------- dht ----------
  if (millis() - lastDht >= 2000UL) {
    lastDht = millis();
    float t = dht.readTemperature();
    float h = dht.readHumidity();
    if (!isnan(t) && !isnan(h)) { tC = t; rh = h; }
  }

  // ---------- averaging ----------
  winSum += pmEma;
  winCount++;

  if (millis() - winStart >= (unsigned long)AVG_SECONDS * 1000UL) {
    float ugAvg = winSum / winCount;
    winSum = 0;
    winCount = 0;
    winStart = millis();

    bool warm = (millis() - startMs) < (unsigned long)WARMUP_SEC * 1000UL;

    digitalWrite(STATUS_LED, (ugAvg >= DUST_HIGH) ? ((millis() / 300) % 2) : LOW);

    if (CSV_MODE) {
      Serial.printf("%lu,%.0f,%s,%.0f,%s,%.1f,%.0f\n",
                    (millis() - startMs) / 1000UL,
                    ugAvg, dustTag(ugAvg),
                    (gasPct < 0 ? 0.0 : gasPct), gasTag(gasPct),
                    tC, rh);
    } else {
      Serial.printf("DUST  %4.0f ug/m3   %-9s %s\n",
                    ugAvg, dustTag(ugAvg), dustQuote(ugAvg));

      if (gasPct >= 0)
        Serial.printf("GAS   %4.0f%%        %-9s %s\n",
                      gasPct, gasTag(gasPct), gasQuote(gasPct));
      else
        Serial.println("GAS     n/a        n/a       Gas sensor not connected.");

      Serial.printf("AIR   %.1f C   %.0f %%RH\n", tC, rh);

      if (warm) Serial.println("      (still learning the air, first minute)");
      Serial.println();
    }

    blePublish(ugAvg, gasPct, tC, rh, warm);
  }

  delay(200);
}
