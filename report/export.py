"""Investigation report: one self-contained HTML file (+ PDF through a headless Chrome/Edge if one is installed).
python -m report.export <data_folder> [out_folder]"""
import os, sys, html, shutil, subprocess, datetime
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path: sys.path.insert(0, ROOT)
from engine import config as K
from engine.config import C
from engine.findings import followups, family_clusters, SEQUENCING_PLAN

CALLS = [("CONFIRMED_POSITIVE", "✚", "critical"), ("PROBABLE_CONTAMINATION", "⚠", "warning"), ("INCONCLUSIVE", "?", "serious"),
         ("NEGATIVE_LIMITED", "◐", "muted"), ("NEGATIVE_RELIABLE", "✓", "good")]
ICON = {c: i for c, i, _ in CALLS}

LIMITS = [
    "The data are simulated (BIOCRYPT 1.0 exercise). Nothing here is a clinical result.",
    "Every threshold in the 'Our rules' table is OUR rule, not the kit's: the IC limit (run median + k·MAD), CSF cut-offs, "
    "fingerprint weights and the splash distance must be re-checked on real data and units.",
    "Associations are not causes. A factor is called a 'robust association' only when it survives stratification by every other "
    "factor available; unmeasured factors (a gesture, an aerosol, a person not recorded in the files) cannot be excluded.",
    "Small numbers: most levels hold a handful of events. Fisher exact tests are used, but one event more or less can change "
    "a p-value; BH q-values are shown because many levels are tested.",
    "The bench axis and the suspect analysis both look at hoods. To avoid circular reasoning, the suspect ranking is re-run with "
    "a verdict-free outcome (detected target with <= 1 CSF sign) and both results are reported.",
    "A clean negative control only proves its own hood stayed clean. Hoods not covered by a CN are blind spots.",
    "Antibiotics before sampling or immunosuppression weaken the CSF 'body' axis: such cases are pushed to INCONCLUSIVE, never to contamination.",
    "PCR detects a species, never a strain: the family-cluster question cannot be answered without typing / sequencing.",
    "The replay scans many factor levels after every run; an alarm means 'go and look', not a conclusion.",
]


def _e(x):
    return html.escape("" if x is None or (isinstance(x, float) and pd.isna(x)) else str(x))


def _fmt(v):
    if isinstance(v, float):
        if pd.isna(v): return ""
        return f"{v:.3g}" if abs(v) < 0.01 or abs(v) >= 1000 else f"{v:.2f}"
    if isinstance(v, (list, tuple)): return ", ".join(map(str, v))
    return v


def table(df, cols=None, max_rows=200):
    if df is None or not len(df): return "<p class='muted'>None.</p>"
    df = df[cols] if cols else df
    head = "".join(f"<th>{_e(c)}</th>" for c in df.columns)
    body = "".join("<tr>" + "".join(f"<td>{_e(_fmt(v))}</td>" for v in r) + "</tr>" for r in df.head(max_rows).itertuples(index=False))
    more = f"<p class='muted'>… {len(df) - max_rows} more rows in the CSV outputs.</p>" if len(df) > max_rows else ""
    return f"<div class='tw'><table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div>{more}"


def verdict_bar(V):
    n = len(V); counts = V["final_call"].value_counts()
    segs, legend = "", ""
    for c, i, s in CALLS:
        k = int(counts.get(c, 0))
        if k: segs += f"<div class='seg' style='flex:{k};background:var(--{s})' title='{c}: {k}'></div>"
        legend += f"<span class='lg'><span class='sw' style='background:var(--{s})'></span>{i} {c.replace('_', ' ').lower()} <b>{k}</b></span>"
    return f"<div class='bar' role='img' aria-label='verdict distribution'>{segs}</div><div class='legend'>{legend}</div><p class='muted'>{n} tests.</p>"


def thresholds():
    rows = [("CT_MAX", K.CT_MAX, "lab rule (brief): Ct <= 45 = detected"),
            ("IC_K_MAD / IC_MAD_FLOOR", f"{K.IC_K_MAD} / {K.IC_MAD_FLOOR}", "our IC rule: late if IC Ct > run median + k·MAD (robust to outliers, adapts to each run)"),
            ("WBC_HIGH", K.WBC_HIGH, "CSF white cells (/mm³) at or above = infection sign (textbook adult norm; check units)"),
            ("PROTEIN_HIGH", K.PROTEIN_HIGH, "CSF protein (g/L) at or above = sign"), ("GLUCOSE_LOW", K.GLUCOSE_LOW, "CSF glucose (g/L) at or below = sign"),
            ("SPLASH_DIST / SPLASH_MIN_DELTA_CT", f"{K.SPLASH_DIST} / {K.SPLASH_MIN_DELTA_CT}", "SCRuB default leak distance (wells); source must be >= 3 cycles stronger"),
            ("W (fingerprint weights)", K.W, "body axis weighted highest: it is the only method independent of PCR"),
            ("LOW_SUPPORT_FRAC", K.LOW_SUPPORT_FRAC, "bench axis: a positive with < 40% of CSF signs counts as low support"),
            ("UNEXPECTED_MAX_SIGNS", K.UNEXPECTED_MAX_SIGNS, "unexpected positive: <= 1 CSF sign (or not confirmed by us)"),
            ("ALPHA / ATTENUATION", f"{K.ALPHA} / {K.ATTENUATION}", "significance; association 'disappears' if stratified log-OR < 50% of crude"),
            ("REPLAY_MIN_EVENTS / RATIO / ALPHA", f"{K.REPLAY_MIN_EVENTS} / {K.REPLAY_MIN_RATIO} / {K.REPLAY_ALPHA}", "replay alarm rule (past data only)")]
    return table(pd.DataFrame(rows, columns=["parameter", "value", "why"]))


CSS = """
:root{--bg:#f9f9f7;--surf:#fcfcfb;--ink:#0b0b0b;--ink2:#52514e;--muted:#898781;--line:#e1e0d9;
--good:#0ca30c;--warning:#fab219;--serious:#ec835a;--critical:#d03b3b;--accent:#2a78d6}
@media (prefers-color-scheme: dark){:root:not([data-theme="light"]){--bg:#0d0d0d;--surf:#1a1a19;--ink:#f0efec;--ink2:#c3c2b7;--line:#2c2c2a;--accent:#3987e5}}
:root[data-theme="dark"]{--bg:#0d0d0d;--surf:#1a1a19;--ink:#f0efec;--ink2:#c3c2b7;--line:#2c2c2a;--accent:#3987e5}
*{box-sizing:border-box} body{margin:0;background:var(--bg);color:var(--ink);font:14px/1.5 system-ui,-apple-system,"Segoe UI",sans-serif}
main{max-width:1100px;margin:0 auto;padding:24px 16px 64px}
h1{font-size:1.8rem;margin:.2em 0} h2{font-size:1.2rem;margin:2em 0 .5em;padding-top:.6em;border-top:1px solid var(--line)}
h3{font-size:1rem;margin:1.2em 0 .4em} .muted{color:var(--muted)} .sim{display:inline-block;border:1px solid var(--critical);color:var(--critical);
border-radius:999px;padding:1px 10px;font-size:.8rem;font-weight:600}
.box{background:var(--surf);border:1px solid var(--line);border-left:3px solid var(--accent);border-radius:6px;padding:10px 14px;margin:.6em 0}
.tw{overflow-x:auto;border:1px solid var(--line);border-radius:6px;background:var(--surf)}
table{border-collapse:collapse;width:100%;font-size:12.5px;font-variant-numeric:tabular-nums}
th,td{text-align:left;padding:5px 8px;border-bottom:1px solid var(--line);vertical-align:top} th{color:var(--ink2);font-weight:600;background:var(--surf)}
.bar{display:flex;gap:2px;height:22px;border-radius:4px;overflow:hidden;margin:.4em 0}
.legend{display:flex;flex-wrap:wrap;gap:6px 16px;color:var(--ink2);font-size:.85rem}.sw{display:inline-block;width:10px;height:10px;border-radius:2px;margin-right:5px}
code{font-size:.85em;word-break:break-all} ul{padding-left:1.2em} li{margin:.2em 0}
@media print{body{background:#fff;color:#000} h2{break-before:auto} .tw{overflow:visible}}
"""


def build_html(R):
    V, Q, S, RP, B = R["verdicts"], R["run_audit"], R["stats"], R["replay"], R["big"]
    now = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")
    n_inv = int((Q["recomputed"] != "VALID").sum()); n_dis = int(Q["disagrees_with_lab"].sum()); n_bs = int(Q["blind_spot"].sum())
    clusters = family_clusters(R); fu = followups(V, B)
    vc = V["final_call"].value_counts()
    concl = [
        f"{len(V)} tests on {len(Q)} runs. Verdicts: " + ", ".join(f"{ICON[c]} {c} {int(vc.get(c, 0))}" for c, _, _ in CALLS) + ".",
        f"Run audit: {n_inv} run(s) not valid after recomputing CP/CN; {n_dis} disagreement(s) with the lab's declared status "
        f"({int(Q['lab_undecided'].sum()) if 'lab_undecided' in Q else 0} run(s) left undecided by the lab); "
        f"{n_bs} run(s) where samples were set up in a hood the negative control did not cover (blind spot).",
        "Top suspect: " + S["headline"], S["sensitivity"], "Replay: " + RP["headline"],
    ]
    if clusters:
        concl.append(f"{len(clusters)} family-name cluster(s) with a detected target: PCR cannot say whether it is the same strain; typing/sequencing plan below.")
    concl.append(f"{len(fu)} test(s) need a follow-up check (inconclusive, limited negatives, invalid runs, contamination not formally excluded).")

    # suspects: before / after for the top suspect
    P = S["strat_pairs"]; top = S["top"]
    ba = P[(P["factor_a"] == top[0])] if top and len(P) else P.iloc[0:0]
    ba_tbl = table(ba.assign(**{"before (OR, p)": ba["or_before"].map("{:.1f}".format) + ", " + ba["p_before"].map("{:.3g}".format),
                                "after (OR, p)": ba["or_after"].map(lambda x: "" if pd.isna(x) else f"{x:.1f}") + ", " + ba["p_after"].map(lambda x: "" if pd.isna(x) else f"{x:.3g}")}),
                   ["factor_b", "before (OR, p)", "after (OR, p)", "status", "within"]) if len(ba) else ""
    pos = V[V["target"].notna()].merge(B[[C["test"], C["run"], C["hood"], C["well"]]], left_on="test_id", right_on=C["test"])
    audit = Q.copy()
    for c in ["cn_hoods", "sample_hoods", "uncovered_hoods", "cp_failed", "cn_detected"]:
        audit[c] = audit[c].map(lambda x: ", ".join(map(str, x)))
    acols = [c for c in [C["run"], C["date"], C["declared"], "recomputed", "disagrees_with_lab", "lab_undecided", "cp_failed", "cn_detected", "cn_hoods",
                         "sample_hoods", "blind_spot", "n_tests"] if c in audit.columns]

    cl_html = ""
    for cl in clusters:
        cl_html += f"<h3>Family name “{_e(cl['family'])}” (fictitious)</h3>" + table(pd.DataFrame(cl["checks"], columns=["question", "answer from the data"]))
        cl_html += table(cl["table"])
    if clusters:
        cl_html += ("<div class='box'><b>PCR proves the species, never the strain.</b> Same family name + same target is not evidence of a family "
                    "outbreak.</div><h3>Typing / sequencing plan</h3><ol>" + "".join(f"<li>{_e(s)}</li>" for s in SEQUENCING_PLAN) + "</ol>")
    else:
        cl_html = "<p class='muted'>No family name shared by two or more patients with a detected target.</p>"

    seal = R["seal"]
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>ALETHEIA report</title><style>{CSS}</style></head><body><main>
<span class="sim">SIMULATED DATA · NOT CLINICAL</span>
<h1>ALETHEIA · investigation report</h1>
<p class="muted">BIOCRYPT 1.0 · Project Zero · dataset <code>{_e(os.path.basename(os.path.normpath(R['folder'])))}</code> · generated {now}<br>
Merkle root of inputs + verdicts: <code>{seal['merkle_root']}</code></p>

<h2>1. Conclusion</h2><ul>{''.join(f'<li>{_e(c)}</li>' for c in concl)}</ul>

<h2>2. Verdicts</h2>{verdict_bar(V)}
{table(pd.crosstab(V['technical_validity'], V['final_call']).reset_index())}

<h2>3. Run and control audit</h2>
<p>Status recomputed from controls: every CP target must be detected, no CN target may be detected (IC is not judged on controls).
The lab's declared status is a decision, not a truth. A clean CN proves only that its own hood stayed clean.</p>
{table(audit, acols)}

<h2>4. Suspects: association, then stratification</h2>
<div class="box">{_e(S['headline'])}<br><span class="muted">{_e(S['sensitivity'])}</span></div>
{table(S['suspects'], ['factor', 'level', 'unexpected', 'n', 'rate', 'rate_rest', 'p_enrich', 'q_bh', 'label', 'interpretation', 'caveat'])}
<h3>Top suspect before / after controlling for each other factor</h3>
<p class="muted">Before = crude one-sided Fisher test and odds ratio. After = exact stratified test (exact Cochran-Mantel-Haenszel) and Mantel-Haenszel OR.
“within” lists unexpected/tests for the suspect level vs the rest inside each stratum.</p>{ba_tbl}

<h2>5. Replay (early warning)</h2><div class="box">{_e(RP['headline'])}</div>
{table(RP['alarms'], ['factor', 'level', 'step', 'run', 'date', 'unexpected', 'n', 'ratio', 'p'] if len(RP['alarms']) else None)}

<h2>6. Positive tests and their fingerprint</h2>
{table(pos, ['test_id', C['run'], C['hood'], C['well'], 'target', 'ct_min', 'n_signs', 'ax_trace', 'ax_splash', 'ax_body', 'ax_bench', 'contamination_score', 'final_call', 'confidence', 'justification'])}

<h2>7. Undecidable and limited cases: what to check</h2>
{table(fu)}

<h2>8. Family cluster</h2>{cl_html}

<h2>9. Our rules and thresholds</h2>{thresholds()}

<h2>10. Limits</h2><ul>{''.join(f'<li>{_e(x)}</li>' for x in LIMITS)}</ul>

<h2>11. Seal</h2><p>SHA-256 of every input file and every verdict row, combined in a Merkle tree. Any change to a Ct, a file or a verdict changes the root.</p>
{table(pd.DataFrame([(os.path.basename(p), h) for p, h in seal['files'].items()], columns=['file', 'sha256']))}
<p>Merkle root: <code>{seal['merkle_root']}</code> ({seal['n_verdicts']} verdict rows)</p>
</main></body></html>"""


def _browser():
    for p in [shutil.which("chrome"), shutil.which("msedge"), shutil.which("google-chrome"), shutil.which("chromium"),
              r"C:\Program Files\Google\Chrome\Application\chrome.exe", r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"]:
        if p and os.path.exists(p): return p


def write_report(R, out="outputs", pdf=True):
    os.makedirs(out, exist_ok=True)
    path = os.path.abspath(os.path.join(out, "report.html"))
    open(path, "w", encoding="utf-8").write(build_html(R))
    b = _browser() if pdf else None
    if b:
        try:
            subprocess.run([b, "--headless=new", "--disable-gpu", "--no-pdf-header-footer", f"--print-to-pdf={path[:-5]}.pdf",
                            "file:///" + path.replace("\\", "/")], check=True, timeout=90, capture_output=True)
        except Exception as e:
            print("PDF skipped:", e)
    return path


if __name__ == "__main__":
    from engine import pipeline
    print(write_report(pipeline.run(sys.argv[1] if len(sys.argv) > 1 else "fake_data"), sys.argv[2] if len(sys.argv) > 2 else "outputs"))
