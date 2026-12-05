"""Controls audit: recompute run status from CP/CN; per-sample IC rule."""
import numpy as np, pandas as pd
from .config import (C, CT_MAX, IC_K_MAD, IC_MAD_FLOOR, CP_WORDS, CN_WORDS, DECLARED_VALID_WORDS,
                     DECLARED_INVALID_WORDS)
from .load import run_thresholds


def normalise_declared(v):
    """The lab's declared status in any language -> VALID / INVALID / UNDECIDED ('À vérifier', empty, ...)."""
    x = str(v).strip().lower()
    if not x or x == "nan": return "UNDECIDED"
    if any(w in x for w in DECLARED_INVALID_WORDS): return "INVALID"      # checked first: 'invalid' contains 'valid'
    if any(w in x for w in DECLARED_VALID_WORDS): return "VALID"
    return "UNDECIDED"


def audit_runs(d, kinds):
    ctrl = d["controls"].copy()
    ctrl[C["ct"]] = pd.to_numeric(ctrl[C["ct"]], errors="coerce")
    limit = ctrl[C["run"]].map(run_thresholds(d)).fillna(CT_MAX)            # per-run threshold if the data has one
    det = ctrl[C["ct"]].notna() & (ctrl[C["ct"]] <= limit)
    typ = ctrl[C["ctrl_type"]].astype(str).str.upper()
    rows = []
    groups = dict(list(ctrl.groupby(C["run"])))
    for run in d["runs"][C["run"]].unique():                    # every run, even one with no control rows
        g = groups.get(run)
        if g is None:
            rows.append({C["run"]: run, "cp_ok": False, "cn_ok": False, "recomputed": "NO_CONTROLS",
                         "cn_hoods": [], "cp_failed": [], "cn_detected": []}); continue
        gi = g.index
        cp = gi[typ[gi].str.contains("|".join(CP_WORDS))]
        cn = gi[typ[gi].str.contains("|".join(CN_WORDS))]
        is_ic = g[C["t_code"]].map(kinds).eq("ic")
        cp_t, cn_t = cp[~is_ic[cp].values], cn[~is_ic[cn].values]          # IC is not judged on controls
        cp_ok = bool(det[cp_t].all()) if len(cp) else False                 # every CP target must light up
        cn_ok = not bool(det[cn_t].any()) if len(cn) else False             # no CN target may light up
        hood = g.loc[cn, C["ctrl_hood"]].dropna().unique().tolist() if C["ctrl_hood"] in g else []
        rows.append({C["run"]: run, "cp_ok": cp_ok, "cn_ok": cn_ok,
                     "recomputed": "VALID" if cp_ok and cn_ok else "INVALID", "cn_hoods": hood,
                     "cp_failed": sorted(map(str, g.loc[cp_t[~det[cp_t].values], C["t_code"]])),
                     "cn_detected": sorted(map(str, g.loc[cn_t[det[cn_t].values], C["t_code"]]))})
    q = pd.DataFrame(rows)
    if C["declared"] in d["runs"]:
        q = q.merge(d["runs"][[C["run"], C["declared"]]], on=C["run"], how="left")
        q["declared_norm"] = q[C["declared"]].map(normalise_declared)
        # disagreement only when the lab took a position; 'to check' is flagged separately
        q["disagrees_with_lab"] = q["declared_norm"].isin(["VALID", "INVALID"]) & (q["declared_norm"] != q["recomputed"])
        q["lab_undecided"] = q["declared_norm"] == "UNDECIDED"
    else:
        q[C["declared"]], q["declared_norm"], q["disagrees_with_lab"], q["lab_undecided"] = None, "UNDECIDED", False, True
    return q

def blind_spots(runs_q, d):
    """CN only proves ITS OWN hood stayed clean. Samples set up in another hood = blind spot."""
    t = d["tests"]
    sample_hoods = t.groupby(C["run"])[C["hood"]].apply(lambda s: sorted(s.dropna().astype(str).unique()))
    q = runs_q.copy()
    q["sample_hoods"] = q[C["run"]].map(sample_hoods).apply(lambda x: x if isinstance(x, list) else [])
    q["uncovered_hoods"] = [[h for h in sh if h not in [str(c) for c in cn]] for sh, cn in zip(q["sample_hoods"], q["cn_hoods"])]
    q["blind_spot"] = q["uncovered_hoods"].map(bool)
    q["n_tests"] = q[C["run"]].map(t.groupby(C["run"]).size()).fillna(0).astype(int)
    if C["date"] in d["runs"]:
        q = q.merge(d["runs"][[C["run"], C["date"]]], on=C["run"], how="left")
    return q


def ic_status(d, wide, kinds):
    """Our rule: IC late if > run median + k*MAD (MAD floored). Missing IC -> not validatable."""
    ic_cols = [c for c in wide.columns if kinds.get(c) == "ic"]
    t = d["tests"][[C["test"], C["run"]]].set_index(C["test"])
    ic = wide[ic_cols].min(axis=1) if ic_cols else pd.Series(np.nan, index=wide.index)
    t["ic_ct"] = ic.reindex(t.index)
    out = []
    for run, g in t.groupby(C["run"]):
        med = g["ic_ct"].median(); mad = max((g["ic_ct"] - med).abs().median(), IC_MAD_FLOOR)
        lim = med + IC_K_MAD * mad
        for tid, v in g["ic_ct"].items():
            s = "MISSING" if pd.isna(v) else ("LATE" if v > lim else "OK")
            out.append({C["test"]: tid, "ic_ct": v, "ic_limit": round(lim, 2), "ic_status": s})
    return pd.DataFrame(out)
