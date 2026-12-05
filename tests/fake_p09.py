"""Fake P-09: prove nothing is hard-coded.

python tests/fake_p09.py <dataset_folder> [out_folder]
  1. renames EVERY hood / operator / thermocycler / lot / run / test / sample / target / department / family
     with random tokens (consistently across all files),
  2. shuffles the rows and the column order of every file,
  3. runs the full pipeline on both folders,
  4. checks that every test gets the same verdict and the top suspect is the same (up to renaming).
"""
import os, sys, shutil, glob
from collections import Counter
import numpy as np, pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path: sys.path.insert(0, ROOT)
from engine.config import C, FILES
from engine import pipeline

# (logical column, rename family). Same family = same mapping, e.g. setup hood and CN hood.
RENAME = [("run", "run"), ("test", "test"), ("retest_of", "test"), ("sample", "sample"),
          ("hood", "hood"), ("ctrl_hood", "hood"), ("operator", "operator"), ("cycler", "cycler"),
          ("kit_lot", "kit_lot"), ("ext_lot", "ext_lot"), ("t_code", "target"), ("dept", "dept"),
          ("family", "family")]
FACTOR_FAMILY = {"hood": "hood", "operator": "operator", "cycler": "cycler", "kit_lot": "kit_lot",
                 "ext_lot": "ext_lot", "dept": "dept"}
PREFIX = {"run": "q", "test": "t", "sample": "s", "hood": "h", "operator": "o", "cycler": "m",
          "kit_lot": "k", "ext_lot": "e", "target": "g", "dept": "d", "family": "f"}


def anonymise(src, dst, seed=2026):
    """Write a renamed + shuffled copy of `src` into `dst`. Returns {family: {old: new}}."""
    rng = np.random.default_rng(seed)
    os.makedirs(dst, exist_ok=True)
    frames = {}
    for tag in list(FILES.values()) + ["P-00"]:
        for f in glob.glob(os.path.join(src, f"{tag}*.csv")):
            frames[os.path.basename(f)] = pd.read_csv(f, encoding="utf-8-sig", dtype=str, keep_default_na=False)
    maps = {}
    for logical, fam in RENAME:                                   # collect every value of each family
        col = C[logical]
        vals = set()
        for df in frames.values():
            if col in df.columns: vals |= {v for v in df[col] if str(v).strip() != ""}
        maps.setdefault(fam, set()).update(vals)
    for fam, vals in list(maps.items()):                          # random, unique, meaning-free tokens
        vals = sorted(vals); perm = rng.permutation(len(vals))
        maps[fam] = {v: f"{PREFIX[fam]}{9000 + int(i):05d}" for v, i in zip(vals, perm)}
    for name, df in frames.items():
        for logical, fam in RENAME:
            col = C[logical]
            if col in df.columns:
                df[col] = df[col].map(lambda v: maps[fam].get(v, v))
        df = df.sample(frac=1, random_state=int(rng.integers(1 << 31))).reset_index(drop=True)
        df = df[list(rng.permutation(df.columns))]
        df.to_csv(os.path.join(dst, name), index=False, encoding="utf-8-sig")
    return maps


def compare(src, dst, maps):
    A, B = pipeline.run(src), pipeline.run(dst)
    assert A["ok"] and B["ok"], "schema gate failed"
    va = A["verdicts"].set_index("test_id"); vb = B["verdicts"].set_index("test_id")
    va.index = va.index.map(lambda t: maps["test"].get(t, t))
    vb = vb.loc[va.index]
    report = {
        "n_tests": (len(va), len(vb)),
        "final_call_dist": (dict(Counter(va["final_call"])), dict(Counter(vb["final_call"]))),
        "per_test_final_call_match": float((va["final_call"] == vb["final_call"]).mean()),
        "per_test_validity_match": float((va["technical_validity"] == vb["technical_validity"]).mean()),
        "per_test_confidence_match": float(np.isclose(va["confidence"], vb["confidence"]).mean()),
    }
    ta, tb = A["stats"]["top"], B["stats"]["top"]
    if ta is not None:
        fam = FACTOR_FAMILY.get(ta[0])
        ta = (ta[0], maps[fam].get(ta[1], ta[1]) if fam else ta[1])
    report["top_suspect"] = (ta, tb)
    report["top_label"] = (A["stats"]["suspects"].iloc[0]["label"], B["stats"]["suspects"].iloc[0]["label"])
    report["run_status_dist"] = (dict(Counter(A["run_audit"]["recomputed"])), dict(Counter(B["run_audit"]["recomputed"])))
    return report


def check(report):
    assert report["n_tests"][0] == report["n_tests"][1]
    assert report["final_call_dist"][0] == report["final_call_dist"][1], report["final_call_dist"]
    assert report["per_test_final_call_match"] == 1.0, report
    assert report["per_test_validity_match"] == 1.0, report
    assert report["per_test_confidence_match"] == 1.0, report
    assert report["top_suspect"][0] == report["top_suspect"][1], report["top_suspect"]
    assert report["top_label"][0] == report["top_label"][1]
    assert report["run_status_dist"][0] == report["run_status_dist"][1]


def main(src, dst=None):
    dst = dst or os.path.join(ROOT, "outputs", "fake_p09_" + os.path.basename(os.path.normpath(src)))
    shutil.rmtree(dst, ignore_errors=True)
    maps = anonymise(src, dst)
    rep = compare(src, dst, maps)
    for k, v in rep.items(): print(f"{k:28s} {v}")
    check(rep)
    print("FAKE P-09 PASSED: verdicts and top suspect unchanged after renaming + shuffling.")
    return rep


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "fake_data"), sys.argv[2] if len(sys.argv) > 2 else None)
