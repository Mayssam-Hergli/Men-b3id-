"""python run.py <data_folder> [out_folder]
-> verdicts.csv (the deliverable), verdicts_with_axes.csv, run_audit.csv, schema_issues.csv, seal.json,
   suspects_*.csv, replay_*.csv, report.html"""
import sys, os, json
import pandas as pd
from engine.config import C
from engine import pipeline


def main(folder, out="outputs"):
    os.makedirs(out, exist_ok=True)
    R = pipeline.run(folder, with_stats=True)
    issues = pd.DataFrame(R["issues"]); issues.to_csv(f"{out}/schema_issues.csv", index=False)
    for i in R["issues"]:
        if i["level"] != "INFO": print(f"!! [{i['level']}] {i['file']} / {i['check']}: {i['message']}")
    if not R["ok"]:
        print("Schema gate failed: fix engine/config.py or the files, then rerun."); sys.exit(1)
    v, q = R["verdicts"], R["run_audit"]
    v[pipeline.VERDICT_COLS].to_csv(f"{out}/verdicts.csv", index=False)
    v.to_csv(f"{out}/verdicts_with_axes.csv", index=False); q.to_csv(f"{out}/run_audit.csv", index=False)
    json.dump(R["seal"], open(f"{out}/seal.json", "w"), indent=1)
    if "stats" in R:
        for k in ("rates", "strat_long", "strat_pairs", "suspects"):
            R["stats"][k].to_csv(f"{out}/suspects_{k}.csv", index=False)
        R["replay"]["timeline"].to_csv(f"{out}/replay_timeline.csv", index=False)
        R["replay"]["alarms"].to_csv(f"{out}/replay_alarms.csv", index=False)
        from engine.findings import pitch_numbers, pitch_lines
        P = pitch_numbers(R)
        json.dump(P, open(f"{out}/pitch_numbers.json", "w", encoding="utf-8"), indent=1, default=str, ensure_ascii=False)
        with open(f"{out}/pitch_numbers.md", "w", encoding="utf-8") as f:
            f.write(f"# Pitch numbers ({os.path.basename(os.path.normpath(folder))}, simulated data, not clinical)\n\n"
                    "| slide | what the slide says | value from this data |\n|---|---|---|\n")
            f.writelines(f"| {s} | {w} | {v} |\n" for s, w, v in pitch_lines(P))
        try:
            from report.export import write_report
            print("Report:", write_report(R, out))
        except ImportError:
            pass
    print(q[[C["run"], "recomputed", C["declared"], "disagrees_with_lab", "blind_spot"]].to_string(index=False))
    print(v["final_call"].value_counts().to_string())
    if "stats" in R:
        print("Top suspect:", R["stats"]["headline"]); print("Replay:", R["replay"]["headline"])
    print("Merkle root:", R["seal"]["merkle_root"])
    return R


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "fake_data", sys.argv[2] if len(sys.argv) > 2 else "outputs")
