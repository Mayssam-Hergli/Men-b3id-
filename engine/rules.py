"""Verdict engine: 4-axis Contamination Fingerprint -> final_call, confidence, evidence, justification."""
import re, numpy as np, pandas as pd
from .config import (C, W, FILE_LABEL, SPLASH_DIST, SPLASH_MIN_DELTA_CT, WBC_HIGH, PROTEIN_HIGH, GLUCOSE_LOW,
                     YES_WORDS, GRAM_NEG_WORDS, CULTURE_NEG_WORDS, LOW_SUPPORT_FRAC)


def cite(file, *logical_cols):
    """Evidence citation in the brief's format, e.g. 'P-04_tests · setup_hood' (real column names from config)."""
    return "; ".join(f"{FILE_LABEL[file]} · {C.get(c, c)}" for c in logical_cols)


def _pos(well):
    """'B7' -> (1,6) ; '7' -> (0,6). Generic, works on any plate layout."""
    m = re.match(r"\s*([A-Za-z]?)(\d+)", str(well))
    if not m: return None
    return ((ord(m.group(1).upper()) - 65) if m.group(1) else 0, int(m.group(2)) - 1)

def _yes(v): return str(v).strip().lower() in YES_WORDS
def _num(v):
    try: return float(v)
    except (TypeError, ValueError): return np.nan

def clinical(row, kind):
    """Count independent infection signs (P-07). Bacteria: 5 signs; viruses: Gram/culture not applicable."""
    wbc, prot, glu = _num(row.get(C["wbc"])), _num(row.get(C["protein"])), _num(row.get(C["glucose"]))
    gram, cult = str(row.get(C["gram"], "")).lower(), str(row.get(C["culture"], "")).lower()
    signs = {"wbc_high": wbc >= WBC_HIGH, "protein_high": prot >= PROTEIN_HIGH}
    if kind == "bacteria":
        signs["glucose_low"] = glu <= GLUCOSE_LOW
        signs["gram_organisms"] = bool(gram) and not any(k in gram for k in GRAM_NEG_WORDS)
        signs["culture_pos"] = bool(cult) and not any(k in cult for k in CULTURE_NEG_WORDS)
    return signs


def detected_targets(r, wide, kinds):
    """{target: Ct} for every non-IC target detected on this test row."""
    return {t: r[t] for t in wide.columns if kinds.get(t) in ("bacteria", "virus") and pd.notna(r.get(t))}


def bench_ratios(big, kinds, wide):
    """Axis 4 prep. For each hood: share of its positives that have LOW CSF support,
    divided by the same share over the whole lab. >1 = this hood produces more 'unsupported' positives."""
    rows = []
    for _, r in big.iterrows():
        for t in detected_targets(r, wide, kinds):
            s = clinical(r, kinds[t])
            rows.append((r[C["hood"]], sum(s.values()) / max(len(s), 1) < LOW_SUPPORT_FRAC))
    pr = pd.DataFrame(rows, columns=["hood", "lowsupp"])
    base = pr["lowsupp"].mean() if len(pr) else 0
    return (pr.groupby("hood")["lowsupp"].mean() / base) if base else pd.Series(dtype=float)


def verdicts(big, kinds, wide, ctrl_ct):
    """big: one row per test with run/sample/csf columns + qc columns. ctrl_ct: controls with well & ct."""
    out = []
    hood_ratio = bench_ratios(big, kinds, wide)                 # axis 4, computed on the data itself
    retest_neg = set()                                          # original tests whose retest found nothing
    if C["retest_of"] in big:
        for _, r in big[big[C["retest_of"]].notna()].iterrows():
            if not detected_targets(r, wide, kinds):
                retest_neg.add(r[C["retest_of"]])

    for _, r in big.iterrows():
        tid, ev = r[C["test"]], [cite("controls", "ct"), cite("ct", "ct")]
        tech = ("RUN_INVALID" if r["run_recomputed"] == "INVALID" else
                "NOT_VALIDATABLE" if r["ic_status"] == "MISSING" or r["run_recomputed"] != "VALID" else
                "REDUCED_SENSITIVITY" if r["ic_status"] == "LATE" else "VALID")
        hits = detected_targets(r, wide, kinds)
        if not hits:
            if tech == "RUN_INVALID":
                fc, conf, why = "INCONCLUSIVE", .6, "Run controls failed on recomputation; negative cannot be trusted. Repeat on a valid run."
            elif tech == "VALID":
                fc, conf, why = "NEGATIVE_RELIABLE", .85, f"No target detected; run controls OK and internal control on time (Ct {r['ic_ct']:.1f})."
            else:
                fc, conf, why = "NEGATIVE_LIMITED", .7, f"No target detected but internal control {r['ic_status'].lower()} (limit {r['ic_limit']}); sensitivity reduced."
                ev.append(cite("ct", "ct") + " (IC)")
            out.append(dict(test_id=tid, technical_validity=tech, final_call=fc, confidence=conf,
                            evidence="; ".join(ev), justification=why, target=None, ct_min=np.nan,
                            n_signs=np.nan, n_signs_max=np.nan, splash_source=None, blind_spot=np.nan,
                            ax_trace=np.nan, ax_splash=np.nan, ax_body=np.nan, ax_bench=np.nan,
                            contamination_score=np.nan)); continue

        # strongest hit drives the verdict (ties broken by target name so row order never matters)
        t, ct = min(hits.items(), key=lambda kv: (kv[1], str(kv[0]))); kind = kinds[t]
        # axis 1: constant trace (late Ct)
        a1 = float(np.clip((ct - 32) / 8, 0, 1))
        # axis 2: splash from a stronger same-target well (samples + CP) within SPLASH_DIST
        p = _pos(r[C["well"]]); a2, src = 0.0, None
        same_run = big[(big[C["run"]] == r[C["run"]]) & (big[C["test"]] != tid)]
        cands = [(o[C["well"]], o.get(t)) for _, o in same_run.iterrows() if pd.notna(o.get(t))]
        cands += [(w, v) for w, v in ctrl_ct.get((r[C["run"]], t), [])]
        for w, v in sorted(cands, key=lambda wv: (wv[1], str(wv[0]))):     # strongest source first
            q = _pos(w)
            if p and q and np.hypot(p[0]-q[0], p[1]-q[1]) <= SPLASH_DIST and v + SPLASH_MIN_DELTA_CT <= ct:
                a2, src = 1.0, w; break
        # axis 3: body disagrees (independent CSF method)
        s = clinical(r, kind); n_sig = sum(s.values()); a3 = 1 - n_sig / len(s)
        abx, immuno = _yes(r.get(C["abx"])), _yes(r.get(C["immuno"]))
        # axis 4: bench cluster (hood enriched in low-support positives) + CN blind spot
        ratio = hood_ratio.get(r[C["hood"]], 1.0) if len(hood_ratio) else 1.0
        a4 = float(np.clip((ratio - 1) / 1.0, 0, 1))
        blind = r[C["hood"]] not in (r.get("cn_hoods") or [])
        score = W["trace"]*a1 + W["splash"]*a2 + W["body"]*a3 + W["bench"]*a4 + (.1 if tid in retest_neg else 0)
        if abx or immuno: score -= .1 * a3          # body axis is less reliable
        score = float(np.clip(score, 0, 1))
        ev += [cite("tests", "hood", "well"), cite("csf", "wbc", "protein", "glucose", "gram", "culture"),
               cite("samples", "abx", "immuno")]
        if a2: ev.append(cite("controls", "well") if src in [w for w, _ in ctrl_ct.get((r[C["run"]], t), [])] else cite("tests", "well"))
        if blind: ev.append(cite("controls", "ctrl_hood"))
        if tid in retest_neg: ev.append(cite("tests", "retest_of"))
        strong_proof = s.get("culture_pos") or s.get("gram_organisms")
        if tech == "RUN_INVALID":
            fc = "INCONCLUSIVE"
        elif strong_proof and score < .5:
            fc = "CONFIRMED_POSITIVE"
        elif n_sig >= (3 if kind == "bacteria" else 2) and score < .4 and not abx:
            fc = "CONFIRMED_POSITIVE"
        elif score >= .55 and not abx:
            fc = "PROBABLE_CONTAMINATION"
        else:
            fc = "INCONCLUSIVE"
        conf = round(float(np.clip(.5 + abs(score - .5), .5, .95)) - (.1 if fc == "INCONCLUSIVE" else 0), 2)
        bits = [f"{t} Ct {ct:.1f}", f"{n_sig}/{len(s)} CSF infection signs"]
        if a2: bits.append(f"stronger same-target well {src} adjacent")
        if a4 > .3 and score >= .4: bits.append(f"hood {r[C['hood']]} enriched in low-support positives (x{ratio:.1f})")
        if blind and score >= .4: bits.append("CN prepared in another hood (blind spot)")
        if tid in retest_neg: bits.append("retest negative")
        if abx: bits.append("antibiotics before sampling: negative culture not informative")
        tail = {"INCONCLUSIVE": " Suggest: re-extract from original CSF + target-specific PCR (and culture if possible).",
                "PROBABLE_CONTAMINATION": " Infection not fully excluded.", "CONFIRMED_POSITIVE": ""}[fc]
        out.append(dict(test_id=tid, technical_validity=tech, final_call=fc, confidence=conf,
                        evidence="; ".join(ev), justification="; ".join(bits) + "." + tail,
                        target=t, ct_min=ct, n_signs=n_sig, n_signs_max=len(s), splash_source=src,
                        blind_spot=blind, ax_trace=a1, ax_splash=a2, ax_body=a3, ax_bench=a4,
                        contamination_score=round(score, 2)))
    return pd.DataFrame(out)
