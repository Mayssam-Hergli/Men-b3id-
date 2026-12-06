"""pytest: the digital twin (twin.py) only SHOWS the engine's results; it never changes what is sealed.
Backs AI_LEDGER.md entries #27-#32."""
import os, sys, json, hashlib, subprocess
import numpy as np, pandas as pd, pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
from engine import pipeline, load, rules, config
from engine.config import C
from engine.seal import _h
import twin


@pytest.fixture(scope="module")
def data(tmp_path_factory):
    d = tmp_path_factory.mktemp("twin_fake")
    subprocess.run([sys.executable, os.path.join(ROOT, "synth.py"), str(d)], check=True, cwd=ROOT, capture_output=True)
    return str(d)


@pytest.fixture(scope="module")
def R(data):
    return pipeline.run(data)


def _vb(R):
    return R["verdicts"].merge(R["big"], left_on="test_id", right_on=C["test"], how="left", suffixes=("", "_b"))


def _engine_args(R, big=None):
    return (R["big"] if big is None else big, R["kinds"], R["wide"], pipeline.control_cts(R["data"], R["kinds"]),
            load.ct_wells(R["data"]), R.get("expect"))


def _file_hashes(folder):
    return {f: hashlib.sha256(open(os.path.join(folder, f), "rb").read()).hexdigest()
            for f in sorted(os.listdir(folder)) if f.endswith(".csv")}


# ---------------------------------------------------------------- #28 amplification curves are an illustration of the Ct
def test_amp_curve_crosses_the_threshold_exactly_at_ct():
    for ct in (18.0, 27.4, 39.3, 44.9):
        assert twin.amp_curve(ct, ct) == pytest.approx(twin.AMP_THRESHOLD, abs=1e-12)
        before, after = twin.amp_curve(ct - .5, ct), twin.amp_curve(ct + .5, ct)
        assert before < twin.AMP_THRESHOLD < after                    # crosses upward at Ct, nowhere else
    cyc = np.linspace(0, 50, 501)
    assert np.all(np.diff(twin.amp_curve(cyc, 30.0)) > 0)              # monotonic: one crossing only


# ---------------------------------------------------------------- #29 what-if: in memory, restored, never sealed
def test_what_if_changes_verdicts_in_memory_only(R, data):
    base = rules.verdicts(*_engine_args(R))
    root_before = R["seal"]["merkle_root"]
    files_before = _file_hashes(data)
    with twin.patched(W={"trace": .385, "splash": .3075, "body": 0.0, "bench": .3075}):
        assert rules.W["body"] == 0.0
        new = rules.verdicts(*_engine_args(R))
    assert rules.W is config.W and rules.W["body"] == config.W["body"]           # restored, same object
    assert (base["final_call"] != new["final_call"]).sum() >= 1                    # the knob really reaches the engine
    again = pipeline.run(data, with_stats=False)                                    # what gets sealed is unchanged
    assert again["seal"]["merkle_root"] == root_before
    assert _file_hashes(data) == files_before


def test_patched_restores_thresholds_even_on_error():
    old = (rules.WBC_HIGH, rules.SPLASH_DIST, rules.W)
    with pytest.raises(RuntimeError):
        with twin.patched(WBC_HIGH=999, SPLASH_DIST=0.0, W={"trace": 1, "splash": 0, "body": 0, "bench": 0}):
            raise RuntimeError("boom")
    assert (rules.WBC_HIGH, rules.SPLASH_DIST, rules.W) == old


def test_what_if_ignore_antibiotics_never_writes_back(R):
    snapshot = R["big"].copy()
    big = R["big"].copy()
    for k in ("abx", "immuno"):
        if C[k] in big: big[C[k]] = "Non"
    rules.verdicts(*_engine_args(R, big))
    pd.testing.assert_frame_equal(R["big"], snapshot)


# ---------------------------------------------------------------- #30 Merkle proof per verdict
def test_merkle_proof_reproduces_the_sealed_root_for_every_verdict(R):
    files = list(R["seal"]["files"].values())
    rows = [_h(json.dumps(x, sort_keys=True, default=str).encode()) for x in R["verdicts"][pipeline.VERDICT_COLS].to_dict("records")]
    leaves = files + rows
    for i in range(len(rows)):
        path, root = twin.merkle_proof(leaves, len(files) + i)
        assert root == R["seal"]["merkle_root"]
        h = rows[i]                                                     # an outsider replays the proof from the leaf alone
        for sib, side in path:
            h = _h(((sib + h) if side == "left" else (h + sib)).encode())
        assert h == R["seal"]["merkle_root"]
    forged = leaves.copy(); forged[len(files)] = _h(b"rewritten verdict")
    assert twin.merkle_proof(forged, len(files))[1] != R["seal"]["merkle_root"]


# ---------------------------------------------------------------- #31 tamper test works on a copy
def test_tamper_test_runs_on_a_copy_and_only_p05_changes(R, data):
    before = _file_hashes(data)
    v = R["verdicts"]; pos = v[v["target"].notna()].iloc[0]
    res = twin.run_tampered(R, data, pos["test_id"], pos["target"], 0)              # erase the strongest hit
    assert _file_hashes(data) == before                                             # the real files are untouched
    assert res["root"] != R["seal"]["merkle_root"]
    changed = {os.path.basename(p) for p, h in res["files"].items()
               if h != R["seal"]["files"].get(os.path.join(data, os.path.basename(p)))}
    assert changed == {os.path.basename(R["data"]["ct"].attrs["path"])}            # P-05 only
    assert pos["test_id"] in set(res["changes"]["test_id"])                         # and that test's verdict moved


# ---------------------------------------------------------------- #27 / #32 the replay shows, it does not recompute
def test_twin_totals_and_feed_match_the_engine(R):
    VB = _vb(R)
    M = twin.model(R, VB)
    N = len(M["order"])
    assert M["F"]["step"].between(1, N).all() and len(M["F"]) == len(R["verdicts"])
    assert M["F"]["verdict"].value_counts().to_dict() == R["verdicts"]["final_call"].value_counts().to_dict()
    ev = M["events"]
    assert ev["step"].between(1, N).all() and ev["step"].is_monotonic_increasing
    assert (ev["icon"] == "alarm").sum() == len(R["replay"]["alarms"])             # one feed line per replay alarm
    for _, a in R["replay"]["alarms"].iterrows():                                   # ... shown at the run it fired
        assert ((ev["icon"] == "alarm") & (ev["step"] == a["step"]) & ev["text"].str.contains(str(a["level"]))).any()
    positives = R["verdicts"]["target"].notna().sum()
    assert ev["icon"].str.endswith(" positive").sum() == positives
