#include "events.h"
#include "config.h"

#include <Preferences.h>
#include <Ed25519.h>
#include <SHA256.h>
#include <esp_system.h>
#include <time.h>

namespace events {

static Preferences prefs;
static uint8_t sk[32], pk[32];
static char prevHex[65];
static uint32_t seqNo = 0, lost = 0, lostReported = 0;
static const char* dev = "";

static String q[QUEUE_LEN];
static size_t head = 0, count = 0;

static void toHex(const uint8_t* b, size_t n, char* out) {
  static const char* H = "0123456789abcdef";
  for (size_t i = 0; i < n; i++) { out[2 * i] = H[b[i] >> 4]; out[2 * i + 1] = H[b[i] & 15]; }
  out[2 * n] = 0;
}

void begin(const char* deviceId) {
  dev = deviceId;
  prefs.begin("blackbox", false);
  if (prefs.getBytesLength("sk") != sizeof(sk)) {
    // Call after WiFi is started: the ESP32 hardware RNG is a true RNG only while the radio is on.
    esp_fill_random(sk, sizeof(sk));
    prefs.putBytes("sk", sk, sizeof(sk));
  } else {
    prefs.getBytes("sk", sk, sizeof(sk));
  }
  Ed25519::derivePublicKey(pk, sk);
  seqNo = prefs.getUInt("seq", 0);
  String p = prefs.getString("prev", "");
  if (p.length() == 64) strncpy(prevHex, p.c_str(), sizeof(prevHex));
  else memset(prevHex, '0', 64), prevHex[64] = 0;          // genesis: 64 zeros
}

String publicKeyHex() {
  char h[65]; toHex(pk, 32, h); return String(h);
}

static void push(String&& env) {
  if (count == QUEUE_LEN) {               // offline too long: drop the oldest, count it (reported in the next body)
    head = (head + 1) % QUEUE_LEN; count--; lost++;
  }
  q[(head + count) % QUEUE_LEN] = std::move(env);
  count++;
}

void emit(const char* type, JsonDocument& data) {
  JsonDocument body;
  body["v"] = 1;
  body["dev"] = dev;
  body["seq"] = ++seqNo;
  time_t now = time(nullptr);
  body["t"] = now > 1700000000 ? (uint32_t)now : 0;      // 0 = clock not synced yet (ms is always there)
  body["ms"] = millis();
  body["type"] = type;
  body["prev"] = prevHex;
  if (lost != lostReported) { body["dropped_total"] = lost; lostReported = lost; }
  for (JsonPairConst kv : data.as<JsonObjectConst>()) body[kv.key()] = kv.value();

  String s;
  serializeJson(body, s);

  uint8_t dig[32], sig[64];
  SHA256 h;
  h.update(s.c_str(), s.length());
  h.finalize(dig, sizeof(dig));
  Ed25519::sign(sig, sk, pk, s.c_str(), s.length());

  char digHex[65], sigHex[129];
  toHex(dig, 32, digHex);
  toHex(sig, 64, sigHex);

  JsonDocument env;
  env["body"] = s;
  env["sha256"] = digHex;
  env["sig"] = sigHex;
  String out;
  serializeJson(env, out);
  push(std::move(out));

  memcpy(prevHex, digHex, sizeof(prevHex));
  prefs.putUInt("seq", seqNo);            // a reboot continues the same chain
  prefs.putString("prev", prevHex);
  Serial.printf("[event %lu] %s\n", (unsigned long)seqNo, s.c_str());
}

void emit(const char* type) {
  JsonDocument empty;
  empty.to<JsonObject>();
  emit(type, empty);
}

bool peek(String& envelope) {
  if (!count) return false;
  envelope = q[head];
  return true;
}

void drop() {
  if (!count) return;
  q[head] = String();
  head = (head + 1) % QUEUE_LEN;
  count--;
}

size_t pending() { return count; }
uint32_t seq() { return seqNo; }
uint32_t dropped() { return lost; }

}  // namespace events
