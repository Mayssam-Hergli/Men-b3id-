"""00 · Digital twin: the whole PCR operation, end to end, driven by the real pipeline output.

Four views of the same lab:
  1. Lab replay      runs play in date order: samples flow ward -> operator -> hood -> cycler -> run QC -> verdict,
                     the plate of the current run, the replay alarms (past data only) and an event feed.
  2. Follow a sample one test through every station, down to its leaf in the Merkle seal.
  3. What-if         move the engine's thresholds / weights and watch the verdicts change.
  4. Tamper test     change one Ct (or one verdict) and watch the seal break.
Simulated data only (BIOCRYPT 1.0 exercise) - never clinical data."""
import os, html, json, time, shutil, tempfile, threading, contextlib
import numpy as np, pandas as pd
import streamlit as st
import plotly.graph_objects as go

from engine import pipeline, load, rules
from engine.config import (C, CT_MAX, W, SPLASH_DIST, SPLASH_MIN_DELTA_CT, WBC_HIGH, PROTEIN_HIGH, GLUCOSE_LOW,
                           LOW_SUPPORT_FRAC, FILE_LABEL)
from engine.rules import _pos, clinical, gram_check, read_gram, detected_targets
from engine.seal import merkle, _h
from engine.findings import pitch_numbers
from engine.replay import contact_tracing_date
from ui_style import (SURF, PAGE, INK, INK2, MUTED, GRID, AXIS, CAT, STATUS, CALL, SYMBOL, PAPER, NAVY, ORANGE, SLATE,
                      layout, tile, badge, call_badge)

FACTOR_OF = {"dept": "dept", "operator": "operator", "hood": "hood", "cycler": "cycler"}   # flow stage -> stats factor
SPEED = {"slow": 2.6, "normal": 1.6, "fast": 0.9}
# One lock for every engine run in this process: the what-if patches thresholds inside engine.rules, so a pipeline
# run (app.run_cached, the tamper test) must never interleave with it.
ENGINE_LOCK = threading.Lock()
_MEMO = {}


def esc(x):
    return html.escape(str(x))


def short(x, n=18):
    x = str(x)
    return x if len(x) <= n else x[:n - 1] + "…"


# ====================================================================== static model of the lab (once per pipeline result)
def model(R, VB):
    key = id(R)
    if key in _MEMO:
        return _MEMO[key]
    order = R["replay"]["order"].copy()
    order["run"] = order["run"].astype(str)
    step_of = {r: i + 1 for i, r in enumerate(order["run"])}
    F = pd.DataFrame({"test_id": VB["test_id"].astype(str), "run": VB[C["run"]].astype(str)})
    F["step"] = F["run"].map(step_of)
    stages = []                                            # (title, column values) - only columns the data has
    for title, logical in [("Ward", "dept"), ("Operator", "operator"), ("Setup hood", "hood"), ("Thermocycler", "cycler")]:
        c = C[logical]
        if c in VB and VB[c].notna().any():
            F[logical] = VB[c].fillna("—").astype(str).values
            stages.append((title, logical))
    F["qc"] = VB["run_recomputed"].fillna("NO_CONTROLS").astype(str).values
    F["verdict"] = VB["final_call"].astype(str).values
    F["target"] = VB["target"].values
    stages += [("Run QC", "qc"), ("Verdict", "verdict")]
    nodes = {}
    for i, (_, s) in enumerate(stages):
        if s == "verdict":
            vals = [v for v in CALL if v in set(F[s])] or list(CALL)
        elif s == "qc":
            vals = sorted(F[s].unique(), key=lambda v: (v != "VALID", v))
        else:
            vals = sorted(F[s].unique())
        for j, v in enumerate(vals):
            nodes[(s, v)] = (i, 1 - (j + .5) / len(vals), len(vals))
    pairs = list(zip([s for _, s in stages][:-1], [s for _, s in stages][1:]))
    maxcnt = max((F.groupby([a, b]).size().max() for a, b in pairs), default=1)
    M = dict(order=order, step_of=step_of, F=F, stages=stages, nodes=nodes, pairs=pairs, maxcnt=maxcnt,
             events=build_events(R, VB, order, step_of))
    _MEMO.clear(); _MEMO[key] = M
    return M


def build_events(R, VB, order, step_of):
    """Everything ALETHEIA (or the lab log) would have shown on the control-room feed, run by run."""
    Q, A = R["run_audit"].copy(), R["replay"]["alarms"]
    Q["run_s"] = Q[C["run"]].astype(str)
    ev = []
    for step, rr in order.iterrows():
        k, run = step + 1, rr["run"]
        T = VB[VB[C["run"]].astype(str) == run]
        q = Q[Q["run_s"] == run]
        meta = " · ".join(f"{lab} {esc(T[C[c]].iloc[0])}" for lab, c in
                          [("operator", "operator"), ("cycler", "cycler"), ("kit", "kit_lot"), ("extraction", "ext_lot")]
                          if C[c] in T and len(T) and pd.notna(T[C[c]].iloc[0]))
        ev.append((k, "run", f"<b>{esc(run)}</b> loaded: {len(T)} CSF tests · {meta}", INK2))
        if len(q):
            q = q.iloc[0]
            if q["recomputed"] == "VALID":
                ev.append((k, "qc ok", f"{esc(run)} controls OK: every CP target lit, CN clean", STATUS["good"]))
            else:
                why = []
                if not q["cp_ok"]: why.append("CP failed " + esc(", ".join(q["cp_failed"]) or "(missing)"))
                if not q["cn_ok"]: why.append("CN signal " + esc(", ".join(q["cn_detected"]) or "(missing)"))
                ev.append((k, "qc fail", f"<b>{esc(run)} INVALID on recomputation</b>: " + "; ".join(why), STATUS["critical"]))
            if q.get("disagrees_with_lab"):
                ev.append((k, "mismatch", f"Lab declared <b>{esc(q.get(C['declared']))}</b>, ALETHEIA recomputes <b>{q['recomputed']}</b>", STATUS["warning"]))
            if q.get("blind_spot"):
                ev.append((k, "blind spot", f"CN prepared in {esc(', '.join(map(str, q['cn_hoods'])) or 'no hood')}: "
                                    f"hood {esc(', '.join(q['uncovered_hoods']))} has no negative control on this run", STATUS["warning"]))
        for _, r in T[T["target"].notna()].iterrows():
            i, c, l = CALL[r["final_call"]]
            ev.append((k, i + " positive", f"<b>{esc(r['test_id'])}</b> {esc(r['target'])} Ct {r['ct_min']:.1f} · hood {esc(r[C['hood']])} → <b>{l}</b>", c))
        for _, r in T[(T["target"].isna()) & (T["independent_flag"].notna())].iterrows():
            ev.append((k, "◐ check", f"<b>{esc(r['test_id'])}</b> PCR negative but CSF shows bacteria → possible false negative", MUTED))
        for _, a in (A[A["step"] == k].iterrows() if len(A) else []):
            ratio = f"x{a['ratio']:.1f}" if np.isfinite(a["ratio"]) else "none elsewhere"
            ev.append((k, "alarm", f"<b>ALARM {esc(a['factor'])} = {esc(a['level'])}</b>: {int(a['unexpected'])}/{int(a['n'])} unexpected so far, "
                                f"{ratio} the rest of the lab, p={a['p']:.3g}. Go and look.", STATUS["critical"]))
    log = R["data"].get("log")
    if log is not None and len(log) and C["log_event"] in log:
        dates = pd.to_datetime(order["date"])
        ld = pd.to_datetime(log[C["log_date"]], errors="coerce") if C["log_date"] in log else pd.Series(pd.NaT, index=log.index)
        for d_, (_, e) in zip(ld, log.iterrows()):
            run = str(e.get(C["run"])) if pd.notna(e.get(C["run"])) else None
            if run in step_of:
                k = step_of[run]
            elif pd.notna(d_) and dates.notna().any():
                k = int((dates <= d_).sum()) or 1
            else:
                continue
            ev.append((k, "log", f"lab log {esc(d_.date() if pd.notna(d_) else '')}: <i>{esc(e[C['log_event']])}</i>", MUTED))
    return pd.DataFrame(ev, columns=["step", "icon", "text", "colour"]).sort_values("step", kind="stable").reset_index(drop=True)


# ====================================================================== figures
def flow_fig(M, k, R):
    """The lab as a flow: cumulative tests through every station up to run k; the current run in blue."""
    F, nodes, stages = M["F"], M["nodes"], M["stages"]
    done, cur = F[F["step"] <= k], F[F["step"] == k]
    A = R["replay"]["alarms"]
    fired = {(a["factor"], str(a["level"])) for _, a in A[A["step"] <= k].iterrows()} if len(A) else set()
    alarmed = {(s, lvl) for _, s in stages for f, lvl in fired if FACTOR_OF.get(s) == f}
    bench = R["replay"]["bench"]
    bk = bench[bench["step"] == k] if len(bench) else bench
    bench_k = dict(zip(bk["hood"].astype(str), bk["bench_ratio"])) if len(bk) else {}
    q = R["run_audit"]; q = q[q[C["run"]].astype(str) == M["order"]["run"].iloc[k - 1]]
    cn_h = set(map(str, q.iloc[0]["cn_hoods"])) if len(q) else set()
    unc = set(map(str, q.iloc[0]["uncovered_hoods"])) if len(q) else set()
    BW = .36
    fig = go.Figure()

    def curve(x0, y0, x1, y1):
        t = np.linspace(0, 1, 24); dx = (x1 - x0) / 2
        xs = (1 - t) ** 3 * x0 + 3 * (1 - t) ** 2 * t * (x0 + dx) + 3 * (1 - t) * t ** 2 * (x1 - dx) + t ** 3 * x1
        ys = (1 - t) ** 3 * y0 + 3 * (1 - t) ** 2 * t * y0 + 3 * (1 - t) * t ** 2 * y1 + t ** 3 * y1
        return xs, ys

    for layer, D, colour in [("past", done, "rgba(19,53,91,.16)"), ("now", cur, "rgba(217,98,43,.92)")]:
        for a, b in M["pairs"]:
            for (va, vb), n in D.groupby([a, b]).size().items():
                xa, ya, _ = nodes[(a, va)]; xb, yb, _ = nodes[(b, vb)]
                xs, ys = curve(xa + BW, ya, xb - BW, yb)
                w = 1.2 + 11 * np.sqrt(n / M["maxcnt"])
                fig.add_trace(go.Scatter(x=xs, y=ys, mode="lines", line=dict(color=colour, width=w if layer == "past" else max(w, 2.5)),
                                         hoverinfo="text", hovertext=f"{va} → {vb}: {n} test(s)" + (" on this run" if layer == "now" else " so far"),
                                         showlegend=False))
    cnt_all, cnt_cur = {}, {}
    for _, s in stages:
        cnt_all.update({(s, v): n for v, n in done[s].value_counts().items()})
        cnt_cur.update({(s, v): n for v, n in cur[s].value_counts().items()})
    hx, hy, ht = [], [], []
    for (s, v), (x, y, n) in nodes.items():
        h = min(.78 / n, .17)
        tot, now = cnt_all.get((s, v), 0), cnt_cur.get((s, v), 0)
        border, fill, wdt = AXIS, PAGE, 1
        if s == "verdict": border, wdt = CALL[v][1], 2
        if s == "qc" and v != "VALID": border, wdt = STATUS["critical"], 2
        if now: fill = SLATE
        extra = ""
        if s == "hood":
            br = bench_k.get(v)
            if br is not None and br > 1.3: border, wdt = STATUS["warning"], 2
            bits = [f"bench ×{br:.1f}"] if br is not None else []
            if v in unc and now: bits.append("no CN")
            elif v in cn_h: bits.append("CN ✓")
            extra = "<br>".join(bits)
        if (s, v) in alarmed: border, wdt = STATUS["critical"], 3
        fig.add_shape(type="rect", x0=x - BW, x1=x + BW, y0=y - h / 2, y1=y + h / 2, line=dict(color=border, width=wdt),
                      fillcolor=fill, opacity=1 if (tot or s in ("verdict", "qc")) else .45, layer="above")
        name = CALL[v][0] + " " + esc(CALL[v][2]).replace(" ", "<br>", 1) if s == "verdict"             else esc(("ALARM · " if (s, v) in alarmed else "") + short(v, 20))
        fig.add_annotation(x=x, y=y, text=f"<b>{name}</b><br>{tot}" + (f" <span style='color:{ORANGE}'>+{now}</span>" if now else "")
                           + (f"<br><span style='color:{MUTED};font-size:10px'>{extra}</span>" if extra else ""),
                           showarrow=False, font=dict(color=INK if tot else MUTED, size=11), align="center")
        hx.append(x); hy.append(y); ht.append(f"{v}: {tot} test(s) so far, {now} on this run" + (" · " + extra.replace("<br>", " · ") if extra else ""))
    fig.add_trace(go.Scatter(x=hx, y=hy, mode="markers", marker=dict(size=40, opacity=0), hoverinfo="text", hovertext=ht, showlegend=False))
    for i, (title, _) in enumerate(stages):
        fig.add_annotation(x=i, y=1.07, text=f"<b>{title}</b>", showarrow=False, font=dict(color=INK2, size=12))
    fig.update_xaxes(visible=False, range=[-.42, len(stages) - .58])
    fig.update_yaxes(visible=False, range=[-.04, 1.12])
    return layout(fig, 470, margin=dict(l=6, r=6, t=10, b=6))


def plate_fig(R, VB, run, hood_col, focus=None, h=None):
    """Compact plate of one run. focus = test_id to ring (with its splash reach)."""
    T = VB[VB[C["run"]].astype(str) == str(run)].copy()
    T["pos"] = T[C["well"]].map(_pos)
    ctrl = R["data"]["controls"]; ctrl = ctrl[ctrl[C["run"]].astype(str) == str(run)].copy()
    ctrl["ct_num"] = pd.to_numeric(ctrl[C["ct"]], errors="coerce")
    fig = go.Figure()
    for (hood, fc), g in T.groupby([T[C["hood"]].astype(str), "final_call"]):
        g = g[g["pos"].notna()]
        if not len(g): continue
        ct = g["ct_min"]
        fig.add_trace(go.Scatter(
            x=[p[1] + 1 for p in g["pos"]], y=[p[0] for p in g["pos"]], mode="markers", name=f"{short(hood, 14)} · {CALL[fc][0]}",
            marker=dict(symbol=SYMBOL[fc], size=np.where(ct.notna(), 16 + (CT_MAX - ct.fillna(CT_MAX)) * 1.2, 14),
                        color=hood_col.get(hood, MUTED), line=dict(color=SURF, width=2)),
            customdata=np.stack([g["test_id"], g[C["well"]].astype(str), g["target"].fillna("no target"), ct.round(1).astype(str), g["final_call"]], axis=-1),
            hovertemplate="<b>%{customdata[0]}</b> · well %{customdata[1]}<br>%{customdata[2]} Ct %{customdata[3]}<br>%{customdata[4]}<extra></extra>"))
    for (typ, well), gw in ctrl.groupby([ctrl[C["ctrl_type"]].astype(str), C["well"]]):
        p = _pos(well)
        if not p: continue
        det = gw[gw["ct_num"].notna()]
        fig.add_trace(go.Scatter(x=[p[1] + 1], y=[p[0]], mode="markers+text", text=[typ], showlegend=False,
                                 textfont=dict(color=INK, size=10), marker=dict(symbol="square-open", size=30, color=INK2, line=dict(width=2)),
                                 hovertemplate=f"<b>{esc(typ)}</b> well {esc(well)}<br>" + "<br>".join(f"{esc(t)}: Ct {c:.1f}" for t, c in zip(det[C['t_code']], det['ct_num'])) + "<extra></extra>"))
    if focus is not None:
        r = T[T["test_id"] == focus]
        if len(r) and r.iloc[0]["pos"]:
            p = r.iloc[0]["pos"]
            fig.add_shape(type="circle", x0=p[1] + 1 - SPLASH_DIST, x1=p[1] + 1 + SPLASH_DIST, y0=p[0] - SPLASH_DIST, y1=p[0] + SPLASH_DIST,
                          line=dict(color=CAT[0], width=1.5, dash="dot"))
            fig.add_trace(go.Scatter(x=[p[1] + 1], y=[p[0]], mode="markers", showlegend=False, hoverinfo="skip",
                                     marker=dict(symbol="circle-open", size=34, color=CAT[0], line=dict(width=3))))
    rows = sorted({p[0] for p in T["pos"] if p} | {(_pos(w) or (0, 0))[0] for w in ctrl[C["well"]]}) or [0]
    fig.update_yaxes(autorange="reversed", tickvals=rows, ticktext=[chr(65 + r) for r in rows], showgrid=False, zeroline=False,
                     range=[max(rows) + 1.7, min(rows) - 1.7])
    fig.update_xaxes(dtick=1, showgrid=False, zeroline=False)
    return layout(fig, h or 200 + 55 * len(rows), margin=dict(l=30, r=10, t=10, b=10), legend=dict(orientation="h", y=-.12, font=dict(size=10)))


def feed_html(ev, k, limit=60):
    E = ev[ev["step"] <= k].iloc[::-1].head(limit)
    if not len(E):
        return '<div class="feed"><div class="ev">nothing yet</div></div>'
    items = "".join(f'<div class="ev{" new" if s == k else ""}"><span class="when">run {s}</span>'
                    f'<span class="tag" style="color:{c}">{i}</span>{t}</div>' for s, i, t, c in E.itertuples(index=False))
    return f'<div class="feed">{items}</div>'


# ====================================================================== 1. lab replay (control room)
def lab_replay(R, VB, hood_col):
    M = model(R, VB)
    order, N, ss = M["order"], len(M["order"]), st.session_state
    if not N:
        st.info("No run to replay."); return
    # tw_pos is the ONLY source of truth for the current run. The slider below is keyed by the position itself, so a slow
    # render can never send a stale slider value back and drag the player to an older run.
    ss.setdefault("tw_pos", 1); ss.setdefault("tw_play", False); ss.setdefault("tw_last", 0.0)
    ss["tw_pos"] = min(max(int(ss["tw_pos"]), 1), N)

    def toggle():
        ss["tw_play"] = not ss["tw_play"]
        if ss["tw_play"] and ss["tw_pos"] >= N: ss["tw_pos"] = 1
        ss["tw_last"] = time.time()

    def restart():
        ss["tw_pos"], ss["tw_play"], ss["tw_last"] = 1, False, time.time()

    c1, c2, c3, c4 = st.columns([1.1, 1.1, 2, 5])
    c1.button("Pause" if ss["tw_play"] else "Play the lab", on_click=toggle, type="primary", width="stretch")
    c2.button("Restart", on_click=restart, width="stretch")
    speed = c3.segmented_control("Speed", list(SPEED), default="normal", key="tw_speed", label_visibility="collapsed") or "normal"
    c4.caption("Each tick = one PCR run, in date order. Verdicts are ALETHEIA's final ones; alarms and bench ratios use "
               "**past runs only**, exactly as the lab would have seen them that day.")

    @st.fragment(run_every=SPEED[speed] if ss["tw_play"] else None)
    def room():
        if ss["tw_play"] and time.time() - ss["tw_last"] >= SPEED[speed] * .8:
            ss["tw_last"] = time.time()
            if ss["tw_pos"] < N:
                ss["tw_pos"] += 1
            if ss["tw_pos"] >= N:
                ss["tw_play"] = False
                st.rerun()                                  # full rerun: stop the clock
        k = st.select_slider("Run", options=list(range(1, N + 1)), value=ss["tw_pos"], key=f"tw_slider_{ss['tw_pos']}",
                             format_func=lambda i: f"{order['run'].iloc[i - 1]} · {pd.to_datetime(order['date'].iloc[i - 1]):%d %b}"
                             if pd.notna(order["date"].iloc[i - 1]) else order["run"].iloc[i - 1])
        if k != ss["tw_pos"]:                               # the user dragged the slider: they take over, the player stops
            ss["tw_pos"], was_playing = k, ss["tw_play"]
            ss["tw_play"] = False
            if was_playing: st.rerun()
        run = order["run"].iloc[k - 1]
        F, Vk = M["F"], VB[M["F"]["step"].values <= k]
        A = R["replay"]["alarms"]; Ak = A[A["step"] <= k] if len(A) else A
        Q = R["run_audit"]; Qk = Q[Q[C["run"]].astype(str).isin(order["run"].iloc[:k])]
        t = st.columns(6)
        tile(t[0], f"{k}/{N}", "runs done")
        tile(t[1], len(Vk), "tests processed")
        tile(t[2], int(Vk["target"].notna().sum()), "PCR positives")
        tile(t[3], int((Vk["final_call"] == "PROBABLE_CONTAMINATION").sum()), "contamination caught")
        tile(t[4], int((Qk["recomputed"] != "VALID").sum()), "runs invalid")
        tile(t[5], len(Ak), "alarms fired")
        q = Q[Q[C["run"]].astype(str) == run]
        if len(q):
            q = q.iloc[0]; ok = q["recomputed"] == "VALID"
            st.markdown(badge(f"{run}", INK) + badge(("✓ " if ok else "✗ ") + f"recomputed {q['recomputed']}", STATUS["good"] if ok else STATUS["critical"])
                        + badge(f"lab declared {q.get(C['declared'])}", STATUS["warning"] if q.get("disagrees_with_lab") else INK2)
                        + (badge("CN blind spot: " + ", ".join(q["uncovered_hoods"]), STATUS["warning"]) if q["blind_spot"] else badge("CN covers every hood", INK2)),
                        unsafe_allow_html=True)
        left, right = st.columns([3, 2])
        with left:
            st.markdown("##### The lab, as a flow")
            st.plotly_chart(flow_fig(M, k, R), width="stretch", key="tw_flow", config={"displayModeBar": False})
            st.caption("Line width = tests that took that path so far; orange = this run. Hood boxes show the bench ratio "
                       "(share of low-CSF-support positives vs the lab, past runs only) and CN coverage. Red border = alarm.")
        with right:
            st.markdown(f"##### Plate of {run}")
            st.plotly_chart(plate_fig(R, VB, run, hood_col), width="stretch", key="tw_plate", config={"displayModeBar": False})
            st.markdown("##### Control-room feed")
            st.markdown(feed_html(M["events"], k), unsafe_allow_html=True)
        monitor(R, M, k)

    room()


def monitor(R, M, k):
    """Cumulative unexpected-positive rate of one factor level vs the rest of the lab, growing with the replay."""
    T = R["replay"]["timeline"]
    if not len(T): return
    S, A = R["stats"], R["replay"]["alarms"]
    levels = T[["factor", "level"]].astype(str).drop_duplicates().agg(" = ".join, axis=1).tolist()
    first = []
    if S.get("top"): first.append(f"{S['top'][0]} = {S['top'][1]}")
    if len(A): first += A[["factor", "level"]].astype(str).agg(" = ".join, axis=1).tolist()
    opts = list(dict.fromkeys([o for o in first if o in levels] + levels))
    c1, c2 = st.columns([2, 3])
    choice = c1.selectbox("Alarm monitor: watch", opts, key="tw_watch")
    c2.caption("Alarm = ≥ 3 unexpected positives, ≥ 2× the rest of the lab and one-sided Fisher p < 0.05, on past runs only. "
               "‘Unexpected’ = target detected with ≤ 1 CSF infection sign (verdict-free, so nothing leaks from the future).")
    f, l = choice.split(" = ", 1)
    t = T[(T["factor"] == f) & (T["level"].astype(str) == l)].sort_values("step")
    x_all = list(range(1, len(M["order"]) + 1)); tk = t[t["step"] <= k]
    labels = M["order"]["run"].tolist()
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=tk["step"], y=tk["rate"], name=l, mode="lines+markers", line=dict(color=CAT[1], width=2.5), marker=dict(size=8),
                             customdata=np.stack([tk["unexpected"], tk["n"], tk["p"]], axis=-1) if len(tk) else None,
                             hovertemplate="rate %{y:.0%} (%{customdata[0]}/%{customdata[1]})<br>p=%{customdata[2]:.3g}<extra></extra>"))
    fig.add_trace(go.Scatter(x=tk["step"], y=tk["rate_rest"], name="rest of lab", mode="lines+markers", line=dict(color=CAT[0], width=2), marker=dict(size=7)))
    al = tk[tk["alarm"]]
    if len(al):
        s0 = int(al["step"].iloc[0])
        fig.add_vline(x=s0, line=dict(color=STATUS["critical"], width=2, dash="dash"))
        fig.add_annotation(x=s0, y=1, yref="paper", yanchor="bottom", text="ALARM", showarrow=False, font=dict(color=STATUS["critical"]))
    fig.add_vrect(x0=k - .5, x1=k + .5, fillcolor=CAT[0], opacity=.08, line_width=0)
    td = tracing_date(R)
    if td is not None:                                   # between the last run on/before that date and the next one
        dates = pd.to_datetime(M["order"]["date"])
        xt = int((dates <= td).sum()) + .5
        if xt <= k + .5:
            fig.add_vline(x=xt, line=dict(color=NAVY, width=2, dash="dot"))
            fig.add_annotation(x=xt, y=1, yref="paper", yanchor="bottom", text="CONTACT TRACING", showarrow=False, font=dict(color=NAVY),
                               xanchor="right" if xt > len(M["order"]) - 1 else "center")
    ymax = max(float(np.nanmax(t[["rate", "rate_rest"]].values)) if len(t) else .1, .1) * 1.15
    st.plotly_chart(layout(fig, 270, yaxis_tickformat=".0%", yaxis_range=[0, ymax], margin=dict(l=50, r=10, t=20, b=40),
                           xaxis=dict(tickvals=x_all, ticktext=labels, range=[.5, len(x_all) + .5]), legend=dict(orientation="h", y=1.18)),
                    width="stretch", key="tw_mon", config={"displayModeBar": False})


# ====================================================================== 2. follow one sample
STAGES = ["Reception", "CSF lab", "Setup & plate", "Amplification", "Run QC", "Fingerprint", "Verdict", "Seal"]


def merkle_proof(leaves, idx):
    lvl, path = leaves[:], []
    while len(lvl) > 1:
        if len(lvl) % 2: lvl.append(lvl[-1])
        sib = idx ^ 1
        path.append((lvl[sib], "left" if sib < idx else "right"))
        lvl = [_h((lvl[i] + lvl[i + 1]).encode()) for i in range(0, len(lvl), 2)]
        idx //= 2
    return path, lvl[0]


def follow_sample(R, VB, hood_col):
    ss = st.session_state
    P = VB.copy()
    P["label"] = (P["test_id"].astype(str) + " · " + P["target"].fillna("no target").astype(str) + " · "
                  + P["final_call"].map(lambda f: f"{CALL[f][0]} {CALL[f][2]}"))
    pos = P[P["target"].notna()].sort_values("contamination_score", ascending=False)
    default = pos["label"].iloc[0] if len(pos) else P["label"].iloc[0]
    c1, c2 = st.columns([2, 3])
    lab = c1.selectbox("Sample / test to follow", P["label"].tolist(), index=P["label"].tolist().index(default), key="tw_test",
                       help="Opens on the positive ALETHEIA finds most contamination-like.")
    r = P[P["label"] == lab].iloc[0]
    ss.setdefault("tw_stage", STAGES[0])

    def move(d):
        i = STAGES.index(ss.get("tw_stage") or STAGES[0])
        ss["tw_stage"] = STAGES[min(max(i + d, 0), len(STAGES) - 1)]

    with c2:
        st.write("")
        b1, b2, _ = st.columns([1, 1, 3])
        b1.button("Previous", on_click=move, args=(-1,), width="stretch")
        b2.button("Next station", on_click=move, args=(1,), type="primary", width="stretch")
    stage = st.segmented_control("Jump to a station", STAGES, key="tw_stage") or STAGES[0]
    i = STAGES.index(stage)
    st.markdown('<div class="stations">' + "".join(
        f'<div class="s {"on" if j == i else "done" if j < i else "todo"}">{j + 1:02d} {s}</div>' for j, s in enumerate(STAGES)) + "</div>",
        unsafe_allow_html=True)
    kinds, expect = R["kinds"], R.get("expect")
    target = r["target"] if pd.notna(r["target"]) else None
    kind = kinds.get(target, "bacteria") if target else "bacteria"
    box = st.container(border=True)
    with box:
        if i == 0: st_reception(r)
        elif i == 1: st_csf(r, kind, target, expect)
        elif i == 2: st_setup(R, VB, r, hood_col, target)
        elif i == 3: st_amplification(R, r)
        elif i == 4: st_qc(R, r)
        elif i == 5: st_fingerprint(r)
        elif i == 6: st_verdict(r)
        else: st_seal(R, r)


def yes(v):
    return str(v).strip().lower() in ("yes", "oui", "true", "1", "y", "o")


def st_reception(r):
    st.markdown(f"#### {esc(r[C['sample']])} arrives from **{esc(r.get(C['dept'], '—'))}**")
    t = st.columns(4)
    tile(t[0], esc(r.get(C["patient"], "—")), "patient (fictitious)")
    tile(t[1], "—" if pd.isna(r.get(C["age"])) else f"{r.get(C['age']):.0f} y", "age")
    tile(t[2], esc(r.get(C["appearance"], "—")), "CSF appearance")
    tile(t[3], esc(r["test_id"]), "test id")
    st.write("")
    sym = "".join(badge(("● " if yes(r.get(C[k])) else "○ ") + lab, STATUS["warning"] if yes(r.get(C[k])) else MUTED)
                  for k, lab in [("fever", "fever"), ("headache", "headache"), ("neck", "neck stiffness")] if C[k] in r)
    mod = "".join(badge(("● " if yes(r.get(C[k])) else "○ ") + lab, STATUS["serious"] if yes(r.get(C[k])) else MUTED)
                  for k, lab in [("abx", "antibiotics before sampling"), ("immuno", "immunosuppression")] if C[k] in r)
    st.markdown("**Clinical picture** " + (sym or "not in the data"), unsafe_allow_html=True)
    st.markdown("**Modifiers** " + (mod or "not in the data"), unsafe_allow_html=True)
    st.caption("Antibiotics or immunosuppression make the CSF picture less trustworthy: ALETHEIA then refuses to call contamination "
               "and sends the case to INCONCLUSIVE.")


def st_csf(r, kind, target, expect):
    st.markdown("#### The independent method: what the CSF itself says")
    vals = [("WBC (cells/µL)", r.get(C["wbc"]), WBC_HIGH, "≥", 1.0), ("protein (g/L)", r.get(C["protein"]), PROTEIN_HIGH, "≥", .01),
            ("glucose (g/L)", r.get(C["glucose"]), GLUCOSE_LOW, "≤", .01)]
    cols = st.columns(3)
    for col, (name, v, thr, op, _) in zip(cols, vals):
        v = pd.to_numeric(v, errors="coerce")
        sign = pd.notna(v) and (v >= thr if op == "≥" else v <= thr)
        top = max(thr * 2.5, (v if pd.notna(v) else 0) * 1.1)
        fig = go.Figure(go.Indicator(mode="number+gauge", value=None if pd.isna(v) else float(v),
                                     number=dict(font=dict(color=STATUS["critical"] if sign else INK, size=28)),
                                     gauge=dict(shape="bullet", axis=dict(range=[0, top], tickfont=dict(size=9, color=MUTED)),
                                                bar=dict(color=STATUS["critical"] if sign else CAT[0], thickness=.5), bgcolor=PAGE,
                                                threshold=dict(line=dict(color=STATUS["warning"], width=3), thickness=.9, value=thr))))
        col.markdown(f"**{name}** {badge(('● infection sign' if sign else '○ normal') + f' (rule {op} {thr:g})', STATUS['critical'] if sign else MUTED)}",
                     unsafe_allow_html=True)
        col.plotly_chart(layout(fig, 90, margin=dict(l=10, r=10, t=6, b=20)), width="stretch", config={"displayModeBar": False})
    g = gram_check(r, target, kind, expect) if target else ("none" if read_gram(r.get(C["gram"])) is None else "organisms")
    gtxt = {"none": "no organism seen", "organisms": "organisms seen (no reference morphology for this target)",
            "concordant": "organisms with the morphology expected for the target ✓", "discordant": "organisms, but NOT the morphology expected for the target ✗",
            "bacteria_seen": "bacteria seen while the PCR target is a virus ✗"}[g]
    st.markdown(f"**Gram** `{esc(r.get(C['gram']))}` → {gtxt}  \n**Culture** `{esc(r.get(C['culture']))}`")
    s = clinical(r, kind, target, expect)
    st.markdown("**Signs counted** " + "".join(badge(("● " if v else "○ ") + k.replace("_", " "), STATUS["critical"] if v else MUTED) for k, v in s.items())
                + f" → **{sum(s.values())}/{len(s)}**" + (" (virus: Gram and culture not applicable)" if kind == "virus" else ""), unsafe_allow_html=True)


def st_setup(R, VB, r, hood_col, target):
    run = r[C["run"]]
    st.markdown(f"#### Extraction and plate setup on **{esc(run)}**")
    t = st.columns(5)
    for col, (k, lab) in zip(t, [("operator", "operator"), ("ext_lot", "extraction lot"), ("kit_lot", "kit lot"), ("hood", "setup hood"), ("well", "well")]):
        tile(col, esc(short(r.get(C[k], "—"), 16)), lab)
    st.plotly_chart(plate_fig(R, VB, run, hood_col, focus=r["test_id"]), width="stretch", config={"displayModeBar": False})
    msgs = []
    if target:
        p = _pos(r[C["well"]])
        same = VB[(VB[C["run"]] == run) & (VB["test_id"] != r["test_id"])]
        for _, o in same.iterrows():
            v = o.get(target) if target in o else np.nan
            q = _pos(o[C["well"]])
            if pd.notna(v) and p and q and np.hypot(p[0] - q[0], p[1] - q[1]) <= SPLASH_DIST:
                stronger = v + SPLASH_MIN_DELTA_CT <= r["ct_min"]
                msgs.append(f"neighbour **{esc(o['test_id'])}** (well {esc(o[C['well']])}) has {esc(target)} at Ct {v:.1f}"
                            + (" → **stronger: possible splash source**" if stronger else " (not clearly stronger)"))
        if r.get("splash_source"): msgs.append(f"engine retained splash source: well **{esc(r['splash_source'])}**")
    st.markdown("\n".join(f"- {m}" for m in msgs) or f"- No same-target signal within {SPLASH_DIST:g} wells.")
    cn = r.get("cn_hoods") or []
    st.markdown(badge(f"CN prepared in {', '.join(map(str, cn)) or '—'}", INK2)
                + (badge("this hood has no CN on this run: blind spot", STATUS["warning"]) if r[C["hood"]] not in cn else badge("✓ CN covers this hood", STATUS["good"])),
                unsafe_allow_html=True)


AMP_THRESHOLD, AMP_SLOPE = 0.1, 1.5


def amp_curve(cycles, ct):
    """ILLUSTRATION ONLY (the data has Ct, not fluorescence): a logistic curve that crosses the fluorescence
    threshold exactly at the measured Ct. 1/(1+exp(-(c-m)/s)) = 0.1 at c = Ct  <=>  m = Ct + s*ln(9)."""
    return 1 / (1 + np.exp(-(np.asarray(cycles, dtype=float) - (ct + AMP_SLOPE * np.log(1 / AMP_THRESHOLD - 1))) / AMP_SLOPE))


def st_amplification(R, r):
    st.markdown(f"#### Amplification on **{esc(r.get(C['cycler'], 'the thermocycler'))}**")
    wide, kinds = R["wide"], R["kinds"]
    thr = load.run_thresholds(R["data"]).get(r[C["run"]], CT_MAX)
    cyc = np.linspace(0, max(thr, 40) + 6, 240)
    fig = go.Figure()
    row = wide.loc[r["test_id"]] if r["test_id"] in wide.index else pd.Series(dtype=float)
    hits = row.dropna()
    for j, (t, ct) in enumerate(hits.items()):
        y = amp_curve(cyc, ct)
        ic = kinds.get(t) == "ic"
        fig.add_trace(go.Scatter(x=cyc, y=y, name=f"{t} (Ct {ct:.1f})", mode="lines",
                                 line=dict(color=MUTED if ic else CAT[(j + 1) % len(CAT)], width=2, dash="dot" if ic else "solid")))
    ctrl = R["data"]["controls"]
    cp = ctrl[(ctrl[C["run"]] == r[C["run"]]) & (ctrl[C["ctrl_type"]].astype(str).str.upper().str.contains("CP|POS"))]
    cp = cp[cp[C["t_code"]].isin([r["target"], "*"]) | ~cp[C["t_code"]].isin(list(kinds))] if pd.notna(r["target"]) else cp.iloc[0:0]
    for _, c in cp.iterrows():
        v = pd.to_numeric(c[C["ct"]], errors="coerce")
        if pd.notna(v):
            fig.add_trace(go.Scatter(x=cyc, y=amp_curve(cyc, v), name=f"CP {c[C['t_code']]} (Ct {v:.1f})",
                                     mode="lines", line=dict(color=INK2, width=1, dash="dash")))
    fig.add_hline(y=AMP_THRESHOLD, line=dict(color=STATUS["warning"], width=1, dash="dot"), annotation_text="fluorescence threshold", annotation_font_color=MUTED)
    fig.add_vline(x=thr, line=dict(color=STATUS["critical"], width=1.5), annotation_text=f"detection limit Ct {thr:g}", annotation_font_color=MUTED)
    st.plotly_chart(layout(fig, 330, xaxis_title="cycle", yaxis_title="normalised fluorescence", legend=dict(orientation="h", y=1.15)),
                    width="stretch", config={"displayModeBar": False})
    st.caption("Curves are reconstructed from the Ct values for illustration (the data holds Ct, not raw fluorescence). "
               "A late curve (Ct > 32) means little DNA: a contaminant trace, or a real infection with a low load. "
               "It is one clue (the Trace axis), never a verdict on its own.")


def st_qc(R, r):
    Q = R["run_audit"]; q = Q[Q[C["run"]] == r[C["run"]]].iloc[0]
    st.markdown(f"#### Run QC: is **{esc(r[C['run']])}** trustworthy?")
    t = st.columns(4)
    tile(t[0], "✓ all lit" if q["cp_ok"] else "✗ " + esc(", ".join(q["cp_failed"]) or "missing"), "positive control")
    tile(t[1], "✓ clean" if q["cn_ok"] else "✗ " + esc(", ".join(q["cn_detected"]) or "missing"), "negative control")
    tile(t[2], ("✓ " if q["recomputed"] == "VALID" else "✗ ") + q["recomputed"], "recomputed status")
    tile(t[3], esc(q.get(C["declared"], "—")), "lab declared" + (" · disagrees" if q.get("disagrees_with_lab") else ""))
    st.write("")
    st.markdown(f"**Internal control** Ct {r['ic_ct']:.1f} vs limit {r['ic_limit']} (run median + k·MAD) → **{r['ic_status']}**"
                if pd.notna(r.get("ic_ct")) else f"**Internal control** {r.get('ic_status', 'MISSING')}")
    st.markdown("**Technical validity of this test** " + badge(r["technical_validity"], STATUS["good"] if r["technical_validity"] == "VALID" else STATUS["warning"]),
                unsafe_allow_html=True)


def st_fingerprint(r):
    if pd.isna(r["target"]):
        st.markdown("#### No target detected: the fingerprint is only for positives")
        st.markdown("Negatives are audited by the same independent method instead: a negative whose Gram shows bacteria or whose culture "
                    "is positive becomes **NEGATIVE_LIMITED** (possible false negative or organism outside the panel).")
        st.markdown("This test: " + (badge("◐ CSF shows bacteria", STATUS["warning"]) if pd.notna(r.get("independent_flag")) else badge("✓ CSF agrees", STATUS["good"])),
                    unsafe_allow_html=True)
        return
    st.markdown(f"#### Contamination Fingerprint of {esc(r['test_id'])}: score **{r['contamination_score']:.2f}**")
    axes = [("Trace", "ax_trace", "trace"), ("Splash", "ax_splash", "splash"), ("Body disagrees", "ax_body", "body"), ("Bench", "ax_bench", "bench")]
    c1, c2 = st.columns(2)
    vals = [float(r[a]) for _, a, _ in axes]
    colr = CALL[r["final_call"]][1]
    fig = go.Figure(go.Scatterpolar(r=vals + vals[:1], theta=[n for n, _, _ in axes] + [axes[0][0]], fill="toself", line=dict(color=colr, width=2),
                                    fillcolor=colr, opacity=.55, hovertemplate="%{theta}: %{r:.2f}<extra></extra>"))
    fig.update_polars(bgcolor=SURF, radialaxis=dict(range=[0, 1], gridcolor=GRID, linecolor=AXIS, tickfont=dict(color=MUTED, size=9)),
                      angularaxis=dict(gridcolor=GRID, linecolor=AXIS, tickfont=dict(color=INK2)))
    c1.plotly_chart(layout(fig, 320, showlegend=False, margin=dict(l=40, r=40, t=30, b=30)), width="stretch", config={"displayModeBar": False})
    fig = go.Figure()
    for j, (n, a, w) in enumerate(axes):
        fig.add_trace(go.Bar(x=[W[w] * float(r[a])], y=["score"], orientation="h", name=f"{n} {W[w]:.2f}×{float(r[a]):.2f}",
                             marker=dict(color=CAT[j], cornerradius=3)))
    for x, lab, c, pos in [(.4, "may confirm ≤ .40", STATUS["good"], "top left"), (.55, "≥ .55 contamination", STATUS["warning"], "top right")]:
        fig.add_vline(x=x, line=dict(color=c, dash="dash"), annotation_text=lab, annotation_font_color=c, annotation_position=pos)
    fig.add_vline(x=r["contamination_score"], line=dict(color=INK, width=3))
    c2.plotly_chart(layout(fig, 220, barmode="stack", xaxis_range=[0, 1], legend=dict(orientation="h", y=-.35), margin=dict(l=50, r=10, t=40, b=10)),
                    width="stretch", config={"displayModeBar": False})
    raw = sum(W[w] * float(r[a]) for _, a, w in axes)
    if abs(raw - r["contamination_score"]) > .005:
        c2.markdown(f"Axes sum to **{raw:.2f}**; adjustments bring the score to **{r['contamination_score']:.2f}** (white line).")
    c2.caption("Score = weighted sum of the four axes (− 0.1·Body if antibiotics/immunosuppression, + 0.1 if the retest was negative). "
               "Confirmation also needs CSF proof (culture / concordant Gram, or enough signs); antibiotics block a contamination call.")


def st_verdict(r):
    st.markdown("#### The verdict")
    st.markdown(call_badge(r["final_call"]) + badge(r["technical_validity"], INK2) + badge(f"confidence {r['confidence']:.2f}", INK2), unsafe_allow_html=True)
    st.progress(float(r["confidence"]))
    st.markdown(f"**Justification.** {esc(r['justification'])}")
    st.markdown("**Evidence (file · column).** " + " ".join(f"`{e.strip()}`" for e in str(r["evidence"]).split(";") if e.strip()))


def st_seal(R, r):
    sl, V = R["seal"], R["verdicts"]
    files = list(sl["files"].values())
    rows = [_h(json.dumps(x, sort_keys=True, default=str).encode()) for x in V[pipeline.VERDICT_COLS].to_dict("records")]
    idx = int(np.flatnonzero(V["test_id"].astype(str).values == str(r["test_id"]))[0])
    path, root = merkle_proof(files + rows, len(files) + idx)
    st.markdown(f"#### Sealed: this verdict is leaf {len(files) + idx + 1} of {len(files) + len(rows)}")
    st.markdown(f'<div class="hash">leaf = SHA-256(verdict row) = <b>{rows[idx]}</b></div>', unsafe_allow_html=True)
    st.markdown(f"Climbing the tree takes **{len(path)} hashes**. Anyone holding the root can check that this exact verdict was sealed:")
    st.markdown('<div class="hash">' + "<br>".join(f"level {j + 1}: ⊕ {side} sibling {h[:20]}…" for j, (h, side) in enumerate(path)) + "</div>",
                unsafe_allow_html=True)
    ok = root == sl["merkle_root"]
    st.markdown(f'<div class="hash">root = <b>{root}</b></div>', unsafe_allow_html=True)
    st.markdown(badge("✓ proof reproduces the sealed Merkle root" if ok else "✗ proof does not match the sealed root", STATUS["good"] if ok else STATUS["critical"]),
                unsafe_allow_html=True)


# ====================================================================== 3. what-if
@contextlib.contextmanager
def patched(**kw):
    """Temporarily override thresholds inside engine.rules (it imported them by name from config)."""
    with ENGINE_LOCK:
        old = {k: getattr(rules, k) for k in kw}
        try:
            for k, v in kw.items(): setattr(rules, k, v)
            yield
        finally:
            for k, v in old.items(): setattr(rules, k, v)


def what_if(R):
    st.markdown("Move the engine's knobs and re-run the verdict engine on the same data. Nothing is saved; the sealed verdicts do not change.")
    with st.form("tw_whatif"):
        c1, c2, c3 = st.columns(3)
        c1.markdown("**Fingerprint weights**")
        w = {k: c1.slider(k, 0.0, 1.0, float(v), .05, key=f"tw_w_{k}") for k, v in W.items()}
        c2.markdown("**CSF infection-sign thresholds**")
        wbc = c2.slider("WBC ≥ (cells/µL)", 1, 100, int(WBC_HIGH), 1)
        prot = c2.slider("protein ≥ (g/L)", .1, 2.0, float(PROTEIN_HIGH), .05)
        glu = c2.slider("glucose ≤ (g/L)", .1, 1.0, float(GLUCOSE_LOW), .05)
        c3.markdown("**Plate & bench**")
        dist = c3.slider("splash reach (wells)", 0.0, 4.0, float(SPLASH_DIST), .5)
        dct = c3.slider("splash source must be stronger by (Ct)", 0.0, 8.0, float(SPLASH_MIN_DELTA_CT), .5)
        low = c3.slider("bench: low-support below (share of signs)", .1, .9, float(LOW_SUPPORT_FRAC), .05)
        ignore_abx = c3.toggle("Pretend nobody had antibiotics / immunosuppression", value=False)
        go_ = st.form_submit_button("Re-run the verdict engine", type="primary")
    if not go_ and "tw_whatif_res" not in st.session_state:
        return
    if go_:
        big = R["big"].copy()
        if ignore_abx:
            for k in ("abx", "immuno"):
                if C[k] in big: big[C[k]] = "Non"
        tot = sum(w.values()) or 1
        with patched(W={k: v / tot for k, v in w.items()}, WBC_HIGH=wbc, PROTEIN_HIGH=prot, GLUCOSE_LOW=glu, SPLASH_DIST=dist,
                     SPLASH_MIN_DELTA_CT=dct, LOW_SUPPORT_FRAC=low):
            new = rules.verdicts(big, R["kinds"], R["wide"], pipeline.control_cts(R["data"], R["kinds"]), load.ct_wells(R["data"]), R.get("expect"))
        st.session_state["tw_whatif_res"] = (new, tot)
    new, tot = st.session_state["tw_whatif_res"]
    if abs(tot - 1) > 1e-6:
        st.caption(f"Weights normalised to sum to 1 (they summed to {tot:.2f}).")
    old = R["verdicts"]
    D = old[["test_id", "final_call", "contamination_score"]].merge(new[["test_id", "final_call", "contamination_score", "justification"]], on="test_id", suffixes=("_now", "_whatif"))
    ch = D[D["final_call_now"] != D["final_call_whatif"]]
    t = st.columns(3)
    tile(t[0], len(ch), "verdicts that change")
    tile(t[1], int((D["final_call_whatif"] == "PROBABLE_CONTAMINATION").sum()) - int((D["final_call_now"] == "PROBABLE_CONTAMINATION").sum()), "Δ contamination calls")
    tile(t[2], int((D["final_call_whatif"] == "CONFIRMED_POSITIVE").sum()) - int((D["final_call_now"] == "CONFIRMED_POSITIVE").sum()), "Δ confirmed positives")
    calls = list(CALL)
    flows = D.groupby(["final_call_now", "final_call_whatif"]).size().reset_index(name="n")
    fig = go.Figure(go.Sankey(
        arrangement="snap",
        node=dict(label=[f"{CALL[c][0]} {CALL[c][2]} (now)" for c in calls] + [f"{CALL[c][0]} {CALL[c][2]} (what-if)" for c in calls],
                  color=[CALL[c][1] for c in calls] * 2, pad=14, thickness=14, line=dict(color=SURF, width=0)),
        link=dict(source=[calls.index(a) for a in flows["final_call_now"]], target=[len(calls) + calls.index(b) for b in flows["final_call_whatif"]],
                  value=flows["n"], color=["rgba(19,53,91,.14)" if a == b else "rgba(217,98,43,.75)" for a, b in zip(flows["final_call_now"], flows["final_call_whatif"])])))
    st.plotly_chart(layout(fig, 380, margin=dict(l=10, r=10, t=10, b=10)), width="stretch")
    if len(ch):
        st.dataframe(ch.assign(now=ch["final_call_now"].map(lambda f: f"{CALL[f][0]} {f}"), what_if=ch["final_call_whatif"].map(lambda f: f"{CALL[f][0]} {f}"))
                     [["test_id", "now", "what_if", "contamination_score_now", "contamination_score_whatif", "justification"]],
                     width="stretch", hide_index=True)
    else:
        st.success("No verdict changes: the calls are robust to these settings.")


# ====================================================================== 4. tamper test
def tamper(R, folder):
    st.markdown("A verdict nobody can rewrite: every input file and every verdict row is hashed into one Merkle root. "
                "Try to cheat and watch the root change.")
    mode = st.radio("Tamper with", ["one Ct value in P-05 (then re-run ALETHEIA)", "one verdict row directly"], horizontal=True, key="tw_tmode")
    V, sl = R["verdicts"], R["seal"]
    ct = R["data"]["ct"]
    if mode.startswith("one Ct"):
        pos = V[V["target"].notna()]["test_id"].astype(str).tolist()
        tests = pos + [t for t in V["test_id"].astype(str) if t not in pos]
        c1, c2, c3 = st.columns(3)
        tid = c1.selectbox("Test", tests, key="tw_ttest")
        rows = ct[ct[C["test"]].astype(str) == tid]
        tg = rows[C["t_code"]].astype(str).tolist()
        cur = V[V["test_id"].astype(str) == tid].iloc[0]
        target = c2.selectbox("Target", tg, index=tg.index(cur["target"]) if pd.notna(cur["target"]) and cur["target"] in tg else 0, key="tw_ttarget")
        now = pd.to_numeric(rows[rows[C["t_code"]].astype(str) == target][C["ct"]], errors="coerce").iloc[0]
        new = c3.number_input(f"New Ct (now {'—' if pd.isna(now) else f'{now:.1f}'}; 0 = erase the result)", 0.0, 50.0,
                              0.0 if pd.notna(now) else 24.0, .5, key="tw_tct")
        if st.button("Tamper and re-run", type="primary"):
            st.session_state["tw_tamper"] = run_tampered(R, folder, tid, target, new)
    else:
        c1, c2 = st.columns(2)
        tid = c1.selectbox("Verdict of test", V["test_id"].astype(str).tolist(), key="tw_vtest")
        cur = V[V["test_id"].astype(str) == tid].iloc[0]["final_call"]
        newc = c2.selectbox("Rewrite final_call to", [c for c in CALL if c != cur], key="tw_vcall")
        if st.button("Rewrite and re-seal", type="primary"):
            V2 = V[pipeline.VERDICT_COLS].copy()
            V2.loc[V2["test_id"].astype(str) == tid, "final_call"] = newc
            rows = [_h(json.dumps(x, sort_keys=True, default=str).encode()) for x in V2.to_dict("records")]
            st.session_state["tw_tamper"] = dict(root=merkle(list(sl["files"].values()) + rows), files=sl["files"],
                                                 changes=pd.DataFrame([dict(test_id=tid, before=cur, after=newc)]), what=f"verdict of {tid} rewritten to {newc}")
    res = st.session_state.get("tw_tamper")
    if not res: return
    same = res["root"] == sl["merkle_root"]
    st.markdown(f"**{esc(res['what'])}**")
    c1, c2 = st.columns(2)
    c1.markdown(f'<div class="hash">sealed root<br><b>{sl["merkle_root"]}</b></div>', unsafe_allow_html=True)
    c2.markdown(f'<div class="hash">root after tampering<br><b style="color:{STATUS["good"] if same else STATUS["critical"]}">{res["root"]}</b></div>', unsafe_allow_html=True)
    st.markdown(badge("✓ identical" if same else "✗ ROOT CHANGED: the seal exposes the edit", STATUS["good"] if same else STATUS["critical"]), unsafe_allow_html=True)
    old_f = {os.path.basename(p): h for p, h in sl["files"].items()}
    new_f = {os.path.basename(p): h for p, h in res["files"].items()}
    st.dataframe(pd.DataFrame([dict(file=f, status="✓ unchanged" if new_f.get(f) == h else "✗ hash changed", sealed=h[:16] + "…",
                                    now=(new_f.get(f) or "")[:16] + "…") for f, h in old_f.items()]), width="stretch", hide_index=True)
    if len(res["changes"]):
        st.markdown("**Verdicts that moved**")
        st.dataframe(res["changes"], width="stretch", hide_index=True)
    else:
        st.caption("No verdict moved, but the root still changed because the input file changed.")


def run_tampered(R, folder, tid, target, new_ct):
    tmp = tempfile.mkdtemp(prefix="aletheia_tamper_")
    try:
        for f in os.listdir(folder):
            if f.lower().endswith(".csv"): shutil.copy2(os.path.join(folder, f), tmp)
        p = os.path.join(tmp, os.path.basename(R["data"]["ct"].attrs["path"]))
        df = pd.read_csv(p, encoding="utf-8-sig", dtype=str, keep_default_na=False)
        m = (df[C["test"]] == tid) & (df[C["t_code"]] == target)
        df.loc[m, C["ct"]] = "" if new_ct <= 0 else f"{new_ct:.1f}"
        if C["detection"] in df:                          # keep the lab's own detected flag consistent, in its own words
            has = df[C["ct"]].str.strip() != ""
            word = lambda h: df.loc[has == h, C["detection"]].mode()
            w = word(new_ct > 0)
            if len(w): df.loc[m, C["detection"]] = w.iloc[0]
        df.to_csv(p, index=False, encoding="utf-8-sig", lineterminator="\n")
        with ENGINE_LOCK:
            R2 = pipeline.run(tmp, with_stats=False)
        if not R2["ok"]:
            return dict(root="(pipeline blocked)", files={}, changes=pd.DataFrame(), what="tampered data failed the schema gate")
        a, b = R["verdicts"], R2["verdicts"]
        D = a[["test_id", "final_call"]].merge(b[["test_id", "final_call", "justification"]], on="test_id", suffixes=("_before", "_after"))
        D = D[D["final_call_before"] != D["final_call_after"]]
        files = {os.path.join(folder, os.path.basename(k)): v for k, v in R2["seal"]["files"].items()}
        return dict(root=R2["seal"]["merkle_root"], files=files, changes=D,
                    what=f"P-05: {tid} · {target} set to " + ("not detected" if new_ct <= 0 else f"Ct {new_ct:.1f}"))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


# ====================================================================== the case in numbers (the deck's blanks)
def tracing_date(R):
    """Contact-tracing date: typed by hand in the app wins, else the lab log (P-08), else None."""
    typed = st.session_state.get("tw_tracing")
    if typed: return pd.Timestamp(typed)
    return contact_tracing_date(R["data"].get("log"))[0]


def case_in_numbers(R):
    log_date, _ = contact_tracing_date(R["data"].get("log"))
    P = pitch_numbers(R, st.session_state.get("tw_tracing"))
    e = P["early"]
    if e["alarm"] and e["days_before_tracing"] is not None:
        lead = f"Alarm on run {e['step']}, <em>{e['days_before_tracing']} days</em> before the contact tracing"
    elif e["alarm"]:
        lead = f"Alarm on run {e['step']} of {e['n_runs']}: {esc(e['factor'])} = {esc(e['level'])}"
    else:
        lead = "No alarm: no factor level stood out on this data"
    st.markdown(f'<p class="lead">{lead}</p>', unsafe_allow_html=True)
    t = st.columns(6)
    tile(t[0], P["tests"], "tests judged, each with evidence")
    tile(t[1], P["contamination"], "probable contaminations")
    tile(t[2], P["inconclusive_justified"], "justified inconclusive")
    tile(t[3], P["confirmed"], "confirmed positives")
    tile(t[4], P["runs_invalid"], "runs invalid on recomputation")
    tile(t[5], f"{e['days_before_tracing']} d" if e["days_before_tracing"] is not None else "n/a", "of early warning")
    note = (f"Alarm: run {e['step']}/{e['n_runs']} ({esc(e['run'])}), day {e['alarm_day']}, {esc(e['factor'])} = {esc(e['level'])}. "
            if e["alarm"] else "No replay alarm. ")
    note += (f"Contact tracing: day {e['tracing_day']}, {esc(e['tracing_source'])}." if e["tracing_date"] is not None
             else "Contact-tracing date: not in the lab log.")
    st.caption(note + " Merkle root " + P["merkle_root"][:16] + "…")
    if log_date is None:
        with st.expander("Contact-tracing date not in the lab log? Enter it to compute the early warning"):
            st.date_input("Contact tracing started on", value=None, key="tw_tracing", format="YYYY-MM-DD")


# ====================================================================== page
CHAIN = [("Plate", 4), ("Run QC", 3), ("Fingerprint", 5), ("Verdicts", 2), ("Suspects", 6), ("Replay", 7), ("Evidence", 8), ("Seal", 10)]


def render(R, VB, hood_col, folder, pages):
    st.title("Digital twin of the PCR lab")
    st.markdown('<div class="sub" style="font-size:.86rem;margin:-.2rem 0 .8rem">From the ward to the seal: every sample, every run, every verdict</div>',
                unsafe_allow_html=True)
    st.caption("Samples flow from the wards through setup hoods and thermocyclers. ALETHEIA audits each run, fingerprints every positive, "
               "raises alarms on past data only, and seals the result. It warns; the technician decides.")
    case_in_numbers(R)
    st.markdown("##### Open a detailed page")
    cols = st.columns(len(CHAIN))
    for col, (lab, p) in zip(cols, CHAIN):
        col.button(lab, key=f"tw_go_{lab}", width="stretch", help=f"Open {pages[p]}",
                   on_click=lambda p=p: st.session_state.update(nav=pages[p]))
    t1, t2, t3, t4 = st.tabs(["Lab replay", "Follow one sample", "What-if", "Tamper test"])
    with t1: lab_replay(R, VB, hood_col)
    with t2: follow_sample(R, VB, hood_col)
    with t3: what_if(R)
    with t4: tamper(R, folder)
