// ALETHEIA BlackBox: an ESP32 on a PCR set-up hood that turns "trust me, the hood was cleaned" into signed evidence.
//
//   ALETHEIA flags the hood  -> red QUARANTINED (state kept across reboots)
//   UV lamp runs >= UV_MIN_DOSE_S with the sash closed (INA226 current) -> yellow AWAITING_CN
//   ALETHEIA sees the next negative control from this hood clean ("cn_clean") -> green CLEAR
// Plus: sash open/close (reed switch), operator check-in (button), a <60 C thermal block standing in for the
// thermocycler (DS18B20 + heater, firmware cut-off 58 C, KSD301 60 C in hardware), OLED status.
// Every event is signed (Ed25519) and hash-chained (events.cpp), then published over MQTT.
#include <Arduino.h>
#include <WiFi.h>
#include <Wire.h>
#include <PubSubClient.h>
#include <ArduinoJson.h>
#include <INA226.h>
#include <OneWire.h>
#include <DallasTemperature.h>
#include <Adafruit_GFX.h>
#include <Adafruit_SSD1306.h>
#include <Preferences.h>

#include "config.h"
#if __has_include("secrets.h")
#include "secrets.h"
#else
#warning "include/secrets.h not found: using secrets.example.h (copy it and fill in your Wi-Fi / MQTT)"
#include "secrets.example.h"
#endif
#include "events.h"

// ------------------------------------------------------------------ hardware
static INA226 ina(INA226_ADDR, &Wire);
static OneWire oneWire(PIN_ONEWIRE);
static DallasTemperature dallas(&oneWire);
static Adafruit_SSD1306 oled(128, 64, &Wire, -1);
static WiFiClient net;
static PubSubClient mqtt(net);
static Preferences statePrefs;            // hood state survives reboots (namespace "hood")

static bool inaOk = false, oledOk = false;

// ------------------------------------------------------------------ hood state machine
enum class Hood : uint8_t { CLEAR = 0, QUARANTINED = 1, AWAITING_CN = 2 };
static const char* hoodName(Hood h) {
  switch (h) { case Hood::QUARANTINED: return "QUARANTINED"; case Hood::AWAITING_CN: return "AWAITING_CN"; default: return "CLEAR"; }
}
static Hood hood = Hood::CLEAR;
static String quarantineReason;

static void publishState();

static void setHood(Hood to, const char* why) {
  if (to == hood) return;
  JsonDocument d;
  d["from"] = hoodName(hood);
  d["to"] = hoodName(to);
  d["why"] = why;
  hood = to;
  statePrefs.putUChar("hood", (uint8_t)hood);          // a reboot must never silently release a quarantine
  statePrefs.putString("reason", quarantineReason);
  events::emit("state", d);
  publishState();
}

// ------------------------------------------------------------------ sensors state
static float uvmA = 0, uvBusV = 0;
static bool uvOn = false;
static uint32_t uvStartMs = 0;            // current lamp-on period
static double uvSumMa = 0; static uint32_t uvSamples = 0;
static bool uvSashOpenedDuringRun = false;
static uint32_t doseMs = 0;               // continuous dose with sash closed, counted only while QUARANTINED

static bool sashClosed = true, sashRaw = true; static uint32_t sashChangeMs = 0;
static bool btnRaw = false, btnDown = false; static uint32_t btnChangeMs = 0, btnDownMs = 0;
static bool operatorIn = false; static uint32_t session = 0;

static float blockC = NAN;
static bool tempFault = false, overtemp = false;
enum class Cycler : uint8_t { OFF, HEAT, COOL };
static Cycler cycler = Cycler::OFF;
static uint16_t cycleN = 0; static float cyclePeak = -100, cycleLow = 200;

static bool heaterOn = false;
static void heater(bool on) {
  if (overtemp || tempFault || isnan(blockC)) on = false;    // fail-safe: no valid reading, no heat
  heaterOn = on;
  digitalWrite(PIN_HEATER, on ? HIGH : LOW);
}

// ------------------------------------------------------------------ UV lamp
static void uvTask(uint32_t now) {
  if (!inaOk) return;
  uvmA = ina.getCurrent_mA();
  uvBusV = ina.getBusVoltage();
  bool on = uvmA > UV_ON_MA;

  if (on && !uvOn) {                                      // lamp switched on
    uvOn = true; uvStartMs = now; uvSumMa = 0; uvSamples = 0; uvSashOpenedDuringRun = !sashClosed; doseMs = 0;
    JsonDocument d; d["mA"] = uvmA; d["bus_V"] = uvBusV; d["sash_closed"] = sashClosed;
    events::emit("uv_on", d);
  }
  if (on) {
    uvSumMa += uvmA; uvSamples++;
    if (!sashClosed) uvSashOpenedDuringRun = true;
    if (hood == Hood::QUARANTINED) {
      doseMs = uvSashOpenedDuringRun ? 0 : now - uvStartMs;   // a dose only counts if the sash stayed closed
      if (doseMs >= (uint32_t)UV_MIN_DOSE_S * 1000UL) {
        JsonDocument d; d["dose_s"] = doseMs / 1000; d["mean_mA"] = uvSumMa / uvSamples;
        events::emit("uv_dose_ok", d);
        setHood(Hood::AWAITING_CN, "UV dose reached with sash closed; waiting for a clean negative control");
      }
    }
  }
  if (!on && uvOn) {                                      // lamp switched off: summarise the run
    uvOn = false;
    float mean = uvSamples ? uvSumMa / uvSamples : 0;
    JsonDocument d;
    d["duration_s"] = (now - uvStartMs) / 1000;
    d["mean_mA"] = mean;
    d["sash_closed_whole_run"] = !uvSashOpenedDuringRun;
    d["weak"] = mean < UV_WEAK_MA;
    events::emit("uv_off", d);
    if (hood == Hood::QUARANTINED) {
      JsonDocument w; w["dose_s"] = doseMs / 1000; w["needed_s"] = UV_MIN_DOSE_S;
      w["why"] = uvSashOpenedDuringRun ? "sash opened during the UV run" : "lamp stopped before the dose";
      events::emit("uv_dose_incomplete", w);
    }
    doseMs = 0;
  }
}

// ------------------------------------------------------------------ sash + button
static void inputsTask(uint32_t now) {
  bool s = digitalRead(PIN_SASH) == LOW;                  // reed closed by the magnet = sash closed
  if (s != sashRaw) { sashRaw = s; sashChangeMs = now; }
  if (sashRaw != sashClosed && now - sashChangeMs > DEBOUNCE_MS) {
    sashClosed = sashRaw;
    JsonDocument d; d["closed"] = sashClosed; d["uv_on"] = uvOn;
    events::emit("sash", d);
    if (uvOn && !sashClosed) events::emit("uv_with_sash_open");   // operator exposure risk + dose broken
  }

  bool b = digitalRead(PIN_BUTTON) == LOW;
  if (b != btnRaw) { btnRaw = b; btnChangeMs = now; }
  if (btnRaw != btnDown && now - btnChangeMs > DEBOUNCE_MS) {
    btnDown = btnRaw;
    if (btnDown) btnDownMs = now;
    else if (now - btnDownMs >= LONG_PRESS_MS) {          // long press: start / stop the thermal demo
      if (cycler == Cycler::OFF) { cycler = Cycler::HEAT; cycleN = 0; cyclePeak = -100; cycleLow = 200; events::emit("cycler_start"); }
      else { cycler = Cycler::OFF; heater(false); events::emit("cycler_stop"); }
    } else {                                              // short press: operator check-in / check-out
      operatorIn = !operatorIn;
      if (operatorIn) session++;
      JsonDocument d; d["in"] = operatorIn; d["session"] = session; d["hood_state"] = hoodName(hood);
      events::emit(operatorIn ? "checkin" : "checkout", d);
      if (operatorIn && hood != Hood::CLEAR) events::emit("checkin_while_not_clear", d);  // shown red on the LEDs
    }
  }
}

// ------------------------------------------------------------------ thermal block (thermocycler stand-in)
static uint32_t tempReqMs = 0; static bool tempPending = false;

static void tempTask(uint32_t now) {
  if (!tempPending) { dallas.requestTemperatures(); tempReqMs = now; tempPending = true; return; }
  if (now - tempReqMs < 750) return;
  tempPending = false;
  float c = dallas.getTempCByIndex(0);
  bool fault = (c == DEVICE_DISCONNECTED_C) || c < -50 || c > 125;
  if (fault != tempFault) {
    tempFault = fault;
    JsonDocument d; d["sensor"] = "DS18B20"; d["ok"] = !fault;
    events::emit("sensor", d);
  }
  blockC = fault ? NAN : c;
  if (fault) { heater(false); return; }

  if (blockC >= TC_CUTOFF_C && !overtemp) {               // latched until a "reset_overtemp" command
    overtemp = true; heater(false); cycler = Cycler::OFF;
    JsonDocument d; d["C"] = blockC; d["cutoff_C"] = TC_CUTOFF_C;
    events::emit("overtemp", d);
  }

  switch (cycler) {
    case Cycler::OFF: heater(false); break;
    case Cycler::HEAT:
      cyclePeak = max(cyclePeak, blockC);
      if (blockC >= TC_HIGH_C) { cycler = Cycler::COOL; heater(false); } else heater(true);
      break;
    case Cycler::COOL:
      cyclePeak = max(cyclePeak, blockC); cycleLow = min(cycleLow, blockC);
      heater(false);
      if (blockC <= TC_LOW_C) {
        cycleN++;
        JsonDocument d; d["n"] = cycleN; d["peak_C"] = cyclePeak; d["low_C"] = cycleLow;
        events::emit("cycle", d);
        cyclePeak = -100; cycleLow = 200;
        if (cycleN >= TC_CYCLES) { cycler = Cycler::OFF; events::emit("cycler_done"); }
        else cycler = Cycler::HEAT;
      }
      break;
  }
}

// ------------------------------------------------------------------ commands from ALETHEIA
static void onCommand(char* topic, byte* payload, unsigned int len) {
  JsonDocument c;
  JsonDocument log;
  if (deserializeJson(c, payload, len)) { log["ok"] = false; log["error"] = "not JSON"; events::emit("cmd", log); return; }
  const char* cmd = c["cmd"] | "";
  log["cmd"] = cmd;
  if (c["ref"].is<const char*>()) log["ref"] = c["ref"];  // e.g. ALETHEIA's Merkle root / test ids behind the decision
  bool ok = true;

  if (!strcmp(cmd, "quarantine")) {
    quarantineReason = String(c["reason"] | "flagged by ALETHEIA");
    log["reason"] = quarantineReason;
    events::emit("cmd", log);
    setHood(Hood::QUARANTINED, quarantineReason.c_str());
    return;
  } else if (!strcmp(cmd, "cn_clean")) {
    ok = hood == Hood::AWAITING_CN;                        // a clean CN only releases a hood whose UV dose is proven
    log["ok"] = ok; events::emit("cmd", log);
    if (ok) { quarantineReason = ""; setHood(Hood::CLEAR, "UV dose done and next negative control clean"); }
    return;
  } else if (!strcmp(cmd, "cn_dirty")) {
    log["ok"] = true; events::emit("cmd", log);
    quarantineReason = "negative control after UV still positive";
    setHood(Hood::QUARANTINED, quarantineReason.c_str());
    return;
  } else if (!strcmp(cmd, "release")) {                    // manual override: allowed, but signed and visible
    log["ok"] = true; log["override"] = true; events::emit("cmd", log);
    quarantineReason = ""; setHood(Hood::CLEAR, "manual release (override)");
    return;
  } else if (!strcmp(cmd, "reset_overtemp")) {
    ok = !isnan(blockC) && blockC < TC_LOW_C;              // only once the block has cooled down
    if (ok) overtemp = false;
  } else if (!strcmp(cmd, "cycler_start")) {
    ok = !overtemp && !tempFault;
    if (ok) { cycler = Cycler::HEAT; cycleN = 0; cyclePeak = -100; cycleLow = 200; }
  } else if (!strcmp(cmd, "cycler_stop")) {
    cycler = Cycler::OFF; heater(false);
  } else if (!strcmp(cmd, "pubkey")) {
    mqtt.publish(TOPIC_PUBKEY, ("{\"dev\":\"" HOOD_ID "\",\"alg\":\"Ed25519\",\"pub\":\"" + events::publicKeyHex() + "\"}").c_str(), true);
  } else {
    ok = false; log["error"] = "unknown command";
  }
  log["ok"] = ok;
  events::emit("cmd", log);
}

// ------------------------------------------------------------------ network
static uint32_t lastMqttTry = 0;

static void publishState() {
  if (!mqtt.connected()) return;
  JsonDocument s;
  s["dev"] = HOOD_ID; s["state"] = hoodName(hood); s["reason"] = quarantineReason; s["seq"] = events::seq();
  String out; serializeJson(s, out);
  mqtt.publish(TOPIC_STATE, out.c_str(), true);
}

static void netTask(uint32_t now) {
  if (WiFi.status() != WL_CONNECTED) return;               // the WiFi stack reconnects by itself
  if (!mqtt.connected()) {
    if (now - lastMqttTry < 5000) return;
    lastMqttTry = now;
    String id = String("blackbox-") + HOOD_ID;
    bool ok = strlen(MQTT_USER) ? mqtt.connect(id.c_str(), MQTT_USER, MQTT_PASSWORD) : mqtt.connect(id.c_str());
    if (!ok) return;
    mqtt.subscribe(TOPIC_CMD);
    mqtt.publish(TOPIC_PUBKEY, ("{\"dev\":\"" HOOD_ID "\",\"alg\":\"Ed25519\",\"pub\":\"" + events::publicKeyHex() + "\"}").c_str(), true);
    publishState();
  }
  mqtt.loop();
  String env;
  while (events::peek(env)) {                              // flush the offline queue, oldest first
    if (!mqtt.publish(TOPIC_EVENTS, env.c_str())) break;
    events::drop();
  }
}

// ------------------------------------------------------------------ LEDs + OLED
static void ledsTask(uint32_t now) {
  bool blink = (now / 300) % 2;
  bool alert = overtemp || tempFault || (operatorIn && hood != Hood::CLEAR);
  digitalWrite(PIN_LED_RED, hood == Hood::QUARANTINED ? (alert ? blink : HIGH) : (alert ? blink : LOW));
  digitalWrite(PIN_LED_YELLOW, hood == Hood::AWAITING_CN || (uvOn && blink));
  digitalWrite(PIN_LED_GREEN, hood == Hood::CLEAR && !alert);
}

static uint32_t lastOled = 0;
static void oledTask(uint32_t now) {
  if (!oledOk || now - lastOled < 500) return;
  lastOled = now;
  oled.clearDisplay();
  oled.setTextColor(SSD1306_WHITE);
  oled.setTextSize(1);
  oled.setCursor(0, 0);  oled.printf("%s", HOOD_ID);
  oled.setCursor(0, 10); oled.setTextSize(hood == Hood::CLEAR ? 2 : 1); oled.printf("%s", hoodName(hood));
  oled.setTextSize(1);
  oled.setCursor(0, 28);
  if (!inaOk) oled.printf("UV: sensor missing");
  else if (uvOn && hood == Hood::QUARANTINED)
    oled.printf("UV %4.0fmA %lu/%ds", uvmA, (unsigned long)(doseMs / 1000), UV_MIN_DOSE_S);
  else oled.printf("UV %s %4.0fmA", uvOn ? "ON " : "off", uvmA);
  oled.setCursor(0, 38); oled.printf("Sash %s  Op %s", sashClosed ? "shut" : "OPEN", operatorIn ? "in" : "-");
  oled.setCursor(0, 48);
  if (tempFault) oled.printf("Block: sensor fault");
  else oled.printf("Block %4.1fC %s%s c%u", blockC, heaterOn ? "H" : "-", overtemp ? " OVER" : "", cycleN);
  oled.setCursor(0, 56);
  oled.printf("%s %s #%lu q%u", WiFi.status() == WL_CONNECTED ? "wifi" : "----", mqtt.connected() ? "mqtt" : "----",
              (unsigned long)events::seq(), (unsigned)events::pending());
  oled.display();
}

// ------------------------------------------------------------------ setup / loop
static uint32_t lastIna = 0, lastTemp = 0, lastTelemetry = 0;

void setup() {
  Serial.begin(115200);
  pinMode(PIN_HEATER, OUTPUT); digitalWrite(PIN_HEATER, LOW);   // heater off before anything else
  pinMode(PIN_LED_RED, OUTPUT); pinMode(PIN_LED_YELLOW, OUTPUT); pinMode(PIN_LED_GREEN, OUTPUT);
  pinMode(PIN_SASH, INPUT_PULLUP); pinMode(PIN_BUTTON, INPUT_PULLUP);
  sashClosed = sashRaw = digitalRead(PIN_SASH) == LOW;

  Wire.begin(PIN_SDA, PIN_SCL);
  inaOk = ina.begin();
  if (inaOk) inaOk = ina.setMaxCurrentShunt(MAX_CURRENT_A, SHUNT_OHM) == 0;   // 0 = INA226_ERR_NONE
  oledOk = oled.begin(SSD1306_SWITCHCAPVCC, OLED_ADDR);
  dallas.begin();
  dallas.setWaitForConversion(false);                     // non-blocking reads (tempTask polls)

  WiFi.mode(WIFI_STA);
  WiFi.begin(WIFI_SSID, WIFI_PASSWORD);
  configTime(0, 0, "pool.ntp.org", "time.google.com");    // UTC timestamps once the clock syncs

  events::begin(HOOD_ID);                                 // after WiFi.begin: hardware RNG needs the radio on
  Serial.printf("BlackBox %s  Ed25519 public key: %s\n", HOOD_ID, events::publicKeyHex().c_str());

  statePrefs.begin("hood", false);
  hood = (Hood)statePrefs.getUChar("hood", (uint8_t)Hood::CLEAR);
  quarantineReason = statePrefs.getString("reason", "");

  mqtt.setServer(MQTT_HOST, MQTT_PORT);
  mqtt.setCallback(onCommand);
  mqtt.setBufferSize(1024);                               // envelopes are ~500-700 bytes

  JsonDocument d;
  d["hood_state"] = hoodName(hood);
  d["ina226"] = inaOk; d["oled"] = oledOk; d["ds18b20"] = dallas.getDeviceCount();
  d["pubkey"] = events::publicKeyHex();
  d["uv_min_dose_s"] = UV_MIN_DOSE_S; d["tc_cutoff_C"] = TC_CUTOFF_C;
  d["reset_reason"] = (int)esp_reset_reason();
  events::emit("boot", d);
  if (!inaOk) { JsonDocument f; f["sensor"] = "INA226"; f["ok"] = false; events::emit("sensor", f); }
}

void loop() {
  uint32_t now = millis();
  inputsTask(now);
  if (now - lastIna >= INA_PERIOD_MS) { lastIna = now; uvTask(now); }
  if (now - lastTemp >= TEMP_PERIOD_MS / 2) { lastTemp = now; tempTask(now); }
  if (now - lastTelemetry >= TELEMETRY_PERIOD_MS) {
    lastTelemetry = now;
    JsonDocument d;
    d["hood_state"] = hoodName(hood); d["uv_mA"] = uvmA; d["uv_on"] = uvOn; d["sash_closed"] = sashClosed;
    if (!isnan(blockC)) d["block_C"] = blockC;            // absent = sensor fault
    d["heater"] = heaterOn; d["operator_in"] = operatorIn; d["rssi"] = WiFi.RSSI();
    events::emit("telemetry", d);
  }
  netTask(now);
  ledsTask(now);
  oledTask(now);
}
