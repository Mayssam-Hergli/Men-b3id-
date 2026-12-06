"""Verify a BlackBox event log: Ed25519 signature, SHA-256 of each body, and the hash chain.

Capture the log from MQTT (one envelope per line), then verify it:
    mosquitto_sub -h <broker> -t 'aletheia/hood/+/events' > hood.jsonl
    mosquitto_sub -h <broker> -t 'aletheia/hood/+/pubkey' -C 1      # copy the "pub" hex
    python blackbox/tools/verify_events.py hood.jsonl <pubkey_hex>

Envelope (see blackbox/firmware/src/events.h):
    {"body": "<json string>", "sha256": "<hex>", "sig": "<hex>"}
    body = {"v":1, "dev", "seq", "t", "ms", "type", "prev", ...}
The signature covers the exact body string, so no JSON canonicalisation is needed.
Exit code 0 = every line verified and the chain is unbroken; 1 = something failed (details printed).
"""
import hashlib, json, sys

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey

GENESIS = "0" * 64


def verify_lines(lines, pubkey_hex):
    """Returns (events, problems). events = parsed bodies in order; problems = human-readable strings."""
    pk = Ed25519PublicKey.from_public_bytes(bytes.fromhex(pubkey_hex))
    events, problems = [], []
    prev_hash, prev_seq = None, None
    for i, line in enumerate(lines, 1):
        line = line.strip()
        if not line:
            continue
        try:
            env = json.loads(line)
            body_s, digest, sig = env["body"], env["sha256"], env["sig"]
            body = json.loads(body_s)
        except (ValueError, KeyError, TypeError) as e:
            problems.append(f"line {i}: not a BlackBox envelope ({e})"); continue
        raw = body_s.encode("utf-8")
        if hashlib.sha256(raw).hexdigest() != digest:
            problems.append(f"line {i} seq {body.get('seq')}: sha256 does not match the body (edited)")
        try:
            pk.verify(bytes.fromhex(sig), raw)
        except (InvalidSignature, ValueError):
            problems.append(f"line {i} seq {body.get('seq')}: INVALID signature (forged or edited)")
        seq = body.get("seq")
        if prev_seq is not None:
            if seq != prev_seq + 1:
                gap = f" (box reports {body['dropped_total']} dropped while offline)" if "dropped_total" in body else ""
                problems.append(f"line {i}: seq jumps {prev_seq} -> {seq}: {seq - prev_seq - 1} event(s) missing{gap}")
            elif body.get("prev") != prev_hash:
                problems.append(f"line {i} seq {seq}: 'prev' does not match the previous event's hash (chain broken)")
        elif body.get("prev") == GENESIS and seq != 1:
            problems.append(f"line {i}: genesis hash but seq {seq}")
        prev_hash, prev_seq = digest, seq
        events.append(body)
    return events, problems


def main(argv):
    if len(argv) != 3:
        print(__doc__); return 2
    with open(argv[1], encoding="utf-8") as fh:
        events, problems = verify_lines(fh, argv[2])
    for e in events:
        extra = {k: v for k, v in e.items() if k not in ("v", "dev", "seq", "t", "ms", "type", "prev")}
        print(f"#{e['seq']:>5} {e['dev']} {e['type']:<22} {json.dumps(extra, ensure_ascii=False)}")
    print()
    if problems:
        print(f"FAILED: {len(problems)} problem(s) in {len(events)} event(s)")
        for p in problems: print("  -", p)
        return 1
    first, last = (events[0]["seq"], events[-1]["seq"]) if events else (None, None)
    print(f"OK: {len(events)} event(s), seq {first}..{last}, signatures valid, chain unbroken")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
