"""Replay: would ALETHEIA have raised the alarm earlier, using only what was known at the time?

Runs are replayed in date order. After each run we recompute, on PAST runs only:
  - for every factor level: unexpected positives k/n vs the rest of the lab + one-sided Fisher p;
  - the rules.py bench axis (per-hood share of low-CSF-support positives / lab-wide share).
A level ALARMS when k >= REPLAY_MIN_EVENTS, rate >= REPLAY_MIN_RATIO x rest, and p < REPLAY_ALPHA.
The outcome used is the verdict-free one (detected target with <= 1 CSF sign): our final verdicts were
computed with ALL the data, so using them here would leak the future into the past.
Caveat (in the report): scanning many levels after every run inflates false alarms; an alarm is a
'go and look' signal for the technician, not a conclusion."""
import numpy as np, pandas as pd
from scipy.stats import fisher_exact
from .config import C, REPLAY_MIN_EVENTS, REPLAY_MIN_RATIO, REPLAY_ALPHA, CONTACT_TRACING_WORDS
from .rules import bench_ratios


def replay(big, kinds, wide, S, expect=None):
    F, y = S["factors"], S["y_indep"].values
    b = big.reset_index(drop=True)
    dates = pd.to_datetime(b[C["date"]], errors="coerce") if C["date"] in b else pd.Series(pd.NaT, index=b.index)
    order = (pd.DataFrame({"run": b[C["run"]], "date": dates}).groupby("run")["date"].min()
             .reset_index().sort_values(["date", "run"], na_position="last").reset_index(drop=True))
    rows, bench_rows = [], []
    for step, rr in order.iterrows():
        seen = b[C["run"]].isin(order["run"].iloc[:step + 1]).values
        N, K = int(seen.sum()), int(y[seen].sum())
        for f in F.columns:
            for lvl in sorted(F.loc[seen, f].unique()):
                m = seen & (F[f] == lvl).values
                n, k = int(m.sum()), int(y[m].sum()); c = K - k; rest = N - n
                rate, rate_rest = k / n, (c / rest if rest else np.nan)
                p = fisher_exact([[k, n - k], [c, rest - c]], alternative="greater")[1] if rest else 1.0
                ratio = rate / rate_rest if rate_rest else (np.inf if k else np.nan)
                rows.append(dict(step=step + 1, run=rr["run"], date=rr["date"], factor=f, level=lvl, n=n, unexpected=k,
                                 rate=rate, rate_rest=rate_rest, ratio=ratio, p=p,
                                 alarm=bool(k >= REPLAY_MIN_EVENTS and ratio >= REPLAY_MIN_RATIO and p < REPLAY_ALPHA)))
        for hood, ratio in bench_ratios(b[seen], kinds, wide, expect).items():
            bench_rows.append(dict(step=step + 1, run=rr["run"], date=rr["date"], hood=hood, bench_ratio=ratio,
                                   bench_axis=float(np.clip(ratio - 1, 0, 1))))
    T = pd.DataFrame(rows)
    A = (T[T["alarm"]].sort_values(["step", "p"]).groupby(["factor", "level"], as_index=False).first()
         .sort_values(["step", "p"]).reset_index(drop=True)) if len(T) else T
    events = pd.DataFrame({"run": b[C["run"]], "date": dates, "y": y})
    events = events[events["y"] == 1]
    return dict(timeline=T, bench=pd.DataFrame(bench_rows), alarms=A, order=order,
                headline=_headline(A, events, order, S.get("top")), events=events)


def _headline(A, events, order, top):
    if not len(A):
        return "No factor level crossed the alarm threshold at any point of the replay."
    pick = A[(A["factor"] == top[0]) & (A["level"] == top[1])] if top else A.iloc[0:0]
    first = pick.iloc[0] if len(pick) else A.iloc[0]
    after = events[events["date"] > first["date"]]
    last = events["date"].max()
    days = (last - first["date"]).days if pd.notna(last) and pd.notna(first["date"]) else None
    when = f"{first['date']:%Y-%m-%d}" if pd.notna(first["date"]) else "?"
    vs = f"x{first['ratio']:.1f} the rest of the lab" if np.isfinite(first["ratio"]) else "none elsewhere"
    s = (f"Alarm on {first['factor']} = {first['level']} would have fired after run {int(first['step'])}/{len(order)} "
         f"({first['run']}, {when}): {int(first['unexpected'])}/{int(first['n'])} unexpected so far, {vs}, p={first['p']:.3g}.")
    if days is not None and days > 0:
        s += f" That is {days} days before the last unexpected positive; {len(after)} unexpected positive(s) came after it."
    if len(A) > 1:
        s += f" ({len(A)} factor levels alarmed during the replay; first overall: {A.iloc[0]['factor']} = {A.iloc[0]['level']} at run {int(A.iloc[0]['step'])}.)"
    return s + " An alarm is a 'go and look' signal for the technician, not proof of a cause."


def contact_tracing_date(log):
    """First lab-log (P-08) entry whose text mentions contact tracing (CONTACT_TRACING_WORDS) -> (date, text), else (None, None)."""
    if log is None or not len(log) or C["log_event"] not in log or C["log_date"] not in log:
        return None, None
    txt = log[C["log_event"]].astype(str)
    hit = log[txt.str.lower().apply(lambda t: any(w in t for w in CONTACT_TRACING_WORDS))].copy()
    hit["d"] = pd.to_datetime(hit[C["log_date"]], errors="coerce")
    hit = hit.dropna(subset=["d"]).sort_values("d")
    return (hit["d"].iloc[0], str(hit[C["log_event"]].iloc[0])) if len(hit) else (None, None)


def early_warning(replay_result, top=None, log=None, tracing_date=None):
    """The brief's sentence, computed: 'alarm on run N (day d), X days before the contact tracing'.
    The alarm is the top suspect's first alarm if it has one, else the first alarm of the replay.
    tracing_date (entered by hand) wins over the lab log. Days are calendar days; day 1 = first run's date."""
    A, order, events = replay_result["alarms"], replay_result["order"], replay_result["events"]
    first = pd.to_datetime(order["date"]).min() if len(order) else pd.NaT
    day = lambda d: int((d - first).days) + 1 if pd.notna(d) and pd.notna(first) else None
    src = None
    if tracing_date is not None and pd.notna(pd.to_datetime(tracing_date, errors="coerce")):
        tdate, src = pd.to_datetime(tracing_date), "entered by hand"
    else:
        tdate, text = contact_tracing_date(log)
        src = f"lab log: “{text}”" if text else None
    out = dict(n_runs=len(order), alarm=False, factor=None, level=None, step=None, run=None, alarm_date=None, alarm_day=None,
               tracing_date=tdate, tracing_day=day(tdate), tracing_source=src, days_before_tracing=None,
               unexpected_after_alarm=None, last_unexpected_date=events["date"].max() if len(events) else None)
    if not len(A):
        return out
    pick = A[(A["factor"] == top[0]) & (A["level"].astype(str) == str(top[1]))] if top else A.iloc[0:0]
    a = (pick if len(pick) else A).iloc[0]
    ad = pd.to_datetime(a["date"])
    out.update(alarm=True, factor=a["factor"], level=a["level"], step=int(a["step"]), run=a["run"], alarm_date=ad, alarm_day=day(ad),
               unexpected_after_alarm=int((events["date"] > ad).sum()) if len(events) else 0)
    if tdate is not None and pd.notna(ad):
        out["days_before_tracing"] = int((tdate - ad).days)
    return out
