"""Controls audit: recompute run status from CP/CN; per-sample IC rule."""
import numpy as np, pandas as pd
from .config import C, CT_MAX, IC_K_MAD, IC_MAD_FLOOR

def audit_runs(d, kinds):
    ctrl = d["controls"].copy()
    ctrl[C["ct"]] = pd.to_numeric(ctrl[C["ct"]], errors="coerce")
    det = ctrl[C["ct"]].notna() & (ctrl[C["ct"]] <= CT_MAX)
    typ = ctrl[C["ctrl_type"]].astype(str).str.upper()
    rows = []
    for run, g in ctrl.groupby(C["run"]):
        gi = g.index
        cp = gi[typ[gi].str.contains("CP|POS")]
        cn = gi[typ[gi].str.contains("CN|NEG")]
        is_ic = g[C["t_code"]].map(kinds).eq("ic") if C["t_code"] in g else pd.Series(False, index=gi)
        cp_ok = bool(det[cp[~is_ic[cp].values]].all()) if len(cp) else False
        cn_ok = not bool(det[cn[~is_ic[cn].values]].any()) if len(cn) else False
        hood = g.loc[cn, C["ctrl_hood"]].dropna().unique().tolist() if C["ctrl_hood"] in g else []
        rows.append({C["run"]: run, "cp_ok": cp_ok, "cn_ok": cn_ok,
                     "recomputed": "VALID" if cp_ok and cn_ok else "INVALID", "cn_hoods": hood})
    q = pd.DataFrame(rows).merge(d["runs"][[C["run"], C["declared"]]], on=C["run"], how="left")
    q["disagrees_with_lab"] = q["recomputed"].str.upper() != q[C["declared"]].astype(str).str.upper()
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
