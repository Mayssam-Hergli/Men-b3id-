"""Suspect analysis: where do unexpected positives concentrate, and does it survive stratification?

In plain words:
 1. OUTCOME : each test is an 'unexpected positive' or not.
 2. FACTORS : every column that could be a suspect (hood, operator, lots, well, ...), found in the data.
 3. RATES   : for each level, k/n unexpected vs the rest of the lab + Fisher exact test (small n => caveat).
 4. STRATA  : "operator A looks guilty, but is it only because A always used hood 2?"
              -> compare A's top level vs the rest INSIDE each level of B, pooled with an exact test.
              If the effect vanishes inside the strata, B explains A. If A and B never vary
              independently, the data cannot separate them (we say so instead of guessing).
We only ever say ASSOCIATION. 'Robust association' = survives every stratification we could do.
"""
import numpy as np, pandas as pd
from scipy.stats import fisher_exact, hypergeom
from .config import (C, ALPHA, SMALL_N, FACTOR_KEYS, FACTOR_EXCLUDE, FACTOR_MAX_LEVELS, DATE_BUCKET,
                     ATTENUATION, UNEXPECTED_MAX_SIGNS)

MISSING = "(missing)"
PIPELINE_COLS = {"run_recomputed", "cn_hoods", "ic_ct", "ic_limit", "ic_status"}
# derived factor -> the factor it is computed from: they are collinear BY CONSTRUCTION, not confounders
DERIVED_FROM = {"cn_blind_spot": "hood"}
NOT_FACTORS = ("test", "sample", "run", "family", "reported", "retest_of", "declared", "date", "patient", "age",
               "ct_threshold", "result_status", "fever", "headache", "neck", "appearance")  # ids, outcomes, symptoms


# ---------------------------------------------------------------- 1. outcome
def outcomes(big, v):
    """Two definitions, both per test (indexed like big):
    unexpected       = detected target AND (our verdict is not CONFIRMED_POSITIVE OR <= 1 CSF sign)
    unexpected_indep = detected target AND <= 1 CSF sign  (never looks at our verdict -> no circularity:
                       the verdict's bench axis already uses the hood, so we also test without it)."""
    vv = v.set_index("test_id").reindex(big[C["test"]].values)
    detected = vv["target"].notna()
    few_signs = vv["n_signs"].fillna(99) <= UNEXPECTED_MAX_SIGNS
    y = (detected & ((vv["final_call"] != "CONFIRMED_POSITIVE") | few_signs)).astype(int)
    y_ind = (detected & few_signs).astype(int)
    return y.reset_index(drop=True), y_ind.reset_index(drop=True)


# ---------------------------------------------------------------- 2. factors
def discover_factors(big, d=None):
    """Candidate suspects. Configured ones first, then any other low-cardinality text column of
    tests / runs / samples. Plus two derived factors: date bucket and CN blind spot."""
    F, used = {}, set()
    for key in FACTOR_KEYS:
        col = C.get(key)
        if col in big.columns and col not in used:
            F[key] = big[col]; used.add(col)
    if C["date"] in big.columns:
        dt = pd.to_datetime(big[C["date"]], errors="coerce")
        F["date_bucket"] = dt.dt.to_period(DATE_BUCKET).dt.start_time.dt.strftime("week of %Y-%m-%d").where(dt.notna())
    if "cn_hoods" in big.columns and C["hood"] in big.columns:
        F["cn_blind_spot"] = pd.Series([("yes" if str(h) not in [str(x) for x in (cn or [])] else "no")
                                        for h, cn in zip(big[C["hood"]], big["cn_hoods"])], index=big.index)
    skip = used | PIPELINE_COLS | {C[k] for k in NOT_FACTORS if k in C}
    raw = None
    if d is not None:
        raw = set().union(*[set(d[t].columns) for t in ("tests", "runs", "samples") if t in d])
    for col in big.columns:
        if col in skip or (raw is not None and col not in raw): continue
        if any(x in str(col).lower() for x in FACTOR_EXCLUDE): continue
        s = big[col]
        if pd.api.types.is_numeric_dtype(s) or s.map(lambda x: isinstance(x, (list, dict))).any(): continue
        k = s.nunique(dropna=True)
        if 2 <= k <= FACTOR_MAX_LEVELS and k < 0.5 * len(s):
            F[str(col)] = s
    F = pd.DataFrame(F).reset_index(drop=True)
    F = F.apply(lambda s: s.map(lambda x: MISSING if pd.isna(x) or str(x).strip() == "" else str(x).strip()))
    return F[[c for c in F.columns if F[c].nunique() >= 2]]


# ---------------------------------------------------------------- 3. rates
def _or(a, b, c, d):
    """Odds ratio with +0.5 in every cell (Haldane) so a zero never gives 0 or infinity."""
    return ((a + .5) * (d + .5)) / ((b + .5) * (c + .5))


def bh(p):
    """Benjamini-Hochberg q-values (we test many levels: some small p-values are expected by chance)."""
    p = np.asarray(p, float); n = len(p)
    if n == 0: return p
    o = np.argsort(p); q = p[o] * n / np.arange(1, n + 1)
    q = np.minimum.accumulate(q[::-1])[::-1]
    out = np.empty(n); out[o] = np.minimum(q, 1); return out


def caveat(n, k, N, K):
    exp = n * K / N if N else 0
    notes = []
    if n < SMALL_N: notes.append(f"only {n} tests")
    if exp < 5: notes.append(f"expected count {exp:.1f} < 5: exact test, wide uncertainty")
    if k <= 2: notes.append(f"{k} event(s): one more or less changes the picture")
    return "; ".join(notes)


def rate_table(F, y):
    rows, N, K = [], len(y), int(y.sum())
    for f in F.columns:
        for lvl in sorted(F[f].unique()):
            m = (F[f] == lvl).values
            n, k = int(m.sum()), int(y[m].sum()); b, c = n - k, K - k; dd = (N - n) - c
            _, p2 = fisher_exact([[k, b], [c, dd]])
            _, p1 = fisher_exact([[k, b], [c, dd]], alternative="greater")
            rows.append(dict(factor=f, level=lvl, n=n, unexpected=k, rate=k / n if n else np.nan,
                             rate_rest=c / (N - n) if N > n else np.nan, odds_ratio=_or(k, b, c, dd),
                             p_fisher=p2, p_enrich=p1, caveat=caveat(n, k, N, K)))
    R = pd.DataFrame(rows)
    if len(R): R["q_bh"] = bh(R["p_fisher"])
    return R


# ---------------------------------------------------------------- 4. stratification
def exact_stratified(strata):
    """Exact test that `top` is enriched, controlling for strata (exact version of Cochran-Mantel-Haenszel).
    strata: list of (a, n1, K, N) = events in top, tests in top, events in stratum, tests in stratum.
    Under 'no association inside strata', a ~ Hypergeometric(N, K, n1) in each stratum independently;
    the total sum(a) has the convolution of those distributions. p = P(sum >= observed)."""
    dist, obs = np.array([1.0]), 0
    for a, n1, K, N in strata:
        dist = np.convolve(dist, hypergeom.pmf(np.arange(0, min(n1, K) + 1), N, K, n1))
        obs += a
    return float(dist[obs:].sum()) if obs < len(dist) else 0.0


def mh_or(strata):
    """Mantel-Haenszel pooled odds ratio (+0.5 per cell): the odds ratio 'after controlling for B'."""
    num = den = 0.0
    for a, n1, K, N in strata:
        b, c = n1 - a, K - a; d = N - n1 - c; n = N + 2
        num += (a + .5) * (d + .5) / n; den += (b + .5) * (c + .5) / n
    return num / den if den else np.inf


def top_level(rates, f):
    """The most suspicious level of factor f: smallest enrichment p, then highest rate, then most tests."""
    r = rates[rates["factor"] == f].sort_values(["p_enrich", "rate", "n"], ascending=[True, False, False])
    return r.iloc[0] if len(r) else None


def stratify_pair(F, y, a, top, b):
    """Top level of A vs rest of A, inside each level of B."""
    is_top = (F[a] == top).values
    strata, rows = [], []
    for lvl in sorted(F[b].unique()):
        m = (F[b] == lvl).values
        n1, a_ = int((m & is_top).sum()), int(y[m & is_top].sum())
        N, K = int(m.sum()), int(y[m].sum())
        overlap = 0 < n1 < N                        # both groups (top level and rest of A) present
        informative = overlap and 0 < K < N          # ... and the outcome varies in this stratum
        if informative: strata.append((a_, n1, K, N))
        rows.append(dict(level_b=lvl, n_top=n1, k_top=a_, rate_top=a_ / n1 if n1 else np.nan, overlap=overlap,
                         n_rest=N - n1, k_rest=K - a_, rate_rest=(K - a_) / (N - n1) if N > n1 else np.nan,
                         informative=informative))
    return strata, rows


def stratification(F, y, rates):
    long_rows, pair_rows = [], []
    N, K = len(y), int(y.sum())
    for a in F.columns:
        # (i) tidy long table: rate of every level of A inside every level of B
        for b in F.columns:
            if a == b: continue
            g = pd.DataFrame({"A": F[a], "B": F[b], "y": y}).groupby(["A", "B"])["y"].agg(["size", "sum"]).reset_index()
            for _, r in g.iterrows():
                long_rows.append(dict(factor_a=a, level_a=r["A"], factor_b=b, level_b=r["B"],
                                      n=int(r["size"]), unexpected=int(r["sum"]), rate=r["sum"] / r["size"]))
        # (ii) before / after: does A's top level stay enriched once we control for B?
        t = top_level(rates, a)
        if t is None: continue
        crude_p, crude_or = t["p_enrich"], t["odds_ratio"]
        for b in F.columns:
            if a == b: continue
            strata, rows = stratify_pair(F, y, a, t["level"], b)
            n_ovl = int(sum(r["n_top"] for r in rows if r["overlap"]))   # top-level tests that HAVE a comparison group
            if DERIVED_FROM.get(a) == b or DERIVED_FROM.get(b) == a:
                p, orr, status = np.nan, np.nan, "BY_CONSTRUCTION"
            elif not strata:
                p, orr, status = np.nan, np.nan, "NOT_SEPARABLE"
            else:
                p, orr = exact_stratified(strata), mh_or(strata)
                if crude_p >= ALPHA:
                    status = "APPEARS_WHEN_STRATIFIED" if p < ALPHA else "NO_CRUDE_ASSOCIATION"
                elif p < ALPHA:
                    status = "PERSISTS"
                elif np.log(max(orr, 1e-9)) < ATTENUATION * np.log(crude_or):
                    status = "DISAPPEARS"
                else:
                    status = "WEAKENED_LOW_POWER"
                if status in ("PERSISTS", "WEAKENED_LOW_POWER") and n_ovl < 0.5 * t["n"]:
                    status = "PARTLY_SEPARABLE"          # most of the top level sits where A and B never vary apart
            pair_rows.append(dict(factor_a=a, top_level=t["level"], factor_b=b,
                                  rate_top=t["rate"], rate_rest=t["rate_rest"], or_before=crude_or,
                                  p_before=crude_p, or_after=orr, p_after=p, informative_strata=len(strata),
                                  n_top_overlap=n_ovl, n_top=int(t["n"]), status=status,
                                  disappears=status == "DISAPPEARS",
                                  within=" | ".join(f"{r['level_b']}: {r['k_top']}/{r['n_top']} vs {r['k_rest']}/{r['n_rest']}"
                                                    for r in rows if r["n_top"] and r["n_rest"])))
    return pd.DataFrame(long_rows), pd.DataFrame(pair_rows)


LABEL_ORDER = {"ROBUST_ASSOCIATION": 0, "ASSOCIATION_NOT_SEPARABLE": 1, "ASSOCIATION_LOW_POWER": 2,
               "EXPLAINED_BY_OTHER_FACTOR": 3, "NO_SIGNAL": 4}


def suspects(rates, pairs):
    rows = []
    for f in rates["factor"].unique():
        t = top_level(rates, f)
        p = pairs[pairs["factor_a"] == f] if len(pairs) else pairs
        by = lambda s: sorted(p.loc[p["status"] == s, "factor_b"]) if len(p) else []
        dis, ns = by("DISAPPEARS"), by("NOT_SEPARABLE") + by("PARTLY_SEPARABLE")
        low, per = by("WEAKENED_LOW_POWER"), by("PERSISTS")
        if t["p_enrich"] >= ALPHA or t["unexpected"] == 0:
            label, say = "NO_SIGNAL", "no enrichment beyond chance"
        elif dis:
            label, say = "EXPLAINED_BY_OTHER_FACTOR", "association disappears when controlling for " + ", ".join(dis)
        elif ns:
            label, say = "ASSOCIATION_NOT_SEPARABLE", "association; the data cannot separate it from " + ", ".join(ns)
        elif low:
            label, say = "ASSOCIATION_LOW_POWER", "association weakens (too few tests) when controlling for " + ", ".join(low)
        else:
            label, say = "ROBUST_ASSOCIATION", "association survives stratification by every other factor"
        rows.append(dict(factor=f, level=t["level"], n=int(t["n"]), unexpected=int(t["unexpected"]),
                         rate=t["rate"], rate_rest=t["rate_rest"], odds_ratio=t["odds_ratio"],
                         p_enrich=t["p_enrich"], q_bh=t["q_bh"], label=label, interpretation=say,
                         persists_vs=", ".join(per), disappears_vs=", ".join(dis),
                         not_separable_vs=", ".join(ns), low_power_vs=", ".join(low), caveat=t["caveat"]))
    S = pd.DataFrame(rows)
    if len(S):
        # ties: configured factors (config order) before derived/discovered ones; names never decide
        prio = {f: i for i, f in enumerate(FACTOR_KEYS + ["date_bucket", "cn_blind_spot"])}
        S["_o"] = S["label"].map(LABEL_ORDER); S["_p"] = S["factor"].map(prio).fillna(len(prio))
        S = (S.sort_values(["_o", "p_enrich", "rate", "_p", "factor"], ascending=[True, True, False, True, True])
              .drop(columns=["_o", "_p"]).reset_index(drop=True))
    return S


def _analyse_outcome(F, y):
    rates = rate_table(F, y)
    long, pairs = stratification(F, y, rates)
    return rates, long, pairs, suspects(rates, pairs)


def headline(S, y):
    if not len(S) or S.iloc[0]["label"] == "NO_SIGNAL":
        return f"No factor level is enriched in unexpected positives ({int(y.sum())} events): no suspect."
    s = S.iloc[0]
    return (f"{s['factor']} = {s['level']}: {s['unexpected']}/{s['n']} unexpected positives ({s['rate']:.0%}) "
            f"vs {s['rate_rest']:.0%} elsewhere (one-sided Fisher p={s['p_enrich']:.3g}, BH q={s['q_bh']:.3g}). "
            f"{s['interpretation'].capitalize()}. This is an association, not a proven cause.")


def analyse(big, v, kinds, wide, runs_q, d=None):
    y, y_ind = outcomes(big, v)
    F = discover_factors(big, d)
    rates, long, pairs, S = _analyse_outcome(F, y.values)
    _, _, pairs_i, S_i = _analyse_outcome(F, y_ind.values)
    top = (S.iloc[0]["factor"], S.iloc[0]["level"]) if len(S) and S.iloc[0]["label"] != "NO_SIGNAL" else None
    top_i = (S_i.iloc[0]["factor"], S_i.iloc[0]["level"]) if len(S_i) and S_i.iloc[0]["label"] != "NO_SIGNAL" else None
    if top == top_i:
        sens = "Same top suspect when the outcome ignores our verdicts (CSF signs only): the finding is not circular."
    else:
        row = S_i[(S_i["factor"] == top[0]) & (S_i["level"] == top[1])] if top else S_i.iloc[0:0]
        if top is None:
            r = S_i.iloc[0]
            where = (f"with our verdicts no level is enriched; this one is {r['label']} "
                     f"({int(r['unexpected'])}/{int(r['n'])}, p={r['p_enrich']:.3g}, BH q={r['q_bh']:.3g})")
        elif len(row):
            where = f"{top[0]} = {top[1]} is still {row.iloc[0]['label']} (rank {row.index[0] + 1})"
        else:
            where = f"{top[0]} = {top[1]} is not ranked"
        sens = (f"Sensitivity check: with the verdict-free outcome (CSF signs only) the top suspect becomes "
                f"{top_i[0] + ' = ' + top_i[1] if top_i else 'none'}; {where}. Report both.")
    return dict(factors=F, y=y, y_indep=y_ind, test_ids=big[C["test"]].reset_index(drop=True),
                rates=rates, strat_long=long, strat_pairs=pairs, suspects=S, suspects_indep=S_i,
                top=top, top_indep=top_i, headline=headline(S, y), sensitivity=sens)
