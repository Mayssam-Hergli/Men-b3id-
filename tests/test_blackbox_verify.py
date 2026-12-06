"""BlackBox log verifier: a log written in the firmware's envelope format verifies; any edit, forgery or gap is caught.
The log is produced here in Python with the same format as blackbox/firmware/src/events.cpp (body string signed as-is)."""
import hashlib, json, os, sys
import pytest

pytest.importorskip("cryptography")
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives import serialization

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "blackbox", "tools"))
from verify_events import verify_lines, GENESIS


def make_log(n=5, key=None):
    key = key or Ed25519PrivateKey.generate()
    prev, lines = GENESIS, []
    for i in range(1, n + 1):
        body = json.dumps({"v": 1, "dev": "HOOD-X", "seq": i, "t": 0, "ms": i * 1000, "type": "telemetry",
                           "prev": prev, "uv_mA": 12.5}, separators=(",", ":"))
        d = hashlib.sha256(body.encode()).hexdigest()
        lines.append(json.dumps({"body": body, "sha256": d, "sig": key.sign(body.encode()).hex()}))
        prev = d
    pub = key.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw).hex()
    return lines, pub


def test_clean_log_verifies():
    lines, pub = make_log()
    events, problems = verify_lines(lines, pub)
    assert len(events) == 5 and problems == []


def test_edited_body_is_caught():
    lines, pub = make_log()
    env = json.loads(lines[2]); env["body"] = env["body"].replace("12.5", "99.9"); lines[2] = json.dumps(env)
    _, problems = verify_lines(lines, pub)
    assert any("sha256" in p for p in problems) and any("INVALID signature" in p for p in problems)


def test_rehashed_edit_still_fails_signature():
    """An attacker who edits a body and recomputes its hash still cannot sign it, and breaks the next 'prev'."""
    lines, pub = make_log()
    env = json.loads(lines[2]); env["body"] = env["body"].replace("12.5", "99.9")
    env["sha256"] = hashlib.sha256(env["body"].encode()).hexdigest(); lines[2] = json.dumps(env)
    _, problems = verify_lines(lines, pub)
    assert any("INVALID signature" in p for p in problems) and any("chain broken" in p for p in problems)


def test_other_key_is_rejected():
    lines, _ = make_log()
    _, other = make_log(1)
    _, problems = verify_lines(lines, other)
    assert sum("INVALID signature" in p for p in problems) == 5


def test_missing_event_is_reported():
    lines, pub = make_log()
    del lines[2]
    _, problems = verify_lines(lines, pub)
    assert any("1 event(s) missing" in p for p in problems)
