"""Independent checks behind Youssef's AI_LEDGER items (#1, #3, #9, #2). Reproducible evidence, not part of the pipeline.

python tools/verify_ledger.py <data_folder> [<data_folder> ...]   (e.g. fake_data data/real)

 #1  exact stratified test (stats.exact_stratified) vs
       (a) R's documented example: mantelhaen.test(Rabbits, exact=TRUE) -> S = 16, p = 0.03994 (two-sided)
       (b) brute-force enumeration of every 2x2xK table with math.comb (no scipy, no convolution)
       (c) statsmodels StratifiedTable (asymptotic CMH, so close but not equal on small counts)
 #3  sensitivity of the suspect labels to ATTENUATION (0.25 / 0.5 / 0.75)
 #9  false-alarm rate of the replay: shuffle the outcome across tests (no real hood effect), count replays that alarm
 #2  top suspect under both outcome definitions
"""
import os, sys, math, itertools
import numpy as np, pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path: sys.path.insert(0, ROOT)
from engine import pipeline, stats, replay as replay_mod


# ------------------------------------------------------------------ #1
def brute_force(strata, two_sided=False):
    """Enumerate every combination of per-stratum counts; exact conditional distribution of sum(a)."""
    supports, pmfs = [], []
    for a, n1, K, N in strata:
        lo, hi = max(0, n1 + K - N), min(n1, K)
        xs = list(range(lo, hi + 1)); tot = math.comb(N, n1)
        supports.append(xs); pmfs.append([math.comb(K, x) * math.comb(N - K, n1 - x) / tot for x in xs])
    obs = sum(s[0] for s in strata)
    dist = {}
    for combo in itertools.product(*[range(len(x)) for x in supports]):
        s = sum(supports[i][j] for i, j in enumerate(combo))
        dist[s] = dist.get(s, 0.0) + math.prod(pmfs[i][j] for i, j in enumerate(combo))
    if two_sided:                                    # R's rule: sum of probabilities <= P(observed)
        po = dist.get(obs, 0.0)
        return sum(p for p in dist.values() if p <= po * (1 + 1e-7))
    return sum(p for s, p in dist.items() if s >= obs)


def two_sided_conv(strata):
    """Two-sided p from the SAME convolution as stats.exact_stratified (to compare with R)."""
    from scipy.stats import hypergeom
    dist, obs = np.array([1.0]), 0
    for a, n1, K, N in strata:
        dist = np.convolve(dist, hypergeom.pmf(np.arange(0, min(n1, K) + 1), N, K, n1)); obs += a
    return float(dist[dist <= dist[obs] * (1 + 1e-7)].sum())


def check_1(R):
    out = ["## #1 exact stratified test", ""]
    # (a) R documentation example, ?mantelhaen.test: Rabbits array, 5 strata, column-major 2x2 cells (a, c, b, d)
    rabbits = [(0, 0, 6, 5), (3, 0, 3, 6), (6, 2, 0, 4), (5, 6, 1, 0), (2, 5, 0, 0)]
    strata = [(a, a + b, a + c, a + b + c + d) for a, c, b, d in rabbits]
    S = sum(s[0] for s in strata)
    p2, p2b = two_sided_conv(strata), brute_force(strata, two_sided=True)
    out += [f"(a) R ?mantelhaen.test Rabbits example: S = {S} (R: 16); two-sided p ours = {p2:.5f}, "
            f"brute force = {p2b:.5f} (R documents 0.03994); one-sided greater ours = {stats.exact_stratified(strata):.5f}", ""]
    # (b)+(c) real pairs from the pipeline's own stratification
    try:
        from statsmodels.stats.contingency_tables import StratifiedTable
    except ImportError:
        StratifiedTable = None
    S_ = R["stats"]; F, y = S_["factors"], S_["y"].values
    pairs = S_["strat_pairs"]
    pairs = pairs[pairs["p_after"].notna()].sort_values("p_after").head(6)
    out += ["| A (top level) | controlling for B | strata | p exact (ours) | p brute force | |diff| | p CMH asymptotic (statsmodels, one-sided) | MH OR ours (+0.5) | MH OR statsmodels |",
            "|---|---|---|---|---|---|---|---|---|"]
    worst = 0.0
    for _, r in pairs.iterrows():
        strata, _ = stats.stratify_pair(F, y, r["factor_a"], r["top_level"], r["factor_b"])
        p_ours, p_bf = stats.exact_stratified(strata), brute_force(strata)
        worst = max(worst, abs(p_ours - p_bf))
        p_sm = or_sm = float("nan")
        if StratifiedTable is not None:
            tabs = [np.array([[a, n1 - a], [K - a, N - n1 - K + a]], float) for a, n1, K, N in strata]
            st = StratifiedTable(tabs)
            res = st.test_null_odds(correction=True)
            z_sign = 1 if st.oddsratio_pooled > 1 else -1
            p_sm = res.pvalue / 2 if z_sign > 0 else 1 - res.pvalue / 2
            or_sm = st.oddsratio_pooled
        out.append(f"| {r['factor_a']} = {r['top_level']} | {r['factor_b']} | {len(strata)} | {p_ours:.6g} | {p_bf:.6g} | "
                   f"{abs(p_ours - p_bf):.1e} | {p_sm:.4g} | {r['or_after']:.3g} | {or_sm:.3g} |")
    out += ["", f"Largest |exact - brute force| = {worst:.1e}", ""]
    return out, worst


# ------------------------------------------------------------------ #3
def check_3(R, name):
    out = [f"## #3 ATTENUATION sensitivity ({name})", ""]
    big, v, kinds, wide, rq, d = R["big"], R["verdicts"], R["kinds"], R["wide"], R["run_audit"], R["data"]
    keep = stats.ATTENUATION
    res = {}
    try:
        for att in (0.25, 0.5, 0.75):
            stats.ATTENUATION = att
            S = stats.analyse(big, v, kinds, wide, rq, d)
            res[att] = (S["suspects"].set_index(["factor", "level"])["label"],
                        S["strat_pairs"]["status"].value_counts().to_dict(),
                        S["strat_pairs"].set_index(["factor_a", "factor_b"])["status"], S["headline"])
    finally:
        stats.ATTENUATION = keep
    base_lab, _, base_pairs, _ = res[0.5]
    for att, (lab, counts, prs, head) in res.items():
        ch = (lab != base_lab.reindex(lab.index)).sum(); chp = (prs != base_pairs.reindex(prs.index)).sum()
        out.append(f"- ATTENUATION = {att}: {ch} suspect label(s) and {chp} pair status(es) differ from 0.5; "
                   f"DISAPPEARS pairs = {counts.get('DISAPPEARS', 0)}, WEAKENED_LOW_POWER = {counts.get('WEAKENED_LOW_POWER', 0)}. Top: {head[:110]}")
    # where does each attenuated pair sit? stratified log-OR / crude log-OR for pairs that lost significance
    p = R["stats"]["strat_pairs"]
    p = p[(p["p_before"] < stats.ALPHA) & (p["p_after"] >= stats.ALPHA)]
    if len(p):
        frac = np.log(p["or_after"].clip(lower=1e-9)) / np.log(p["or_before"])
        out.append(f"- pairs that lose significance after stratification: {len(p)}; retained share of crude log-OR: "
                   + ", ".join(f"{a}|{b}: {f:.2f}" for a, b, f in zip(p["factor_a"], p["factor_b"], frac)))
    out.append("")
    return out


# ------------------------------------------------------------------ #9
def check_9(R, name, n_perm=200, seed=0):
    out = [f"## #9 replay false-alarm rate under no effect ({name})", ""]
    S = R["stats"]; y = S["y_indep"].values
    real = R["replay"]["alarms"]
    rng = np.random.default_rng(seed); any_alarm = 0; n_alarms = []; as_strong = 0
    first_step = int(real["step"].min()) if len(real) else None
    first_p = float(real.loc[real["step"] == first_step, "p"].min()) if len(real) else None
    for _ in range(n_perm):
        Sp = dict(S); Sp["y_indep"] = pd.Series(rng.permutation(y))
        A = replay_mod.replay(R["big"], R["kinds"], R["wide"], Sp, R["expect"])["alarms"]
        any_alarm += len(A) > 0; n_alarms.append(len(A))
        if first_step is not None and len(A):
            as_strong += bool(((A["step"] <= first_step) & (A["p"] <= first_p)).any())
    out += [f"- events (verdict-free outcome): {int(y.sum())} of {len(y)} tests; real replay: {len(real)} alarming level(s)",
            f"- {n_perm} shuffles of the outcome across tests (destroys any hood/run link, keeps the event count):",
            f"  at least one alarm in {any_alarm}/{n_perm} = {any_alarm / n_perm:.0%} of replays; mean alarming levels {np.mean(n_alarms):.2f}"]
    if first_step is not None:
        out.append(f"- real first alarm: step {first_step}, p = {first_p:.3g}. Shuffled replays with an alarm as early AND as small a p: "
                   f"{as_strong}/{n_perm} = {as_strong / n_perm:.0%} (a permutation 'global' p for the earliest alarm)")
    out.append("")
    return out, any_alarm / n_perm


# ------------------------------------------------------------------ #2
def check_2(R, name):
    S = R["stats"]
    def top(df):
        if not len(df) or df.iloc[0]["label"] == "NO_SIGNAL": return "none"
        r = df.iloc[0]; return f"{r['factor']} = {r['level']} ({r['unexpected']}/{r['n']}, {r['label']}, p={r['p_enrich']:.3g})"
    return [f"## #2 top suspect by outcome definition ({name})", "",
            f"- verdict-based outcome: {top(S['suspects'])}", f"- verdict-free outcome (CSF signs only): {top(S['suspects_indep'])}",
            f"- {S['sensitivity']}", ""]


if __name__ == "__main__":
    folders = sys.argv[1:] or ["fake_data"]
    lines = ["# Ledger verification output (tools/verify_ledger.py)", ""]
    for f in folders:
        R = pipeline.run(f)
        lines += [f"# Dataset: {f}", ""]
        o, _ = check_1(R); lines += o
        lines += check_3(R, f)
        o, _ = check_9(R, f); lines += o
        lines += check_2(R, f)
    txt = "\n".join(lines)
    os.makedirs(os.path.join(ROOT, "outputs"), exist_ok=True)
    with open(os.path.join(ROOT, "outputs", "ledger_checks.md"), "w", encoding="utf-8") as fh:
        fh.write(txt)
    print(txt)
