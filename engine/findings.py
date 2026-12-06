"""Shared findings for the app and the report: undecidable cases + what to do, and family clusters."""
import pandas as pd
from .config import C, CT_MAX, CP_WORDS
from .rules import _yes

SEQUENCING_PLAN = [
    "Genogroup PCR on the original CSF extracts of every patient in the cluster: different genogroups = not one strain.",
    "Culture-free whole-genome sequencing directly from the original CSF (selective whole-genome amplification or probe capture), "
    "then cgMLST and porA / fetA typing compared on PubMLST.",
    "Also sequence the positive-control (CP) strain used on those runs. If the patients match the CP strain, it is lab "
    "contamination, not a family outbreak.",
    "Precautions: late-Ct samples carry little DNA and may not yield a genome (about half of CSF specimens gave high-quality "
    "genomes in surveillance work); a failed sequence is no result, not a negative. Work in a separate clean hood, sequence an "
    "extraction blank and a no-template control alongside.",
    "In parallel, check real epidemiological links (household, contact dates): the data only contain a fictitious family name.",
]


def recommended_check(r):
    """One concrete verification per undecidable / limited case (row of verdicts merged with big)."""
    fc, tv = r["final_call"], r["technical_validity"]
    flag = r.get("independent_flag")
    if flag == "body_shows_bacteria" and tv != "RUN_INVALID":
        return ("PCR negative but Gram/culture show bacteria: identify the organism (culture identification or 16S PCR); "
                "if it is a panel target, repeat the PCR from the original CSF (possible false negative).")
    if flag in ("gram_discordant", "bacteria_on_gram_viral") and fc != "PROBABLE_CONTAMINATION":
        return ("Gram does not match the PCR target: identify the organism seen (culture / 16S PCR) and repeat the "
                "target PCR from the original CSF in another hood.")
    if tv == "RUN_INVALID":
        return "Repeat on a run whose CP and CN pass, from the original extract (or re-extract)."
    if tv in ("NOT_VALIDATABLE",):
        return "No usable internal control / run controls: re-extract and repeat the PCR."
    if fc == "NEGATIVE_LIMITED":
        return "Late internal control (possible inhibition or poor extraction): repeat with re-extraction or 1:10 dilution before calling negative."
    if fc == "INCONCLUSIVE" and pd.notna(r.get("target")):
        s = "Re-extract from the original CSF and run a target-specific PCR in a different hood"
        if _yes(r.get(C["abx"])):
            s += "; antibiotics before sampling make culture uninformative, so check blood cultures / antigen tests"
        if r.get("ax_splash", 0) == 1:
            s += "; a stronger same-target neighbour may have splashed: retest away from it"
        return s + "."
    if fc == "PROBABLE_CONTAMINATION":
        return "Infection not formally excluded: clinical review; if the clinician doubts, retest from the original CSF in another hood."
    return ""


def followups(V, B):
    VB = V.merge(B, left_on="test_id", right_on=C["test"], how="left", suffixes=("", "_b"))
    m = (VB["final_call"].isin(["INCONCLUSIVE", "NEGATIVE_LIMITED", "PROBABLE_CONTAMINATION"])
         | VB["technical_validity"].isin(["RUN_INVALID", "NOT_VALIDATABLE"]))
    out = VB[m].copy()
    out["recommended_check"] = out.apply(recommended_check, axis=1)
    cols = ["test_id", C["run"], C["hood"], C["well"], "technical_validity", "final_call", "confidence", "target", "ct_min",
            "justification", "recommended_check"]
    return out[[c for c in cols if c in out.columns]].reset_index(drop=True)


def family_clusters(R, same_target=True):
    """A family name shared by >= 2 DIFFERENT patients who each have a detected target (the brief's question:
    same name, same germ, different dates). Largest same-target groups first."""
    V, B, d = R["verdicts"], R["big"], R["data"]
    fam = C["family"]
    if fam not in B.columns:
        return []
    VB = V.merge(B, left_on="test_id", right_on=C["test"], how="left", suffixes=("", "_b"))
    det_all = VB[VB["target"].notna() & VB[fam].notna()]
    sizes = det_all.groupby(fam)[C["sample"]].nunique()
    same = det_all.groupby([fam, "target"])[C["sample"]].nunique().groupby(level=0).max()
    sizes = sizes[sizes >= 2]
    if same_target:                      # 'same strain?' only makes sense for the same germ
        sizes = sizes[[same.get(f, 0) >= 2 for f in sizes.index]]
    sizes = sizes.loc[sorted(sizes.index, key=lambda f: (-same.get(f, 0), -sizes[f], str(f)))]
    ctrl = d["controls"].copy(); ctrl["ct_num"] = pd.to_numeric(ctrl[C["ct"]], errors="coerce")
    cp = ctrl[ctrl[C["ctrl_type"]].astype(str).str.upper().str.contains("|".join(CP_WORDS)) & (ctrl["ct_num"] <= CT_MAX)]
    out = []
    for name in sizes.index:
        F = VB[VB[fam] == name].copy()
        F["csf_signs"] = [f"{int(n)}/{int(m)}" if pd.notna(n) else "" for n, m in zip(F["n_signs"], F["n_signs_max"])]
        det = F[F["target"].notna()]
        runs = det[C["run"]].astype(str)
        same_cp = [f"{r['test_id']} ({r[C['run']]})" for _, r in det.iterrows()
                   if ((cp[C["run"]] == r[C["run"]]) & (cp[C["t_code"]] == r["target"])).any()]
        checks = [
            ("Patients / with a detected target", f"{F[C['sample']].nunique()} / {det[C['sample']].nunique()}"),
            ("Targets detected", ", ".join(sorted(det["target"].astype(str).unique()))),
            ("Shared run?", ("yes: " + ", ".join(runs[runs.duplicated(keep=False)].unique())) if runs.duplicated().any() else "no, all different runs"),
            ("Setup hoods", ", ".join(f"{h} x{n}" for h, n in det[C["hood"]].astype(str).value_counts().items())),
            ("Departments", ", ".join(det[C["dept"]].astype(str).unique()) if C["dept"] in det else "n/a"),
            ("Ct values", ", ".join(f"{t}: {c:.1f}" for t, c in zip(det["test_id"], det["ct_min"]))),
            ("CSF infection signs", ", ".join(f"{t}: {s}" for t, s in zip(det["test_id"], det["csf_signs"]))),
            ("Target also in that run's CP (possible CP leak)?", ", ".join(same_cp) or "no"),
            ("Splash source flagged?", ", ".join(f"{t} <- well {w}" for t, w in zip(det["test_id"], det["splash_source"]) if w) or "none"),
            ("Our verdicts", ", ".join(f"{t}: {f}" for t, f in zip(det["test_id"], det["final_call"]))),
        ]
        cols = [c for c in ["test_id", C["sample"], C["dept"], C["date"], C["run"], C["hood"], C["well"], "target", "ct_min", "csf_signs",
                            C["wbc"], C["glucose"], C["gram"], C["culture"], C["abx"], "final_call", "justification"] if c in F.columns]
        out.append(dict(family=name, table=F[cols].sort_values(C["date"] if C["date"] in F else "test_id").reset_index(drop=True),
                        checks=checks, detected=det))
    return out


def pitch_numbers(R, tracing_date=None):
    """Every number the pitch deck leaves blank, computed from this dataset (nothing typed by hand).
    tracing_date: optional contact-tracing date when the lab log does not carry it."""
    from .replay import early_warning
    V, Q, S, B = R["verdicts"], R["run_audit"], R["stats"], R["big"]
    vc = V["final_call"].value_counts()
    y = S["y"].astype(bool).values
    unexpected_ids = set(S["test_ids"][y])
    dept = C["dept"]
    depts = (B[B[C["test"]].isin(unexpected_ids)][dept].dropna().nunique()) if dept in B else None
    inc = V[V["final_call"] == "INCONCLUSIVE"]
    has = lambda s: s.fillna("").astype(str).str.strip().ne("")
    ew = early_warning(R["replay"], S.get("top"), R["data"].get("log"), tracing_date)
    return dict(
        tests=len(V), runs=len(Q), positives=int(V["target"].notna().sum()),
        unexpected_positives=len(unexpected_ids), unexpected_departments=depts,
        confirmed=int(vc.get("CONFIRMED_POSITIVE", 0)), contamination=int(vc.get("PROBABLE_CONTAMINATION", 0)),
        inconclusive=int(len(inc)), inconclusive_justified=int((has(inc["justification"]) & has(inc["evidence"])).sum()),
        with_evidence=int((has(V["evidence"]) & has(V["justification"])).sum()),
        runs_invalid=int((Q["recomputed"] != "VALID").sum()), runs_disagree=int(Q["disagrees_with_lab"].sum()),
        blind_spot_runs=int(Q["blind_spot"].sum()), top_suspect=S.get("top"), early=ew,
        merkle_root=R["seal"]["merkle_root"], sealed_rows=R["seal"]["n_verdicts"], sealed_files=len(R["seal"]["files"]))


def pitch_lines(P):
    """The deck's blanks, filled: (slide, what the slide says, value) rows."""
    e = P["early"]
    alarm = (f"run {e['step']} of {e['n_runs']} ({e['run']}), day {e['alarm_day']}: {e['factor']} = {e['level']}"
             if e["alarm"] else "no alarm crossed the threshold on this data")
    tracing = (f"day {e['tracing_day']} ({e['tracing_date']:%d %b}), {e['tracing_source']}" if e["tracing_date"] is not None
               else "not in the data: enter the date to compute the lead")
    lead = (f"{e['days_before_tracing']} days" if e["days_before_tracing"] is not None else "n/a")
    return [
        ("7", "Tests judged, each with evidence", f"{P['with_evidence']} / {P['tests']}"),
        ("7", "Probable contaminations", str(P["contamination"])),
        ("7", "Justified inconclusive", f"{P['inconclusive_justified']} / {P['inconclusive']}"),
        ("7", "ALETHEIA alarm: run [N], day [__]", alarm),
        ("7", "Contact tracing: day [__]", tracing),
        ("7", "[X] days of early warning", lead),
        ("2/9", "Surprise positives (our definition) and departments",
         f"{P['unexpected_positives']} across {P['unexpected_departments']} departments" if P["unexpected_departments"] is not None else str(P["unexpected_positives"])),
        ("5", "Verdicts sealed", f"{P['sealed_rows']} verdict rows + {P['sealed_files']} input files"),
        ("14", "Merkle root", P["merkle_root"]),
    ]
