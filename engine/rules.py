"""Verdict engine: 4-axis Contamination Fingerprint -> final_call, confidence, evidence, justification."""
import re, numpy as np, pandas as pd
from .config import (C, W, FILE_LABEL, SPLASH_DIST, SPLASH_MIN_DELTA_CT, WBC_HIGH, PROTEIN_HIGH, GLUCOSE_LOW,
                     YES_WORDS, GRAM_NEG_WORDS, CULTURE_NEG_WORDS, LOW_SUPPORT_FRAC, GRAM_POS_TOKENS,
                     GRAM_NEGSIGN_TOKENS, GRAM_COCCI_WORDS, GRAM_BACILLI_WORDS)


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

def read_gram(text):
    """Gram stain text -> (sign, shape) of the organisms seen, or None if none seen / not done.
    sign: 'positive' / 'negative' / None ; shape: 'cocci' / 'bacilli' / None."""
    g = str(text).strip().lower()
    if not g or g == "nan" or any(k in g for k in GRAM_NEG_WORDS):
        return None
    tokens = set(re.findall(r"[a-zà-ÿ]+[+-]?", g))
    sign = "positive" if tokens & set(GRAM_POS_TOKENS) else "negative" if tokens & set(GRAM_NEGSIGN_TOKENS) else None
    shape = ("cocci" if any(w in g for w in GRAM_COCCI_WORDS) else
             "bacilli" if any(w in g for w in GRAM_BACILLI_WORDS) else None)
    return sign, shape


def gram_check(row, target, kind, expect=None):
    """Does the Gram stain agree with the PCR target?
    'none'          no organism seen (or not done)
    'organisms'     organisms seen, no reference morphology for this target -> counts as support
    'concordant'    organisms seen with the morphology expected for the target (reference file)
    'discordant'    organisms seen, but NOT the expected morphology -> points to another organism
    'bacteria_seen' bacteria on Gram while the PCR target is a virus -> CSF picture not explained"""
    seen = read_gram(row.get(C["gram"], ""))
    if seen is None: return "none"
    if kind == "virus": return "bacteria_seen"
    exp = (expect or {}).get(target)                    # (sign, shape) from P-01 or the reference file
    if not exp: return "organisms"
    clash = ((exp[0] and seen[0] and exp[0] != seen[0]) or (exp[1] and seen[1] and exp[1] != seen[1]))
    return "discordant" if clash else "concordant"


def clinical(row, kind, target=None, expect=None):
    """Count independent infection signs (P-07). Bacteria: 5 signs; viruses: Gram/culture not applicable.
    A Gram stain only counts as support when it agrees with the target (see gram_check)."""
    wbc, prot, glu = _num(row.get(C["wbc"])), _num(row.get(C["protein"])), _num(row.get(C["glucose"]))
    cult = str(row.get(C["culture"], "")).lower()
    signs = {"wbc_high": wbc >= WBC_HIGH, "protein_high": prot >= PROTEIN_HIGH}
    if kind == "bacteria":
        signs["glucose_low"] = glu <= GLUCOSE_LOW
        signs["gram_organisms"] = gram_check(row, target, kind, expect) in ("organisms", "concordant")
        signs["culture_pos"] = bool(cult) and cult != "nan" and not any(k in cult for k in CULTURE_NEG_WORDS)
    return signs


def detected_targets(r, wide, kinds):
    """{target: Ct} for every non-IC target detected on this test row."""
    return {t: r[t] for t in wide.columns if kinds.get(t) in ("bacteria", "virus") and pd.notna(r.get(t))}


def bench_ratios(big, kinds, wide, expect=None):
    """Axis 4 prep. For each hood: share of its positives that have LOW CSF support,
    divided by the same share over the whole lab. >1 = this hood produces more 'unsupported' positives."""
    rows = []
    for _, r in big.iterrows():
        for t in detected_targets(r, wide, kinds):
            s = clinical(r, kinds[t], t, expect)
            rows.append((r[C["hood"]], sum(s.values()) / max(len(s), 1) < LOW_SUPPORT_FRAC))
    pr = pd.DataFrame(rows, columns=["hood", "lowsupp"])
    base = pr["lowsupp"].mean() if len(pr) else 0
    return (pr.groupby("hood")["lowsupp"].mean() / base) if base else pd.Series(dtype=float)


def verdicts(big, kinds, wide, ctrl_ct, wells=None, expect=None):
    """big: one row per test with run/sample/csf columns + qc columns. ctrl_ct: controls with well & ct.
    wells: optional {(test, target): well} when each target sits in its own well (else the test's well).
    expect: optional {target: (gram sign, gram shape)} expected morphology (P-01 columns or reference file)."""
    wells = wells or {}
    where = lambda test, target, default: wells.get((test, target), default)
    out = []
    hood_ratio = bench_ratios(big, kinds, wide, expect)                 # axis 4, computed on the data itself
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
            # the independent CSF method may contradict a PCR negative: bacteria on Gram or a positive culture
            s0 = clinical(r, "bacteria")
            body = [x for x, k in ((f"Gram: {r.get(C['gram'])}", "gram_organisms"),
                                   (f"culture: {r.get(C['culture'])}", "culture_pos")) if s0[k]]
            note = (f" Independent CSF method shows bacteria ({'; '.join(body)}): possible PCR false negative"
                    " or organism outside the panel." if body else "")
            if tech == "RUN_INVALID":
                fc, conf, why = "INCONCLUSIVE", .6, "Run controls failed on recomputation; negative cannot be trusted. Repeat on a valid run." + note
            elif tech == "VALID" and not body:
                fc, conf, why = "NEGATIVE_RELIABLE", .85, f"No target detected; run controls OK and internal control on time (Ct {r['ic_ct']:.1f})."
            elif tech == "VALID":
                fc, conf, why = "NEGATIVE_LIMITED", .7, "No target detected; run controls and internal control OK." + note
            else:
                fc, conf, why = "NEGATIVE_LIMITED", .7, f"No target detected but internal control {r['ic_status'].lower()} (limit {r['ic_limit']}); sensitivity reduced." + note
                ev.append(cite("ct", "ct") + " (IC)")
            if body: ev.append(cite("csf", "gram", "culture"))
            out.append(dict(test_id=tid, technical_validity=tech, final_call=fc, confidence=conf,
                            evidence="; ".join(ev), justification=why, target=None, ct_min=np.nan,
                            n_signs=np.nan, n_signs_max=np.nan, splash_source=None, blind_spot=np.nan,
                            independent_flag="body_shows_bacteria" if body else None,
                            ax_trace=np.nan, ax_splash=np.nan, ax_body=np.nan, ax_bench=np.nan,
                            contamination_score=np.nan)); continue

        # strongest hit drives the verdict (ties broken by target name so row order never matters)
        t, ct = min(hits.items(), key=lambda kv: (kv[1], str(kv[0]))); kind = kinds[t]
        # axis 1: constant trace (late Ct)
        a1 = float(np.clip((ct - 32) / 8, 0, 1))
        # axis 2: splash from a stronger same-target well (samples + CP) within SPLASH_DIST
        p = _pos(where(tid, t, r[C["well"]])); a2, src = 0.0, None
        same_run = big[(big[C["run"]] == r[C["run"]]) & (big[C["test"]] != tid)]
        cands = [(where(o[C["test"]], t, o[C["well"]]), o.get(t)) for _, o in same_run.iterrows() if pd.notna(o.get(t))]
        ctrl_src = ctrl_ct.get((r[C["run"]], t), []) + ctrl_ct.get((r[C["run"]], "*"), [])   # '*' = CP with all targets
        cands += ctrl_src
        for w, v in sorted(cands, key=lambda wv: (wv[1], str(wv[0]))):     # strongest source first
            q = _pos(w)
            if p and q and np.hypot(p[0]-q[0], p[1]-q[1]) <= SPLASH_DIST and v + SPLASH_MIN_DELTA_CT <= ct:
                a2, src = 1.0, w; break
        # axis 3: body disagrees (independent CSF method)
        s = clinical(r, kind, t, expect); n_sig = sum(s.values()); a3 = 1 - n_sig / len(s)
        g = gram_check(r, t, kind, expect)
        contradicted = g in ("discordant", "bacteria_seen")   # the independent method points to ANOTHER organism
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
        if a2: ev.append(cite("controls", "well") if src in [w for w, _ in ctrl_src] else cite("ct", "well") if wells else cite("tests", "well"))
        if blind: ev.append(cite("controls", "ctrl_hood"))
        if tid in retest_neg: ev.append(cite("tests", "retest_of"))
        strong_proof = s.get("culture_pos") or s.get("gram_organisms")
        if tech == "RUN_INVALID":
            fc = "INCONCLUSIVE"
        elif strong_proof and score < .5 and not contradicted:
            fc = "CONFIRMED_POSITIVE"
        elif n_sig >= (3 if kind == "bacteria" else 2) and score < .4 and not abx and not contradicted:
            fc = "CONFIRMED_POSITIVE"
        elif score >= .55 and not abx:
            fc = "PROBABLE_CONTAMINATION"
        else:
            fc = "INCONCLUSIVE"
        conf = round(float(np.clip(.5 + abs(score - .5), .5, .95)) - (.1 if fc == "INCONCLUSIVE" else 0), 2)
        bits = [f"{t} Ct {ct:.1f}", f"{n_sig}/{len(s)} CSF infection signs"]
        if a2: bits.append(f"stronger same-target signal in adjacent well {src}" + (" (positive control)" if src in [w for w, _ in ctrl_src] else ""))
        if a4 > .3 and score >= .4: bits.append(f"hood {r[C['hood']]} enriched in low-support positives (x{ratio:.1f})")
        if blind and score >= .4: bits.append("CN prepared in another hood (blind spot)")
        if tid in retest_neg: bits.append("retest negative")
        if abx: bits.append("antibiotics before sampling: negative culture not informative")
        if g == "discordant": bits.append(f"Gram shows '{r.get(C['gram'])}', not the morphology expected for {t} (discordant: another organism?)")
        if g == "bacteria_seen": bits.append(f"Gram shows '{r.get(C['gram'])}': bacteria not explained by a viral target")
        tail = {"INCONCLUSIVE": (" Suggest: identify the organism seen on Gram (culture / 16S) and repeat the target PCR from the original CSF."
                                 if contradicted else " Suggest: re-extract from original CSF + target-specific PCR (and culture if possible)."),
                "PROBABLE_CONTAMINATION": " Infection not fully excluded.", "CONFIRMED_POSITIVE": ""}[fc]
        out.append(dict(test_id=tid, technical_validity=tech, final_call=fc, confidence=conf,
                        evidence="; ".join(ev), justification="; ".join(bits) + "." + tail,
                        target=t, ct_min=ct, n_signs=n_sig, n_signs_max=len(s), splash_source=src,
                        blind_spot=blind, independent_flag={"discordant": "gram_discordant", "bacteria_seen": "bacteria_on_gram_viral"}.get(g), ax_trace=a1, ax_splash=a2, ax_body=a3, ax_bench=a4,
                        contamination_score=round(score, 2)))
    return pd.DataFrame(out)
