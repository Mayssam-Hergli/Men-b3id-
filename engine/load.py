"""Minimal loader so Mayssam is not blocked. Youssef owns the full schema gate."""
import glob, os
import pandas as pd
from .config import FILES, C, CT_MAX

def read_all(folder):
    out, problems = {}, []
    for k, tag in FILES.items():
        f = sorted(glob.glob(os.path.join(folder, f"{tag}*.csv")))
        if not f: problems.append(f"missing file {tag}"); continue
        out[k] = pd.read_csv(f[0], encoding="utf-8-sig")
        out[k].attrs["path"] = f[0]
    return out, problems

def check_columns(d):
    need = {"runs": ["run", "date"], "tests": ["test", "run", "sample", "well", "hood"],
            "ct": ["test", "t_code", "ct"], "csf": ["sample"], "samples": ["sample"]}
    return [f"{t}: missing column '{C[c]}' ({c})" for t, cs in need.items() if t in d
            for c in cs if C[c] not in d[t].columns]

def ct_wide(d):
    ct = d["ct"].copy(); ct[C["ct"]] = pd.to_numeric(ct[C["ct"]], errors="coerce")
    ct.loc[ct[C["ct"]] > CT_MAX, C["ct"]] = float("nan")
    return ct.pivot_table(index=C["test"], columns=C["t_code"], values=C["ct"], aggfunc="min")

def target_kinds(d):
    """bacteria / virus / ic per target, read from P-01 (never hard-coded)."""
    t = d["targets"]; kinds = {}
    for _, r in t.iterrows():
        txt = " ".join(str(r.get(c, "")) for c in [C["t_kind"], C["t_panel"], C["t_code"]]).lower()
        kinds[r[C["t_code"]]] = ("ic" if ("internal" in txt or txt.split()[-1] in ("ic",) or "control" in txt)
                                 else "virus" if ("vir" in txt or "v1" in txt or "v2" in txt) else "bacteria")
    return kinds
