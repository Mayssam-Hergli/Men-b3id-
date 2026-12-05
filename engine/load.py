"""Load the P-0x CSVs and run the SCHEMA GATE: files, columns, types, duplicate keys, orphan joins, retests.
Every problem becomes a human-readable issue dict: {level, file, check, message}.
level: ERROR (pipeline cannot run: missing file/column) / WARN (repaired or tolerated; a result may be
affected, e.g. a test whose run is unknown becomes NOT_VALIDATABLE) / INFO."""
import glob, os, re
import pandas as pd
from .config import (FILES, FILE_LABEL, OPTIONAL_FILES, C, CT_MAX, REQUIRED, RECOMMENDED, TYPES, KEYS, JOINS,
                     NOT_DETECTED_WORDS)


def _issue(level, file, check, message):
    return {"level": level, "file": FILE_LABEL.get(file, file), "check": check, "message": message}


def read_all(folder):
    """Read every P-0x file found in `folder`. Returns (dict of DataFrames, issues)."""
    out, issues = {}, []
    for k, tag in FILES.items():
        f = sorted(glob.glob(os.path.join(folder, f"{tag}*.csv")))
        if not f:
            if k == "dictionary": continue                       # P-00 is documentation only
            lvl = "WARN" if k in OPTIONAL_FILES else "ERROR"
            issues.append(_issue(lvl, k, "file", f"file {tag}*.csv not found in {folder}"))
            continue
        if len(f) > 1:
            issues.append(_issue("WARN", k, "file", f"{len(f)} files match {tag}*.csv; using {os.path.basename(f[0])}"))
        try:
            out[k] = pd.read_csv(f[0], encoding="utf-8-sig")
        except Exception as e:                                   # unreadable file is a hard stop
            issues.append(_issue("ERROR", k, "file", f"cannot read {os.path.basename(f[0])}: {e}"))
            continue
        out[k].columns = [str(c).strip() for c in out[k].columns]
        out[k].attrs["path"] = f[0]
    return out, issues


def _well_ok(v):
    return bool(re.match(r"^\s*[A-Za-z]?\d+\s*$", str(v)))


def schema_gate(d):
    """All structural checks. Never modifies the data."""
    issues = []
    # 1. columns
    for t, cols in REQUIRED.items():
        if t not in d: continue
        for c in cols:
            if C[c] not in d[t].columns:
                issues.append(_issue("ERROR", t, "column", f"required column '{C[c]}' ({c}) is missing; edit engine/config.py"))
        for c in RECOMMENDED.get(t, []):
            if C[c] not in d[t].columns:
                issues.append(_issue("WARN", t, "column", f"column '{C[c]}' ({c}) not found: the related evidence axis / factor is skipped"))
    # 2. types (only non-empty cells are checked: empty = not detected / not filled, per the brief)
    for t, df in d.items():
        for logical, kind in TYPES.items():
            col = C[logical]
            if col not in df.columns: continue
            s = df[col].dropna()
            s = s[s.astype(str).str.strip() != ""]
            if kind == "numeric":
                bad = s[pd.to_numeric(s, errors="coerce").isna()]
            elif kind == "date":
                bad = s[pd.to_datetime(s, errors="coerce").isna()]
            else:
                bad = s[~s.map(_well_ok)]
            if len(bad):
                issues.append(_issue("WARN", t, "type", f"'{col}': {len(bad)} value(s) are not {kind} (e.g. {list(bad.astype(str).unique()[:3])}); treated as empty"))
        if C["ct"] in df.columns and t in ("ct", "controls"):
            v = pd.to_numeric(df[C["ct"]], errors="coerce")
            if (v < 0).any():
                issues.append(_issue("WARN", t, "range", f"'{C['ct']}': {(v < 0).sum()} negative Ct value(s)"))
            if (v > CT_MAX).any():
                issues.append(_issue("INFO", t, "range", f"'{C['ct']}': {(v > CT_MAX).sum()} Ct value(s) > {CT_MAX:g} read as NOT detected (lab rule)"))
    # 3. duplicate keys
    for t, keys in KEYS.items():
        if t not in d or any(C[k] not in d[t].columns for k in keys): continue
        cols = [C[k] for k in keys]
        dup = d[t][d[t].duplicated(cols, keep=False)]
        if len(dup):
            ex = dup[cols].astype(str).agg(" / ".join, axis=1).unique()[:3]
            issues.append(_issue("WARN", t, "duplicate key",
                                 f"{dup[cols].drop_duplicates().shape[0]} duplicated {'+'.join(cols)} (e.g. {list(ex)}); first row kept"))
    # 4. orphan joins
    for child, ccol, parent, pcol in JOINS:
        if child not in d or parent not in d: continue
        a, b = C[ccol], C[pcol]
        if a not in d[child].columns or b not in d[parent].columns: continue
        orphans = set(d[child][a].dropna()) - set(d[parent][b].dropna())
        if orphans:
            issues.append(_issue("WARN", child, "join", f"{len(orphans)} '{a}' value(s) have no match in {FILE_LABEL[parent]} (e.g. {sorted(map(str, orphans))[:3]})"))
    if "tests" in d and "ct" in d and C["test"] in d["tests"] and C["test"] in d["ct"]:
        no_ct = set(d["tests"][C["test"]]) - set(d["ct"][C["test"]])
        if no_ct:
            issues.append(_issue("WARN", "tests", "join", f"{len(no_ct)} test(s) have no Ct row at all (e.g. {sorted(map(str, no_ct))[:3]}): NOT_VALIDATABLE"))
    if "runs" in d and "controls" in d and C["run"] in d["controls"]:
        no_ctrl = set(d["runs"][C["run"]]) - set(d["controls"][C["run"]])
        if no_ctrl:
            issues.append(_issue("WARN", "runs", "join", f"{len(no_ctrl)} run(s) have no CP/CN rows (e.g. {sorted(map(str, no_ctrl))[:3]})"))
    # 4b. the lab's detected/not-detected flag must agree with the Ct (Ct present <=> detected)
    for t in ("ct", "controls"):
        df = d.get(t)
        if df is None or C["detection"] not in df.columns or C["ct"] not in df.columns: continue
        has_ct = pd.to_numeric(df[C["ct"]], errors="coerce").notna()
        said_no = df[C["detection"]].astype(str).str.lower().map(lambda x: any(w in x for w in NOT_DETECTED_WORDS))
        bad = (has_ct & said_no) | (~has_ct & ~said_no & df[C["detection"]].notna())
        issues.append(_issue("WARN" if bad.any() else "INFO", t, "consistency",
                             f"'{C['detection']}' disagrees with the Ct on {int(bad.sum())} row(s)" if bad.any()
                             else f"'{C['detection']}' agrees with the Ct on all {len(df)} rows"))
    if "runs" in d and C["ct_threshold"] in d["runs"].columns:
        thr = pd.to_numeric(d["runs"][C["ct_threshold"]], errors="coerce").dropna().unique()
        issues.append(_issue("INFO", "runs", "threshold", f"per-run Ct threshold read from the data: {sorted(thr)} (default rule {CT_MAX:g} not used)"))
    # 5. retest links: must point to an existing, different test of the SAME sample (brief, P-04)
    t = d.get("tests")
    if t is not None and C["retest_of"] in t.columns and C["test"] in t.columns:
        rt = t[t[C["retest_of"]].notna() & (t[C["retest_of"]].astype(str).str.strip() != "")]
        idx = t.drop_duplicates(C["test"]).set_index(C["test"])
        for _, r in rt.iterrows():
            o = r[C["retest_of"]]
            if o == r[C["test"]]:
                issues.append(_issue("WARN", "tests", "retest", f"test {r[C['test']]} is marked as a retest of itself"))
            elif o not in idx.index:
                issues.append(_issue("WARN", "tests", "retest", f"test {r[C['test']]} retests unknown test {o}"))
            elif C["sample"] in idx.columns and idx.at[o, C["sample"]] != r[C["sample"]]:
                issues.append(_issue("WARN", "tests", "retest", f"test {r[C['test']]} retests {o} but sample differs ({r[C['sample']]} vs {idx.at[o, C['sample']]})"))
        if len(rt):
            issues.append(_issue("INFO", "tests", "retest", f"{len(rt)} retest link(s) found and checked"))
    if not any(i["level"] == "ERROR" for i in issues):
        issues.append(_issue("INFO", "all", "summary", "schema gate passed: " + ", ".join(f"{FILE_LABEL[k]} {len(v)} rows" for k, v in d.items())))
    return issues


def blocking(issues):
    return [i for i in issues if i["level"] == "ERROR"]


def dedupe(d):
    """After the gate: keep the first row per key so a duplicate cannot multiply verdict rows."""
    for t, keys in KEYS.items():
        if t in d and all(C[k] in d[t].columns for k in keys):
            path = d[t].attrs.get("path")
            d[t] = d[t].drop_duplicates([C[k] for k in keys], keep="first").reset_index(drop=True)
            d[t].attrs["path"] = path
    return d


def check_columns(d):   # kept for backwards compatibility with the starter
    return [i["message"] for i in schema_gate(d) if i["check"] == "column" and i["level"] == "ERROR"]


def target_gram(d):
    """{target: (sign, shape)} expected Gram morphology: P-01 columns first (data), else the reference file."""
    from .reference import lookup
    t = d["targets"]; out = {}
    for _, r in t.iterrows():
        code = r[C["t_code"]]
        sign = str(r.get(C["t_gram_sign"], "") or "").strip().lower() if C["t_gram_sign"] in t.columns else ""
        shape = str(r.get(C["t_gram_shape"], "") or "").strip().lower() if C["t_gram_shape"] in t.columns else ""
        sign, shape = ("" if sign == "nan" else sign), ("" if shape == "nan" else shape)
        if not (sign or shape) and not (C["t_gram_sign"] in t.columns or C["t_gram_shape"] in t.columns):
            ref = lookup(code)
            sign, shape = (ref["gram_sign"], ref["gram_shape"]) if ref else ("", "")
        if sign or shape:
            out[code] = (sign or None, shape or None)
    return out


def run_thresholds(d):
    """Detection threshold per run: the data's own column if present (e.g. 40), else the lab rule CT_MAX (45)."""
    r = d["runs"]
    thr = pd.to_numeric(r[C["ct_threshold"]], errors="coerce") if C["ct_threshold"] in r.columns else pd.Series(float("nan"), index=r.index)
    return pd.Series(thr.fillna(CT_MAX).values, index=r[C["run"]].values)


def ct_wide(d):
    """One row per test, one column per target; a Ct above its run's threshold counts as NOT detected."""
    ct = d["ct"].copy(); ct[C["ct"]] = pd.to_numeric(ct[C["ct"]], errors="coerce")
    run_of = d["tests"].drop_duplicates(C["test"]).set_index(C["test"])[C["run"]]
    limit = ct[C["test"]].map(run_of).map(run_thresholds(d)).fillna(CT_MAX)
    ct.loc[ct[C["ct"]] > limit, C["ct"]] = float("nan")
    return ct.pivot_table(index=C["test"], columns=C["t_code"], values=C["ct"], aggfunc="min")


def ct_wells(d):
    """{(test, target): well} when P-05 carries a well per target (some plates put each mix in its own row)."""
    ct = d["ct"]
    if C["well"] not in ct.columns:
        return {}
    w = ct.dropna(subset=[C["well"]])
    return {(t, g): str(x) for t, g, x in zip(w[C["test"]], w[C["t_code"]], w[C["well"]])}


def target_kinds(d):
    """bacteria / virus / ic per target, read from P-01 (never hard-coded).
    1) the type column alone decides when it is explicit; 2) otherwise words in type + panel + code (config vocabularies)."""
    from .config import IC_WORDS, VIRUS_WORDS, BACTERIA_WORDS
    def classify(txt, code):
        if any(w in txt for w in IC_WORDS) or re.match(r"^ic([^a-z]|$)", code): return "ic"
        if any(w in txt for w in VIRUS_WORDS): return "virus"
        if any(w in txt for w in BACTERIA_WORDS): return "bacteria"
        return None
    from .reference import lookup
    t = d["targets"]; kinds = {}
    for _, r in t.iterrows():
        code = str(r[C["t_code"]]).strip().lower()
        kind = classify(str(r.get(C["t_kind"], "")).lower(), code) if C["t_kind"] in t.columns else None
        if kind is None and classify(code, code) == "ic":
            kind = "ic"
        if kind is None and lookup(code) and lookup(code)["kind"] in ("bacteria", "virus"):
            kind = lookup(code)["kind"]                  # optional reference file (species knowledge)
        if kind is None:
            txt = " ".join(str(r.get(c, "")) for c in [C["t_kind"], C["t_panel"], C["t_code"]]).lower()
            kind = classify(txt, code) or "bacteria"
        kinds[r[C["t_code"]]] = kind
    return kinds
