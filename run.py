"""python run.py <data_folder> [out_folder]  -> verdicts.csv, run_audit.csv, seal.json"""
import sys, os, json
import pandas as pd
from engine.config import C, CT_MAX
from engine import load, qc, rules, seal

def main(folder, out="outputs"):
    os.makedirs(out, exist_ok=True)
    d, probs = load.read_all(folder); probs += load.check_columns(d)
    for p in probs: print("!!", p)
    kinds = load.target_kinds(d); wide = load.ct_wide(d)
    runs_q = qc.audit_runs(d, kinds); ic = qc.ic_status(d, wide, kinds)
    big = (d["tests"].merge(wide, left_on=C["test"], right_index=True, how="left")
           .merge(d["runs"], on=C["run"], how="left")
           .merge(d["samples"], on=C["sample"], how="left")
           .merge(d["csf"], on=C["sample"], how="left")
           .merge(runs_q[[C["run"], "recomputed", "cn_hoods"]].rename(columns={"recomputed": "run_recomputed"}), on=C["run"], how="left")
           .merge(ic, on=C["test"], how="left"))
    ctrl = d["controls"].copy(); ctrl[C["ct"]] = pd.to_numeric(ctrl[C["ct"]], errors="coerce")
    ctrl = ctrl[ctrl[C["ct"]] <= CT_MAX]
    ctrl_ct = {}
    for _, r in ctrl.iterrows():
        ctrl_ct.setdefault((r[C["run"]], r[C["t_code"]]), []).append((r[C["well"]], r[C["ct"]]))
    v = rules.verdicts(big, kinds, wide, ctrl_ct)
    v[["test_id", "technical_validity", "final_call", "confidence", "evidence", "justification"]].to_csv(f"{out}/verdicts.csv", index=False)
    v.to_csv(f"{out}/verdicts_with_axes.csv", index=False); runs_q.to_csv(f"{out}/run_audit.csv", index=False)
    s = seal.seal([df.attrs["path"] for df in d.values()], v)
    json.dump(s, open(f"{out}/seal.json", "w"), indent=1)
    print(runs_q[[C["run"], "recomputed", C["declared"], "disagrees_with_lab"]].to_string(index=False))
    print(v["final_call"].value_counts().to_string()); print("Merkle root:", s["merkle_root"])

if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else "outputs")
