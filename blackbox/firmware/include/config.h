// BlackBox configuration: pins, thresholds, MQTT topics. Network credentials live in secrets.h (not committed).
// Every threshold here is OUR demo choice, not a lab standard: calibrate on the real hood / lamp before use.
#pragma once

// ---------------- identity ----------------
// The hood this box is mounted on. Must match the hood value in the lab's P-04 `setup_hood` column so that
// ALETHEIA's quarantine command reaches the right box. Set per device (no hood is hard-coded in the engine).
#ifndef HOOD_ID
#define HOOD_ID "HOOD-01"
#endif

// ---------------- pins (ESP32 DevKit v1) ----------------
#define PIN_SDA        21   // I2C: INA226 (0x40) + SSD1306 OLED (0x3C)
#define PIN_SCL        22
#define PIN_ONEWIRE     4   // DS18B20 data, 4.7 kOhm pull-up to 3V3
#define PIN_SASH       27   // reed switch to GND (magnet on the sash): closed sash = LOW
#define PIN_BUTTON     26   // push button to GND: short = operator check-in/out, long = start/stop thermal demo
#define PIN_LED_RED    25   // QUARANTINED
#define PIN_LED_YELLOW 32   // UV running / waiting for a clean CN
#define PIN_LED_GREEN  33   // CLEAR
#define PIN_HEATER     23   // logic-level MOSFET gate -> heater/Peltier block (KSD301 60 C thermostat in series)

#define INA226_ADDR   0x40
#define OLED_ADDR     0x3C
#define SHUNT_OHM     0.1f  // common INA226 breakout shunt (R100)
#define MAX_CURRENT_A 0.8f  // INA226 + 0.1 Ohm: about 0.8 A full scale

// ---------------- UV lamp (INA226) ----------------
// Current proves the lamp was POWERED, not that it emitted enough UV-C (lamps age). We say "UV ran", not "hood is clean".
#define UV_ON_MA        50.0f   // above this current the lamp counts as ON
#define UV_WEAK_MA      80.0f   // ON but below this mean current -> "uv_weak" (aging lamp / bad contact)
#ifdef BLACKBOX_DEMO
#define UV_MIN_DOSE_S   60      // demo: 1 minute
#else
#define UV_MIN_DOSE_S   900     // 15 min continuous, sash closed (our rule; set it to the lab's SOP)
#endif

// ---------------- thermal block (stands in for the thermocycler, always < 60 C) ----------------
#define TC_LOW_C        40.0f   // cool-down end of a cycle
#define TC_HIGH_C       55.0f   // heat-up end of a cycle
#define TC_CUTOFF_C     58.0f   // firmware hard cut-off (latched); the KSD301 opens at 60 C in hardware
#ifdef BLACKBOX_DEMO
#define TC_CYCLES       3
#else
#define TC_CYCLES       10
#endif
static_assert(TC_LOW_C < TC_HIGH_C && TC_HIGH_C < TC_CUTOFF_C && TC_CUTOFF_C < 60.0f,
              "thermal block must stay below the 60 C hardware thermostat");

// ---------------- timing ----------------
#define INA_PERIOD_MS       500
#define TEMP_PERIOD_MS      800     // DS18B20 12-bit conversion takes ~750 ms
#define TELEMETRY_PERIOD_MS 30000   // signed telemetry event
#define DEBOUNCE_MS         30
#define LONG_PRESS_MS       2000
#define QUEUE_LEN           32      // events kept while MQTT is down (oldest dropped, drop count reported)

// ---------------- MQTT topics ----------------
#define TOPIC_BASE   "aletheia/hood/" HOOD_ID
#define TOPIC_EVENTS TOPIC_BASE "/events"   // signed, hash-chained envelopes
#define TOPIC_PUBKEY TOPIC_BASE "/pubkey"   // retained: Ed25519 public key of this box
#define TOPIC_STATE  TOPIC_BASE "/state"    // retained: current state (convenience copy, unsigned)
#define TOPIC_CMD    TOPIC_BASE "/cmd"      // commands from ALETHEIA
