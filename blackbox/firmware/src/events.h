// Signed, hash-chained event log.
//
// Every event is a JSON body serialised ONCE to a string; that exact string is what gets hashed and signed:
//   envelope = {"body": "<json string>", "sha256": "<hex of sha256(body)>", "sig": "<hex Ed25519(body)>"}
//   body     = {"v":1, "dev":HOOD_ID, "seq":n, "t":unix_s|0, "ms":millis, "type":"...", "prev":"<sha256 of previous body>", ...data}
// A verifier needs only the public key (published retained on TOPIC_PUBKEY): check the signature, recompute the
// hash, and check that each body's "prev" equals the previous envelope's "sha256" (gaps and edits are visible).
// The private key is generated on the box at first boot and never leaves its flash (NVS).
#pragma once
#include <Arduino.h>
#include <ArduinoJson.h>

namespace events {

void begin(const char* deviceId);       // load or create the key, restore seq + chain head
String publicKeyHex();

void emit(const char* type);
void emit(const char* type, JsonDocument& data);   // data's top-level fields are copied into the body

bool peek(String& envelope);            // oldest unsent envelope
void drop();                            // remove it (after a successful publish)
size_t pending();
uint32_t seq();
uint32_t dropped();                     // envelopes lost because the queue overflowed while offline

}  // namespace events
