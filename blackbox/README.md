# BlackBox: signed evidence from the hood (BIOCRYPT bonus, part 3)

**All data are simulated. This is a demo device, not a certified lab instrument.**

ALETHEIA finds *which hood* the contamination follows. The BlackBox closes the loop on the bench. It turns
"the hood was cleaned" from a claim into signed, hash-chained evidence, and it keeps the hood visibly
quarantined until that evidence exists.

```
ALETHEIA flags hood ──MQTT cmd "quarantine"──▶ 🔴 QUARANTINED  (kept across reboots)
UV lamp ON ≥ UV_MIN_DOSE_S, sash closed (INA226 current) ─────▶ 🟡 AWAITING_CN
next negative control from this hood is clean ─cmd "cn_clean"─▶ 🟢 CLEAR
                                                cmd "cn_dirty"─▶ 🔴 QUARANTINED again
```

A clean CN only releases a hood whose UV dose was measured. A manual `release` is allowed but logged as
an override. Checking in on a hood that is not CLEAR makes the red LED blink and writes a signed event.

## Hardware (TSYP kit)

| Part | Pin (ESP32 DevKit) | Role |
|---|---|---|
| INA226 breakout (0x40, R100 shunt) | SDA 21, SCL 22 | current of the UV lamp's **low-voltage DC supply**: did it really run, for how long, how strong |
| SSD1306 OLED 128×64 (0x3C) | SDA 21, SCL 22 | state, UV dose, sash, block temperature, network, event count |
| Reed switch + magnet on the sash | GPIO 27 → GND | sash open / closed (UV only counts with the sash closed) |
| Push button | GPIO 26 → GND | short: operator check-in/out · long (2 s): start/stop the thermal demo |
| DS18B20 (+ 4.7 kΩ to 3V3) | GPIO 4 | temperature of the mini heater / Peltier block |
| Logic-level MOSFET → heater | GPIO 23 | heater drive (bang-bang between 40 and 55 °C) |
| KSD301 60 °C NC thermostat | in series with the heater | hardware cut-off, independent of the firmware |
| LEDs red / yellow / green (+ resistors) | 25 / 32 / 33 | QUARANTINED / UV running or awaiting CN / CLEAR |

**Safety:** the INA226 is rated for 36 V. Never wire it on mains; measure the lamp's DC side, or use a
low-voltage UV LED for the demo. The thermal block stays below 60 °C three ways: the firmware cycles at
40–55 °C, it latches a hard cut-off at 58 °C, and the KSD301 opens at 60 °C. A `static_assert` in
`config.h` refuses to build otherwise. With no valid temperature reading the heater stays off.

## Build and flash

```bash
pip install platformio
cd blackbox/firmware
cp include/secrets.example.h include/secrets.h   # fill in Wi-Fi + MQTT broker (git-ignored)
pio run -e demo -t upload                         # demo: UV dose 60 s, 3 thermal cycles
pio device monitor                                # prints the box's Ed25519 public key
```

`pio run -e esp32` is the "real" profile (15 min UV dose, 10 cycles). Set `HOOD_ID` in `include/config.h`
(or `-DHOOD_ID=\"H2\"` in `build_flags`) to the hood name used in the lab's P-04 `setup_hood` column.

## MQTT

| Topic | Direction | Content |
|---|---|---|
| `aletheia/hood/<HOOD_ID>/events` | box → | signed, hash-chained envelopes (below) |
| `aletheia/hood/<HOOD_ID>/pubkey` | box → (retained) | `{"dev","alg":"Ed25519","pub":"<hex>"}` |
| `aletheia/hood/<HOOD_ID>/state` | box → (retained) | current state (unsigned convenience copy) |
| `aletheia/hood/<HOOD_ID>/cmd` | → box | `{"cmd":"quarantine","reason":"…","ref":"<merkle root>"}`, `cn_clean`, `cn_dirty`, `release`, `cycler_start`, `cycler_stop`, `reset_overtemp`, `pubkey` |

Try it with mosquitto:

```bash
mosquitto_sub -h <broker> -t 'aletheia/hood/#' -v
mosquitto_pub -h <broker> -t aletheia/hood/HOOD-01/cmd -m '{"cmd":"quarantine","reason":"ALETHEIA: 8/58 unexpected positives","ref":"<merkle root>"}'
```

## Event format (what makes it evidence)

```json
{"body": "{\"v\":1,\"dev\":\"HOOD-01\",\"seq\":42,\"t\":1796600000,\"ms\":81234,\"type\":\"uv_off\",\"prev\":\"9f…\",\"duration_s\":912,\"mean_mA\":143.2,\"sash_closed_whole_run\":true,\"weak\":false}",
 "sha256": "<sha256 of body>", "sig": "<Ed25519 signature of body>"}
```

- **Signed on the box.** The private key is generated at first boot and stays in the ESP32's flash. Anyone with
  the public key can check that an event came from this box.
- **Hash-chained.** Each body carries the previous body's SHA-256 (`prev`). Deleting, reordering or editing one
  event breaks the chain. Seq and chain head are persisted, so a reboot continues the same chain.
- **Offline-tolerant.** Up to 32 events are queued while MQTT is down. If more are lost, the next event carries
  `dropped_total`, so the gap is declared, not hidden.
- **Verify a capture:** `python blackbox/tools/verify_events.py hood.jsonl <pubkey_hex>` (needs `pip install cryptography`).
  Tested in `tests/test_blackbox_verify.py`: a clean log passes; an edited body, an edited body with a recomputed
  hash, a different key and a missing event are all caught.
- **Anchoring.** The `sha256` of the latest event is the chain head. Adding it to ALETHEIA's Merkle root (or to a
  Hedera topic) anchors the whole hood history at that moment. This is the trust-layer side (Mayssam).

Event types: `boot`, `state`, `cmd`, `uv_on`, `uv_off`, `uv_dose_ok`, `uv_dose_incomplete`, `uv_with_sash_open`,
`sash`, `checkin`, `checkout`, `checkin_while_not_clear`, `cycler_start`, `cycle`, `cycler_done`, `cycler_stop`,
`overtemp`, `sensor`, `telemetry` (every 30 s).

## Limits (said plainly)

- Lamp current proves the lamp was **powered**, not that it delivered enough UV-C: lamps age. `weak` flags a low
  mean current only. A UV-C sensor would be the next step.
- `UV_MIN_DOSE_S` (15 min), `UV_ON_MA` and `UV_WEAK_MA` are our demo values. Set them from the lab's SOP and the
  real lamp.
- Commands on `/cmd` are **not authenticated** yet: anyone on the broker can send `release`. Every command is
  logged and signed by the box, so an abuse is visible but not prevented. Next step: ALETHEIA signs its
  commands and the box checks the signature, plus TLS + broker ACLs.
- A signature proves which box wrote an event, not that the sensor was mounted correctly. Physical tampering
  (moving the magnet, bypassing the shunt) is out of scope.
- The heater block is a stand-in for the thermocycler, used to log run "cycles". It does not perform PCR.
