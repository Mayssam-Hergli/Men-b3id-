"""pytest: 'alarm on run N, X days before the contact tracing' and the pitch numbers. Backs AI_LEDGER.md #33-#35."""
import os, sys, subprocess
import pandas as pd, pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
from engine import pipeline, replay
from engine.config import C
from engine.findings import pitch_numbers, pitch_lines


@pytest.fixture(scope="module")
def R(tmp_path_factory):
    d = tmp_path_factory.mktemp("pitch_fake")
    subprocess.run([sys.executable, os.path.join(ROOT, "synth.py"), str(d)], check=True, cwd=ROOT, capture_output=True)
    return pipeline.run(str(d))


def _log(rows):
    return pd.DataFrame(rows, columns=[C["log_date"], C["run"], C["log_event"]])


def test_early_warning_reads_the_contact_tracing_from_the_lab_log(R):
    e = replay.early_warning(R["replay"], R["stats"]["top"], R["data"]["log"])
    a = R["replay"]["alarms"]
    top = a[(a["factor"] == R["stats"]["top"][0]) & (a["level"].astype(str) == str(R["stats"]["top"][1]))].iloc[0]
    assert e["alarm"] and e["step"] == int(top["step"])                      # the top suspect's own first alarm
    assert e["tracing_source"].startswith("lab log")
    assert e["days_before_tracing"] == (e["tracing_date"] - pd.to_datetime(top["date"])).days > 0
    first = pd.to_datetime(R["replay"]["order"]["date"]).min()
    assert e["alarm_day"] == (pd.to_datetime(top["date"]) - first).days + 1   # day 1 = first run's date


def test_tracing_date_typed_by_hand_wins_and_any_language_works(R):
    e = replay.early_warning(R["replay"], R["stats"]["top"], R["data"]["log"], tracing_date="2026-10-20")
    assert e["tracing_source"] == "entered by hand" and e["days_before_tracing"] == (pd.Timestamp("2026-10-20") - e["alarm_date"]).days
    fr = _log([("2026-11-02", None, "Début du traçage des cas contacts (méningocoque)"), ("2026-10-01", None, "pipette cassée")])
    d, text = replay.contact_tracing_date(fr)
    assert d == pd.Timestamp("2026-11-02") and "traçage" in text
    none = _log([("2026-10-01", None, "coffee machine broken")])
    assert replay.contact_tracing_date(none) == (None, None)
    e2 = replay.early_warning(R["replay"], R["stats"]["top"], none)
    assert e2["alarm"] and e2["days_before_tracing"] is None and e2["tracing_source"] is None   # no date -> no number invented


def test_pitch_numbers_come_from_the_verdicts_and_the_seal(R):
    P = pitch_numbers(R)
    V = R["verdicts"]
    assert P["tests"] == len(V) and P["with_evidence"] == len(V)
    assert P["contamination"] == (V["final_call"] == "PROBABLE_CONTAMINATION").sum()
    assert P["inconclusive"] == (V["final_call"] == "INCONCLUSIVE").sum() >= P["inconclusive_justified"]
    assert P["merkle_root"] == R["seal"]["merkle_root"] and P["sealed_rows"] == len(V)
    assert P["unexpected_positives"] == int(R["stats"]["y"].sum())
    lines = dict(((s, w), v) for s, w, v in pitch_lines(P))
    assert lines[("14", "Merkle root")] == R["seal"]["merkle_root"]
    assert lines[("7", "[X] days of early warning")] == f"{P['early']['days_before_tracing']} days"
