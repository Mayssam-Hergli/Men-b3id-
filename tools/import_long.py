"""Convert ONE long PCR table (one row per sample x target, control rows mixed in) into ALETHEIA's P-0x files.

python tools/import_long.py <workbook.xlsx | table.csv> [out_folder]
  default out_folder = the input's folder. Source column names come from engine/config.py (LONG = {...}).

Used for the workshop workbook (sheet Donnees_PCR_longues). Nothing is hard-coded: runs, samples, targets,
hoods, wells and controls are all read from the table. The original file is never modified; its SHA-256 is
written into P-00 so the seal links the converted files to their source.
"""
import os, sys, hashlib
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path: sys.path.insert(0, ROOT)
from engine.config import C, LONG, LONG_SHEET, LONG_DICT_SHEET, POSITIVE_REPORT_WORDS

RUN_COLS = ["run", "date", "panel", "operator", "cycler", "kit_lot", "ext_lot", "declared", "ct_threshold"]
SAMPLE_COLS = ["sample", "patient", "age", "dept", "fever", "headache", "neck", "immuno", "abx"]
CSF_COLS = ["sample", "appearance", "wbc", "protein", "glucose", "gram", "culture"]


def _src(df, keys):
    """Source columns present for these logical keys, renamed to the engine's column names (config C)."""
    have = [k for k in keys if LONG.get(k) in df.columns]
    return df[[LONG[k] for k in have]].rename(columns={LONG[k]: C[k] for k in have})


def read_long(path):
    if path.lower().endswith((".xlsx", ".xls")):
        x = pd.ExcelFile(path)
        sheet = LONG_SHEET if LONG_SHEET in x.sheet_names else x.sheet_names[0]
        df = pd.read_excel(path, sheet_name=sheet)
        dic = pd.read_excel(path, sheet_name=LONG_DICT_SHEET) if LONG_DICT_SHEET in x.sheet_names else None
        return df, dic, sheet
    return pd.read_csv(path, encoding="utf-8-sig"), None, None


def convert(path, out=None):
    out = out or os.path.dirname(os.path.abspath(path))
    os.makedirs(out, exist_ok=True)
    L, dic, sheet = read_long(path)
    missing = [f"{k} ({v})" for k, v in LONG.items() if v not in L.columns]
    is_ctrl = L[LONG["ctrl_type"]].notna() if LONG["ctrl_type"] in L.columns else pd.Series(False, index=L.index)
    S, K = L[~is_ctrl].copy(), L[is_ctrl].copy()

    # test = one sample on one run (composite key, so a sample re-run elsewhere stays a separate test)
    S["_test"] = S[LONG["run"]].astype(str) + "-" + S[LONG["sample"]].astype(str)

    # P-01 targets. The source has no target type, so we classify ONCE here (engine rules + reference file)
    # and write the result into the data: renamed codes (P-09 test) keep their kind and Gram morphology.
    from engine.load import target_kinds, target_gram
    targets = _src(S, ["t_code", "panel"]).drop_duplicates(C["t_code"]).reset_index(drop=True)
    kinds = target_kinds({"targets": targets}); gram = target_gram({"targets": targets})
    names = {"ic": "internal control", "virus": "virus", "bacteria": "bacteria"}
    targets[C["t_kind"]] = targets[C["t_code"]].map(lambda t: names.get(kinds.get(t), "bacteria"))
    targets[C["t_gram_sign"]] = targets[C["t_code"]].map(lambda t: (gram.get(t) or (None, None))[0])
    targets[C["t_gram_shape"]] = targets[C["t_code"]].map(lambda t: (gram.get(t) or (None, None))[1])

    # P-02 runs: run-level columns, one row per run
    runs = _src(L, RUN_COLS).drop_duplicates(C["run"]).reset_index(drop=True)

    # P-03 controls
    controls = _src(K, ["run", "ctrl_type", "well", "t_code", "ct", "detection", "ctrl_hood"]).reset_index(drop=True)

    # P-04 tests: one row per (run, sample). Well = the well used by most targets of that sample.
    g = S.groupby("_test", sort=False)
    tests = pd.DataFrame({
        C["test"]: list(g.groups.keys()),
        C["run"]: g[LONG["run"]].first().values,
        C["sample"]: g[LONG["sample"]].first().values,
        C["well"]: g[LONG["well"]].agg(lambda s: s.mode().iloc[0] if len(s.mode()) else None).values,
        C["hood"]: g[LONG["hood"]].first().values if LONG["hood"] in S else None,
    })
    if LONG.get("reported") in S:
        rep = S[LONG["reported"]].astype(str).str.lower()
        pos = rep.map(lambda x: any(w in x for w in POSITIVE_REPORT_WORDS)).groupby(S["_test"]).any()
        tests[C["reported"]] = tests[C["test"]].map(pos).map({True: "positive", False: "negative"})
    if LONG.get("result_status") in S:
        tests[C["result_status"]] = g[LONG["result_status"]].agg(lambda s: " / ".join(sorted(set(map(str, s.dropna()))))).values
    tests[C["retest_of"]] = None

    # P-05 Ct (long): one row per test x target, keeping the target's own well (needed for the splash axis)
    ct = S.rename(columns={"_test": C["test"]})
    ct = pd.concat([ct[[C["test"]]], _src(S, ["t_code", "ct", "well", "detection"])], axis=1).reset_index(drop=True)

    # P-06 samples / P-07 CSF
    samples = _src(S, SAMPLE_COLS).drop_duplicates(C["sample"]).reset_index(drop=True)
    csf = _src(S, CSF_COLS).drop_duplicates(C["sample"]).reset_index(drop=True)

    # P-00 dictionary + provenance
    sha = hashlib.sha256(open(path, "rb").read()).hexdigest()
    prov = [{"file": "SOURCE", "column": os.path.basename(path), "description": f"sheet={sheet}; sha256={sha}"},
            {"file": "SOURCE", "column": "converter", "description": "tools/import_long.py (column map: engine/config.py LONG)"}]
    d0 = pd.DataFrame(prov)
    if dic is not None and dic.shape[1] >= 2:
        d0 = pd.concat([d0, pd.DataFrame({"file": "source", "column": dic.iloc[:, 0].astype(str), "description": dic.iloc[:, 1].astype(str)})])

    files = {"P-00_data_dictionary.csv": d0, "P-01_targets.csv": targets, "P-02_runs.csv": runs,
             "P-03_run_controls.csv": controls, "P-04_tests.csv": tests, "P-05_ct_results.csv": ct,
             "P-06_samples.csv": samples, "P-07_csf_lab.csv": csf}
    for name, df in files.items():
        df.to_csv(os.path.join(out, name), index=False, encoding="utf-8-sig")
    print(f"source: {os.path.basename(path)} [{sheet}] sha256 {sha[:16]}…")
    for name, df in files.items():
        print(f"  {name:28s} {df.shape[0]:4d} rows  {list(df.columns)}")
    if missing:
        print("  columns NOT found in the source (logical (source)):", ", ".join(missing))
    print("  no lab log (P-08) and no family name in this source: those parts of the analysis are skipped.")
    return out


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    convert(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else None)
