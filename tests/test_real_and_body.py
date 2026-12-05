"""Body axis (Gram concordance, contradicted negatives), long-table adapter, and the real workshop data if present."""
import os, glob, shutil
import pandas as pd, pytest
from engine import pipeline, qc
from engine.rules import read_gram, gram_check, clinical
from engine.config import C
from tests.fake_p09 import anonymise, compare, check

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REAL = os.path.join(ROOT, "data", "real")
XLSX = sorted(glob.glob(os.path.join(REAL, "*.xlsx")))
HAS_REAL = bool(glob.glob(os.path.join(REAL, "P-04*.csv")))


@pytest.mark.parametrize("text,expected", [
    ("Cocci Gram positif", ("positive", "cocci")), ("Bacilles Gram négatif", ("negative", "bacilli")),
    ("Diplocoques Gram négatif", ("negative", "cocci")), ("cocci GN", ("negative", "cocci")), ("GPC", ("positive", "cocci")),
    ("Aucun germe vu", None), ("Non réalisé", None), ("", None), (float("nan"), None)])
def test_read_gram(text, expected):
    assert read_gram(text) == expected


def test_gram_concordance():
    expect = {"T": ("negative", "cocci")}
    row = lambda g: {C["gram"]: g}
    assert gram_check(row("Diplocoques Gram négatif"), "T", "bacteria", expect) == "concordant"
    assert gram_check(row("Cocci Gram positif"), "T", "bacteria", expect) == "discordant"
    assert gram_check(row("Cocci Gram positif"), "UNKNOWN", "bacteria", expect) == "organisms"   # no reference: old rule
    assert gram_check(row("Cocci Gram positif"), "V", "virus", expect) == "bacteria_seen"
    assert gram_check(row("Aucun germe vu"), "T", "bacteria", expect) == "none"
    # a discordant Gram is NOT counted as an infection sign
    assert not clinical(row("Cocci Gram positif"), "bacteria", "T", expect)["gram_organisms"]


@pytest.mark.parametrize("raw,norm", [("Validé", "VALID"), ("VALID", "VALID"), ("INVALID", "INVALID"),
                                      ("Invalidé", "INVALID"), ("À vérifier", "UNDECIDED"), ("", "UNDECIDED")])
def test_declared_status_any_language(raw, norm):
    assert qc.normalise_declared(raw) == norm


@pytest.mark.skipif(not XLSX, reason="no workbook in data/real")
def test_long_table_adapter(tmp_path):
    from tools.import_long import convert
    convert(XLSX[0], str(tmp_path))
    R = pipeline.run(str(tmp_path), with_stats=False)
    assert R["ok"] and len(R["verdicts"]) == len(R["data"]["tests"])
    t = R["data"]["targets"]
    assert {"internal control", "virus", "bacteria"} <= set(t[C["t_kind"]])


@pytest.mark.skipif(not HAS_REAL, reason="no converted P-0x files in data/real")
def test_real_data_rules():
    R = pipeline.run(REAL)
    v = R["verdicts"].merge(R["big"][[C["test"], C["gram"], C["culture"]]], left_on="test_id", right_on=C["test"])
    # a PCR negative on a valid run whose culture is positive is never 'reliable'
    neg = v[v["target"].isna() & (v["technical_validity"] == "VALID")]
    pos_culture = neg[neg[C["culture"]].astype(str).str.lower().str.startswith("posit")]
    assert (pos_culture["final_call"] != "NEGATIVE_RELIABLE").all()
    # a positive whose Gram contradicts the target is never confirmed
    assert (v.loc[v["independent_flag"].isin(["gram_discordant", "bacteria_on_gram_viral"]), "final_call"] != "CONFIRMED_POSITIVE").all()
    # runs whose CP failed or CN lit up are recomputed INVALID
    q = R["run_audit"]
    assert (q.loc[~q["cp_ok"] | ~q["cn_ok"], "recomputed"] == "INVALID").all()


@pytest.mark.skipif(not HAS_REAL, reason="no converted P-0x files in data/real")
def test_real_data_invariance(tmp_path):
    maps = anonymise(REAL, str(tmp_path / "p09_real"))
    check(compare(REAL, str(tmp_path / "p09_real"), maps))
