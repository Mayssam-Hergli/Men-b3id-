"""One entry point used by run.py, app.py, report/export.py and tests: folder -> every result."""
import pandas as pd
from .config import C, CT_MAX
from . import load, qc, rules, seal

VERDICT_COLS = ["test_id", "technical_validity", "final_call", "confidence", "evidence", "justification"]


def _merge(left, right, on, how="left"):
    """Left join that never renames columns: a column already present on the left wins (no _x/_y)."""
    if right is None or on not in right.columns:
        return left
    keep = [on] + [c for c in right.columns if c != on and c not in left.columns]
    return left.merge(right[keep].drop_duplicates(on), on=on, how=how)


def build_big(d, wide, runs_q, ic):
    """Contract 1: one row per test with run, sample, CSF, QC and one column per target Ct."""
    big = d["tests"].merge(wide, left_on=C["test"], right_index=True, how="left")
    big = _merge(big, d["runs"], C["run"])
    big = _merge(big, d.get("samples"), C["sample"])
    big = _merge(big, d.get("csf"), C["sample"])
    big = _merge(big, runs_q[[C["run"], "recomputed", "cn_hoods"]].rename(columns={"recomputed": "run_recomputed"}), C["run"])
    big = _merge(big, ic, C["test"])
    return big


def control_cts(d, kinds=None):
    """{(run, target): [(well, Ct), ...]} for every detected control signal (leak sources for the splash axis).
    A CP row whose target is not a panel target (e.g. one generic 'positive control' row) contains ALL targets:
    it is stored under the wildcard key (run, '*')."""
    from .config import CP_WORDS
    ctrl = d["controls"].copy(); ctrl[C["ct"]] = pd.to_numeric(ctrl[C["ct"]], errors="coerce")
    ctrl = ctrl[ctrl[C["ct"]] <= ctrl[C["run"]].map(load.run_thresholds(d)).fillna(CT_MAX)]
    kinds = kinds or {}
    out = {}
    for _, r in ctrl.iterrows():
        is_cp = any(w in str(r[C["ctrl_type"]]).upper() for w in CP_WORDS)
        key = r[C["t_code"]] if (r[C["t_code"]] in kinds or not is_cp) else "*"
        out.setdefault((r[C["run"]], key), []).append((r[C["well"]], r[C["ct"]]))
    return out


def run(folder, with_stats=True):
    d, issues = load.read_all(folder)
    issues += load.schema_gate(d) if d else []
    R = {"folder": folder, "issues": issues, "ok": not load.blocking(issues), "data": d}
    if not R["ok"]:
        return R
    d = load.dedupe(d)
    kinds = load.target_kinds(d); wide = load.ct_wide(d)
    runs_q = qc.audit_runs(d, kinds); ic = qc.ic_status(d, wide, kinds)
    runs_q = qc.blind_spots(runs_q, d)
    big = build_big(d, wide, runs_q, ic)
    expect = load.target_gram(d)
    v = rules.verdicts(big, kinds, wide, control_cts(d, kinds), load.ct_wells(d), expect)
    R.update(data=d, kinds=kinds, expect=expect, wide=wide, run_audit=runs_q, ic=ic, big=big, verdicts=v,
             seal=seal.seal([df.attrs["path"] for df in d.values() if df.attrs.get("path")], v[VERDICT_COLS]))
    if with_stats:
        from . import stats, replay
        R["stats"] = stats.analyse(big, v, kinds, wide, runs_q, d)
        R["replay"] = replay.replay(big, kinds, wide, R["stats"], expect)
    return R
