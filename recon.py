"""ALETHEIA - recon v0. Usage:  python recon.py <folder_with_P-0x_csvs>
Prints: file shapes + columns, run controls, every detected target with full context,
and a pattern table per suspect (hood, operator, cycler, lots, well, date, department).
Column names follow the brief; if one is missing, the script tells you which."""
import sys, glob, os
import pandas as pd

d = sys.argv[1] if len(sys.argv) > 1 else "."
pd.set_option("display.width", 250); pd.set_option("display.max_columns", 60); pd.set_option("display.max_rows", 300)

def load(tag):
    f = glob.glob(os.path.join(d, f"{tag}*.csv"))
    if not f: print(f"!! missing {tag}"); return None
    df = pd.read_csv(f[0], encoding="utf-8-sig")
    print(f"\n=== {os.path.basename(f[0])} {df.shape}\n{list(df.columns)}")
    return df

P = {t: load(t) for t in ["P-00", "P-01", "P-02", "P-03", "P-04", "P-05", "P-06", "P-07", "P-08"]}
targets, runs, ctrl, tests, ct, samples, csf, log = (P[k] for k in ["P-01","P-02","P-03","P-04","P-05","P-06","P-07","P-08"])

print("\n\n######## 1. RUNS (declared status, operator, cycler, lots)\n", runs)
print("\n######## 2. RUN CONTROLS (CP/CN per run - check CN hood vs sample hoods)\n", ctrl)

# --- one big table: one row per (test, detected target)
ct = ct.copy(); ct["ct"] = pd.to_numeric(ct["ct"], errors="coerce")
det = ct[ct["ct"].notna() & (ct["ct"] <= 45)]
big = (det.merge(tests, on="test_id", how="left")
          .merge(runs, on="run_id", how="left", suffixes=("", "_run"))
          .merge(samples, on="sample_id", how="left", suffixes=("", "_s"))
          .merge(csf, on="sample_id", how="left", suffixes=("", "_csf")))
if targets is not None and "target_code" in targets.columns:
    big = big.merge(targets, on="target_code", how="left", suffixes=("", "_tgt"))

is_ic = big["target_code"].astype(str).str.contains("IC|internal", case=False, regex=True)
print("\n\n######## 3. INTERNAL CONTROL Ct distribution (late IC = weak negatives)")
print(big[is_ic].groupby("run_id")["ct"].describe())

pos = big[~is_ic].sort_values(["run_date" if "run_date" in big else "run_id", "run_id"])
print(f"\n\n######## 4. EVERY DETECTED TARGET ({len(pos)} rows) - read these by hand")
print(pos.to_string())
pos.to_csv("recon_positives.csv", index=False)

print("\n\n######## 5. PATTERN TABLES - where do positives concentrate?")
alltests = (tests.merge(runs, on="run_id", how="left", suffixes=("", "_run"))
                 .merge(samples, on="sample_id", how="left", suffixes=("", "_s")))
alltests["has_pos"] = alltests["test_id"].isin(pos["test_id"])
for col in alltests.columns:
    if any(k in col.lower() for k in ["hood", "operator", "cycler", "thermo", "lot", "well", "date", "service", "dept", "panel"]):
        t = alltests.groupby(col)["has_pos"].agg(n="size", positives="sum")
        t["rate"] = (t["positives"] / t["n"]).round(2)
        print(f"\n--- {col}\n{t}")

print("\n\n######## 6. RETESTS (positive first, negative on retest?)")
if "retest_of_test_id" in tests.columns:
    r = tests[tests["retest_of_test_id"].notna()][["test_id", "retest_of_test_id", "sample_id", "run_id"]]
    r["orig_pos"] = r["retest_of_test_id"].isin(pos["test_id"]); r["retest_pos"] = r["test_id"].isin(pos["test_id"])
    print(r)

print("\n\n######## 7. SAME FAMILY NAME (cluster question)")
fam = [c for c in samples.columns if "name" in c.lower() or "nom" in c.lower()]
if fam:
    f = fam[0]; dup = samples[samples.duplicated(f, keep=False)].sort_values(f)
    print(dup.merge(pos[["sample_id", "target_code", "ct", "run_id"]], on="sample_id", how="left"))

print("\n\n######## 8. LAB LOG\n", log)
print("\nSaved recon_positives.csv")
