"""ALETHEIA cockpit. streamlit run app.py
Simulated data only (BIOCRYPT 1.0 exercise) - never clinical data."""
import os, json, hashlib, tempfile
import numpy as np, pandas as pd
import streamlit as st
import plotly.graph_objects as go
import streamlit.components.v1 as components

from engine import pipeline
from engine.config import C, CT_MAX, W, FILE_LABEL, SPLASH_DIST
from engine.rules import _pos, clinical
from engine.seal import merkle

st.set_page_config(page_title="ALETHEIA", page_icon="⚖", layout="wide")

# ------------------------------------------------------------------ look & feel (dark cockpit)
SURF, PAGE, INK, INK2, MUTED, GRID, AXIS = "#1a1a19", "#0d0d0d", "#f0efec", "#c3c2b7", "#898781", "#2c2c2a", "#383835"
CAT = ["#3987e5", "#d95926", "#199e70", "#c98500", "#d55181", "#008300", "#9085e9", "#e66767"]  # fixed order
STATUS = {"good": "#0ca30c", "warning": "#fab219", "serious": "#ec835a", "critical": "#d03b3b", "muted": MUTED}
CALL = {  # verdict -> (icon, status colour, short label)   colour never alone: icon + label everywhere
    "CONFIRMED_POSITIVE": ("✚", STATUS["critical"], "confirmed positive"),
    "PROBABLE_CONTAMINATION": ("⚠", STATUS["warning"], "probable contamination"),
    "INCONCLUSIVE": ("?", STATUS["serious"], "inconclusive"),
    "NEGATIVE_LIMITED": ("◐", STATUS["muted"], "negative, limited"),
    "NEGATIVE_RELIABLE": ("✓", STATUS["good"], "negative, reliable"),
}
SYMBOL = {"CONFIRMED_POSITIVE": "cross", "PROBABLE_CONTAMINATION": "triangle-up", "INCONCLUSIVE": "diamond",
          "NEGATIVE_LIMITED": "circle-open", "NEGATIVE_RELIABLE": "circle"}

st.markdown(f"""<style>
.stApp {{ background: {PAGE}; }}
section[data-testid="stSidebar"] {{ background: {SURF}; border-right: 1px solid rgba(255,255,255,.08); }}
.tile {{ background:{SURF}; border:1px solid rgba(255,255,255,.10); border-radius:10px; padding:12px 14px; }}
.tile .v {{ font-size:1.7rem; font-weight:650; color:{INK}; line-height:1.1; }}
.tile .l {{ font-size:.78rem; color:{INK2}; text-transform:uppercase; letter-spacing:.04em; }}
.badge {{ display:inline-block; padding:1px 8px; border-radius:999px; font-size:.78rem; font-weight:600;
          border:1px solid rgba(255,255,255,.15); margin-right:4px; }}
.sim {{ color:{MUTED}; font-size:.75rem; }}
.headline {{ background:{SURF}; border-left:3px solid {STATUS['warning']}; padding:10px 14px; border-radius:6px; color:{INK}; }}
</style>""", unsafe_allow_html=True)


def layout(fig, h=380, **kw):
    fig.update_layout(template="plotly_dark", paper_bgcolor=SURF, plot_bgcolor=SURF, height=h,
                      font=dict(family="system-ui, -apple-system, Segoe UI, sans-serif", color=INK2, size=12),
                      margin=dict(l=50, r=20, t=40, b=40), hoverlabel=dict(bgcolor=PAGE, font_color=INK), **kw)
    fig.update_xaxes(gridcolor=GRID, linecolor=AXIS, zerolinecolor=AXIS)
    fig.update_yaxes(gridcolor=GRID, linecolor=AXIS, zerolinecolor=AXIS)
    return fig


def tile(col, value, label):
    col.markdown(f'<div class="tile"><div class="v">{value}</div><div class="l">{label}</div></div>', unsafe_allow_html=True)


def badge(text, colour):
    return f'<span class="badge" style="color:{colour}">{text}</span>'


def call_badge(fc):
    i, c, l = CALL.get(fc, ("•", MUTED, fc))
    return badge(f"{i} {l}", c)


def colour_map(values):
    """Colour follows the entity (sorted, fixed slot order), never its rank on screen."""
    vals = sorted(map(str, pd.Series(values).dropna().unique()))
    return {v: CAT[i] if i < len(CAT) else MUTED for i, v in enumerate(vals)}


# ------------------------------------------------------------------ data
def folder_signature(folder):
    h = hashlib.sha256()
    for f in sorted(os.listdir(folder)):
        p = os.path.join(folder, f)
        if f.lower().endswith(".csv"): h.update(f.encode()); h.update(str(os.path.getmtime(p)).encode()); h.update(str(os.path.getsize(p)).encode())
    return h.hexdigest()


@st.cache_resource(show_spinner="Running ALETHEIA pipeline...")
def run_cached(folder, sig):
    return pipeline.run(folder)


def save_uploads(files):
    blob = hashlib.sha256(b"".join(f.getvalue() for f in files)).hexdigest()[:12]
    d = os.path.join(tempfile.gettempdir(), "aletheia_upload_" + blob)
    os.makedirs(d, exist_ok=True)
    for f in files:
        open(os.path.join(d, os.path.basename(f.name)), "wb").write(f.getvalue())
    return d


PAGES = ["① Data & schema gate", "② Verdicts", "③ Run audit", "④ Plate twin", "⑤ Fingerprint radar",
         "⑥ Suspects", "⑦ Replay", "⑧ Evidence map", "⑨ Family cluster", "⑩ Seal & report"]
with st.sidebar:
    st.markdown("## ⚖ ALETHEIA")
    st.markdown('<div class="sim">Lie detector for PCR results · BIOCRYPT 1.0<br>Simulated data, not clinical.</div>', unsafe_allow_html=True)
    page = st.radio("Page", PAGES, label_visibility="collapsed")
    st.divider()
    candidates = [p for p in ["data/real", "fake_data"] if os.path.isdir(p) and any(f.endswith(".csv") for f in os.listdir(p))]
    folder = st.selectbox("Dataset folder", candidates + ["(other path)"], index=0 if candidates else 0)
    if folder == "(other path)":
        folder = st.text_input("Folder with P-0x CSVs", "")
    up = st.file_uploader("…or upload the P-0x CSVs", type="csv", accept_multiple_files=True)
    if up: folder = save_uploads(up)

if not folder or not os.path.isdir(folder):
    st.info("Choose a folder containing P-01 … P-08 CSVs, or upload them in the sidebar. `python synth.py fake_data` builds a synthetic one.")
    st.stop()

R = run_cached(folder, folder_signature(folder))
issues = pd.DataFrame(R["issues"])

# ================================================================== ① data & schema gate
if page == PAGES[0]:
    st.title("Data & schema gate")
    st.caption(f"Folder: `{folder}`. Every file, column, type, key and join is checked before any verdict.")
    c1, c2, c3, c4 = st.columns(4)
    n = issues["level"].value_counts() if len(issues) else pd.Series(dtype=int)
    tile(c1, "PASS" if R["ok"] else "BLOCKED", "schema gate")
    tile(c2, int(n.get("ERROR", 0)), "errors (block)")
    tile(c3, int(n.get("WARN", 0)), "warnings (tolerated)")
    tile(c4, len(R["data"].get("tests", [])), "tests loaded")
    st.markdown("#### Issues")
    lvl_icon = {"ERROR": "⛔ ERROR", "WARN": "⚠ WARN", "INFO": "ℹ INFO"}
    if len(issues):
        show = issues.assign(level=issues["level"].map(lvl_icon))
        st.dataframe(show, width="stretch", hide_index=True)
    st.markdown("#### Files")
    st.dataframe(pd.DataFrame([{"file": FILE_LABEL.get(k, k), "path": os.path.basename(v.attrs.get("path", "")),
                                "rows": len(v), "columns": ", ".join(map(str, v.columns))} for k, v in R["data"].items()]),
                 width="stretch", hide_index=True)
    if not R["ok"]:
        st.error("Pipeline blocked: fix the ERROR rows (usually a column name in engine/config.py) and reload.")
    st.stop() if not R["ok"] else None

if not R["ok"]:
    st.error("Schema gate failed - open page ① for the list of issues."); st.stop()

V, B, Q, S, RP = R["verdicts"], R["big"], R["run_audit"], R["stats"], R["replay"]
VB = V.merge(B, left_on="test_id", right_on=C["test"], how="left", suffixes=("", "_b"))
HOOD_COL = colour_map(pd.concat([B[C["hood"]], pd.Series([h for x in Q["cn_hoods"] for h in x])]).astype(str))

# ================================================================== ② verdicts
if page == PAGES[1]:
    st.title("Verdicts")
    counts = V["final_call"].value_counts()
    cols = st.columns(len(CALL))
    for col, fc in zip(cols, CALL):
        i, c, l = CALL[fc]
        col.markdown(f'<div class="tile"><div class="v">{counts.get(fc, 0)}</div><div class="l" style="color:{c}">{i} {l}</div></div>', unsafe_allow_html=True)
    st.write("")
    f1, f2, f3, f4 = st.columns([2, 2, 2, 1])
    fc_sel = f1.multiselect("Final call", list(CALL), default=[])
    run_sel = f2.multiselect("Run", sorted(B[C["run"]].astype(str).unique()))
    hood_sel = f3.multiselect("Setup hood", sorted(B[C["hood"]].astype(str).unique()))
    only_pos = f4.toggle("Positives only", value=False)
    T = VB.copy()
    if fc_sel: T = T[T["final_call"].isin(fc_sel)]
    if run_sel: T = T[T[C["run"]].astype(str).isin(run_sel)]
    if hood_sel: T = T[T[C["hood"]].astype(str).isin(hood_sel)]
    if only_pos: T = T[T["target"].notna()]
    T = T.assign(call=T["final_call"].map(lambda f: f"{CALL[f][0]} {f}"))
    st.dataframe(T[["test_id", C["run"], C["well"], C["hood"], "technical_validity", "call", "confidence", "target", "ct_min",
                    "justification", "evidence"]], width="stretch", hide_index=True,
                 column_config={"confidence": st.column_config.ProgressColumn("confidence", min_value=0, max_value=1, format="%.2f"),
                                "ct_min": st.column_config.NumberColumn("Ct", format="%.1f")})
    st.download_button("⬇ verdicts.csv", V[pipeline.VERDICT_COLS].to_csv(index=False).encode("utf-8"), "verdicts.csv", "text/csv", type="primary")
    st.caption(f"{len(T)} of {len(V)} tests shown. verdicts.csv has exactly the brief's 6 columns.")
    st.markdown("#### Test detail")
    tid = st.selectbox("Test", T["test_id"].tolist() or V["test_id"].tolist())
    r = VB[VB["test_id"] == tid].iloc[0]
    st.markdown(call_badge(r["final_call"]) + badge(r["technical_validity"], INK2) + badge(f"confidence {r['confidence']:.2f}", INK2), unsafe_allow_html=True)
    st.markdown(f"**Justification.** {r['justification']}")
    st.markdown("**Evidence.** " + " · ".join(f"`{e.strip()}`" for e in str(r["evidence"]).split(";")))

# ================================================================== ③ run audit
elif page == PAGES[2]:
    st.title("Run audit")
    st.caption("Run status recomputed from CP (all targets must light up) and CN (no target may light up), "
               "compared with the lab's declared status. A clean CN only proves ITS OWN hood stayed clean.")
    c1, c2, c3, c4 = st.columns(4)
    tile(c1, len(Q), "runs"); tile(c2, int((Q["recomputed"] != "VALID").sum()), "runs not valid (recomputed)")
    tile(c3, int(Q["disagrees_with_lab"].sum()), "disagree with lab"); tile(c4, int(Q["blind_spot"].sum()), "runs with a CN blind spot")
    rows = []
    for _, q in Q.iterrows():
        st_c = STATUS["good"] if q["recomputed"] == "VALID" else STATUS["critical"]
        rows.append(dict(run=q[C["run"]], date=q.get(C["date"]), recomputed=("✓ " if q["recomputed"] == "VALID" else "✗ ") + q["recomputed"],
                         declared=q.get(C["declared"]), disagrees="⚠ yes" if q["disagrees_with_lab"] else "no",
                         CP="✓" if q["cp_ok"] else "✗ failed: " + ", ".join(q["cp_failed"]),
                         CN="✓ clean" if q["cn_ok"] else "✗ signal: " + ", ".join(q["cn_detected"]),
                         CN_hood=", ".join(map(str, q["cn_hoods"])), sample_hoods=", ".join(q["sample_hoods"]),
                         blind_spot=("👁 blind spot: " + ", ".join(q["uncovered_hoods"])) if q["blind_spot"] else "covered",
                         tests=q["n_tests"]))
    st.dataframe(pd.DataFrame(rows), width="stretch", hide_index=True)
    st.markdown("#### Internal control per test (our rule: late if > run median + k·MAD)")
    ic = (R["ic"].merge(B[[C["test"], C["run"]]], on=C["test"], how="left")
                 .merge(V[["test_id", "final_call"]], left_on=C["test"], right_on="test_id"))
    fig = go.Figure()
    for status, sym, colr in [("OK", "circle", INK2), ("LATE", "triangle-up", STATUS["warning"]), ("MISSING", "x", STATUS["critical"])]:
        s = ic[ic["ic_status"] == status]
        if len(s):
            fig.add_trace(go.Scatter(x=s[C["run"]].astype(str), y=s["ic_ct"], mode="markers", name=f"IC {status}",
                                     marker=dict(symbol=sym, size=9, color=colr, line=dict(color=SURF, width=2)),
                                     customdata=s[[C["test"], "ic_limit", "final_call"]],
                                     hovertemplate="%{customdata[0]}<br>IC Ct %{y:.1f} (limit %{customdata[1]})<br>%{customdata[2]}<extra></extra>"))
    lim = ic.groupby(C["run"])["ic_limit"].first()
    fig.add_trace(go.Scatter(x=lim.index.astype(str), y=lim.values, mode="markers", name="run limit",
                             marker=dict(symbol="line-ew", size=22, line=dict(color=STATUS["serious"], width=2))))
    st.plotly_chart(layout(fig, 360, xaxis_title="run", yaxis_title="IC Ct", legend=dict(orientation="h", y=1.12)), width="stretch")
    log = R["data"].get("log")
    if log is not None and len(log):
        with st.expander(f"Lab log ({len(log)} entries: useful events AND noise; no entry contains the conclusion)"):
            st.dataframe(log, width="stretch", hide_index=True)

# ================================================================== ④ plate twin
elif page == PAGES[3]:
    st.title("Plate twin")
    st.caption("Each well of the run: colour = setup hood, size = signal strength (lower Ct = bigger), symbol + icon = our verdict. "
               f"CP/CN wells outlined. Dashed ring = splash reach ({SPLASH_DIST:g} wells).")
    order = RP["order"]["run"].astype(str).tolist() or sorted(Q[C["run"]].astype(str))
    run = st.select_slider("Run (date order)", options=order, value=order[0])
    q = Q[Q[C["run"]].astype(str) == run].iloc[0]
    st.markdown(badge(("✓ " if q["recomputed"] == "VALID" else "✗ ") + f"recomputed {q['recomputed']}", STATUS["good"] if q["recomputed"] == "VALID" else STATUS["critical"])
                + badge(f"declared {q.get(C['declared'])}", INK2)
                + (badge("👁 CN blind spot: " + ", ".join(q["uncovered_hoods"]), STATUS["warning"]) if q["blind_spot"] else badge("CN covers all hoods", INK2)),
                unsafe_allow_html=True)
    T = VB[VB[C["run"]].astype(str) == run].copy()
    T["pos"] = T[C["well"]].map(_pos)
    ctrl = R["data"]["controls"]; ctrl = ctrl[ctrl[C["run"]].astype(str) == run].copy()
    ctrl["ct_num"] = pd.to_numeric(ctrl[C["ct"]], errors="coerce")
    fig = go.Figure()
    for hood, g in T.groupby(T[C["hood"]].astype(str)):
        for fc, gg in g.groupby("final_call"):
            ct = gg["ct_min"]
            size = np.where(ct.notna(), 18 + (CT_MAX - ct.fillna(CT_MAX)) * 1.6, 16)
            fig.add_trace(go.Scatter(
                x=[p[1] + 1 for p in gg["pos"]], y=[p[0] for p in gg["pos"]], mode="markers+text",
                name=f"{hood} · {CALL[fc][0]} {CALL[fc][2]}", legendgroup=hood,
                marker=dict(symbol=SYMBOL[fc], size=size, color=HOOD_COL.get(hood, MUTED), line=dict(color=SURF, width=2)),
                text=[CALL[fc][0]] * len(gg), textposition="top center", textfont=dict(color=INK, size=13),
                customdata=np.stack([gg["test_id"], gg[C["well"]].astype(str), gg["target"].fillna("-"), ct.round(1).astype(str),
                                     gg["final_call"], gg["justification"].str.slice(0, 140)], axis=-1),
                hovertemplate="<b>%{customdata[0]}</b> · well %{customdata[1]}<br>%{customdata[2]} Ct %{customdata[3]}<br>%{customdata[4]}<br>%{customdata[5]}<extra></extra>"))
            for p, c_ in zip(gg["pos"], ct):
                if pd.notna(c_):
                    fig.add_shape(type="circle", x0=p[1] + 1 - SPLASH_DIST, x1=p[1] + 1 + SPLASH_DIST, y0=p[0] - SPLASH_DIST, y1=p[0] + SPLASH_DIST,
                                  line=dict(color=MUTED, width=1, dash="dot"))
    for typ, g in ctrl.groupby(ctrl[C["ctrl_type"]].astype(str)):
        for well, gw in g.groupby(C["well"]):
            p = _pos(well)
            if not p: continue
            det = gw[gw["ct_num"] <= CT_MAX]
            hood = ", ".join(map(str, gw[C["ctrl_hood"]].dropna().unique())) if C["ctrl_hood"] in gw else ""
            fig.add_trace(go.Scatter(x=[p[1] + 1], y=[p[0]], mode="markers+text", showlegend=False, text=[typ], textposition="middle center",
                                     textfont=dict(color=INK, size=11), marker=dict(symbol="square-open", size=38, color=INK2, line=dict(width=2)),
                                     hovertemplate=f"<b>{typ}</b> well {well}{(' · hood ' + hood) if hood else ''}<br>"
                                                   + "<br>".join(f"{t}: Ct {c:.1f}" for t, c in zip(det[C['t_code']], det['ct_num'])) + "<extra></extra>"))
    rows = sorted({p[0] for p in T["pos"] if p} | {(_pos(w) or (0, 0))[0] for w in ctrl[C["well"]]})
    fig.update_yaxes(autorange="reversed", tickvals=rows, ticktext=[chr(65 + r) for r in rows], showgrid=False, zeroline=False,
                     range=[max(rows) + 1.6, min(rows) - 1.6] if rows else None)
    fig.update_xaxes(dtick=1, title="well (column)", showgrid=False, zeroline=False)
    st.plotly_chart(layout(fig, 300 + 70 * len(rows), legend=dict(orientation="h", y=-0.25)), width="stretch")
    pos = T[T["target"].notna()]
    if len(pos):
        st.markdown("#### Positives on this run")
        for _, r in pos.iterrows():
            st.markdown(f"{call_badge(r['final_call'])} **{r['test_id']}** · well {r[C['well']]} · hood {r[C['hood']]} · {r['target']} Ct {r['ct_min']:.1f} — {r['justification']}", unsafe_allow_html=True)

# ================================================================== ⑤ fingerprint radar
elif page == PAGES[4]:
    st.title("Contamination Fingerprint")
    st.caption("Four independent axes, 0 = looks like infection, 1 = looks like contamination. "
               "Trace (late, constant Ct · decontam) · Splash (stronger same-target neighbour or CP · SCRuB) · "
               "Body disagrees (CSF cells/protein/glucose/Gram/culture say sterile) · Bench (hood enriched in low-support positives). "
               f"Weights: {W}.")
    P = VB[VB["target"].notna()].copy()
    if not len(P):
        st.info("No positive test in this dataset."); st.stop()
    P["label"] = P["test_id"].astype(str) + " · " + P["target"].astype(str) + " · " + P["final_call"].map(lambda f: CALL[f][0])
    default = [P.sort_values("contamination_score").iloc[0]["label"], P.sort_values("contamination_score").iloc[-1]["label"]]
    sel = st.multiselect("Compare tests (pick 2 for side by side)", P["label"].tolist(), default=list(dict.fromkeys(default))[:2])
    axes = ["Trace", "Splash", "Body disagrees", "Bench"]
    cols = st.columns(max(len(sel), 1))
    for i, (col, lab) in enumerate(zip(cols, sel)):
        r = P[P["label"] == lab].iloc[0]
        vals = [r["ax_trace"], r["ax_splash"], r["ax_body"], r["ax_bench"]]
        colr = CALL[r["final_call"]][1]
        fig = go.Figure(go.Scatterpolar(r=vals + vals[:1], theta=axes + axes[:1], fill="toself", name=r["test_id"],
                                        line=dict(color=colr, width=2), fillcolor=colr, opacity=.55,
                                        hovertemplate="%{theta}: %{r:.2f}<extra></extra>"))
        fig.update_polars(bgcolor=SURF, radialaxis=dict(range=[0, 1], gridcolor=GRID, linecolor=AXIS, tickfont=dict(color=MUTED)),
                          angularaxis=dict(gridcolor=GRID, linecolor=AXIS, tickfont=dict(color=INK2)))
        col.plotly_chart(layout(fig, 360, showlegend=False, title=dict(text=f"{r['test_id']} · score {r['contamination_score']:.2f}", font=dict(color=INK))),
                         width="stretch")
        col.markdown(call_badge(r["final_call"]) + badge(f"{r['target']} Ct {r['ct_min']:.1f}", INK2) + badge(f"{int(r['n_signs'])}/{int(r['n_signs_max'])} CSF signs", INK2), unsafe_allow_html=True)
        col.caption(r["justification"])
    st.markdown("#### All positives")
    st.dataframe(P[["test_id", C["run"], C["well"], C["hood"], "target", "ct_min", "n_signs", "ax_trace", "ax_splash", "ax_body", "ax_bench",
                    "contamination_score", "final_call"]].sort_values("contamination_score", ascending=False),
                 width="stretch", hide_index=True)

# ================================================================== ⑥ suspects
elif page == PAGES[5]:
    st.title("Suspects")
    st.markdown(f'<div class="headline"><b>Top suspect.</b> {S["headline"]}<br><span class="sim">{S["sensitivity"]}</span></div>', unsafe_allow_html=True)
    st.write("")
    SS = S["suspects"]
    lab_icon = {"ROBUST_ASSOCIATION": "● robust association", "ASSOCIATION_NOT_SEPARABLE": "◑ not separable",
                "ASSOCIATION_LOW_POWER": "◔ low power", "EXPLAINED_BY_OTHER_FACTOR": "○ explained by another factor", "NO_SIGNAL": "· no signal"}
    st.dataframe(SS.assign(label=SS["label"].map(lab_icon))[["factor", "level", "unexpected", "n", "rate", "rate_rest", "p_enrich", "q_bh", "label",
                                                             "interpretation", "caveat"]],
                 width="stretch", hide_index=True,
                 column_config={"rate": st.column_config.NumberColumn(format="percent"), "rate_rest": st.column_config.NumberColumn("rate elsewhere", format="percent"),
                                "p_enrich": st.column_config.NumberColumn("p (one-sided)", format="%.3g"), "q_bh": st.column_config.NumberColumn("q (BH)", format="%.3g")})
    st.caption("“Unexpected positive” = detected target AND (our verdict ≠ CONFIRMED_POSITIVE or ≤ 1 CSF infection sign). "
               "We only say association; ‘robust’ means it survives stratification by every other factor available.")
    factors = S["rates"]["factor"].unique().tolist()
    top_f = S["top"][0] if S["top"] else factors[0]
    c1, c2 = st.columns(2)
    A = c1.selectbox("Factor A (suspect)", factors, index=factors.index(top_f))
    others = [f for f in factors if f != A]
    Bf = c2.selectbox("Control for factor B", others)
    rt = S["rates"][S["rates"]["factor"] == A].sort_values("rate")
    fig = go.Figure(go.Bar(y=rt["level"].astype(str), x=rt["rate"], orientation="h", marker=dict(color=CAT[0], cornerradius=4),
                           text=[f"{k}/{n}" for k, n in zip(rt["unexpected"], rt["n"])], textposition="outside", textfont=dict(color=INK2),
                           customdata=np.stack([rt["p_fisher"], rt["caveat"]], axis=-1),
                           hovertemplate="%{y}: %{x:.0%} (%{text})<br>Fisher p=%{customdata[0]:.3g}<br>%{customdata[1]}<extra></extra>"))
    overall = S["y"].mean()
    fig.add_vline(x=overall, line=dict(color=MUTED, dash="dot"), annotation_text=f"lab average {overall:.0%}", annotation_font_color=MUTED)
    st.plotly_chart(layout(fig, 120 + 34 * len(rt), xaxis_tickformat=".0%", xaxis_title=f"unexpected-positive rate by {A}", bargap=.35), width="stretch")
    pr = S["strat_pairs"]; pr = pr[(pr["factor_a"] == A) & (pr["factor_b"] == Bf)]
    if len(pr):
        p = pr.iloc[0]
        stat_c = {"PERSISTS": STATUS["warning"], "DISAPPEARS": STATUS["good"], "NOT_SEPARABLE": STATUS["serious"]}.get(p["status"], INK2)
        st.markdown(f"#### Before / after controlling for **{Bf}**  " + badge(p["status"], stat_c), unsafe_allow_html=True)
        c1, c2 = st.columns(2)
        tile(c1, f"OR {p['or_before']:.1f} · p {p['p_before']:.3g}", f"before: {A} = {p['top_level']} vs rest")
        tile(c2, "—" if pd.isna(p["or_after"]) else f"OR {p['or_after']:.1f} · p {p['p_after']:.3g}", f"after: inside each level of {Bf} (Mantel-Haenszel, exact)")
        lg = S["strat_long"]; lg = lg[(lg["factor_a"] == A) & (lg["factor_b"] == Bf)]
        piv = lg.assign(cell=lg["unexpected"].astype(str) + "/" + lg["n"].astype(str) + "  (" + (lg["rate"] * 100).round(0).astype(int).astype(str) + "%)") \
                .pivot(index="level_a", columns="level_b", values="cell").fillna("–")
        st.markdown(f"Rate of **{A}** inside each level of **{Bf}** (unexpected / tests):")
        st.dataframe(piv, width="stretch")
        st.caption("PERSISTS = still enriched inside the strata · DISAPPEARS = odds ratio collapses toward 1: the other factor explains it · "
                   "NOT_SEPARABLE = the two never vary independently, the data cannot tell them apart · WEAKENED_LOW_POWER = same direction, too few tests · "
                   "BY_CONSTRUCTION = one is computed from the other.")
    with st.expander("All pairs (before / after)"):
        st.dataframe(S["strat_pairs"], width="stretch", hide_index=True)

# ================================================================== ⑦ replay
elif page == PAGES[6]:
    st.title("Replay")
    st.markdown(f'<div class="headline">{RP["headline"]}</div>', unsafe_allow_html=True)
    st.caption("Runs replayed in date order using only past data and the verdict-free outcome (detected target with ≤ 1 CSF sign). "
               "Alarm = ≥ 3 events, ≥ 2× the rest of the lab and one-sided Fisher p < 0.05. Many levels are scanned after every run, "
               "so an alarm means ‘go and look’, not a conclusion.")
    T, A = RP["timeline"], RP["alarms"]
    if not len(T): st.stop()
    opts = A[["factor", "level"]].astype(str).agg(" = ".join, axis=1).tolist() if len(A) else []
    if S["top"]:                                           # the top suspect first, alarmed or not
        top = f"{S['top'][0]} = {S['top'][1]}"
        opts = [top] + [o for o in opts if o != top]
    choice = st.selectbox("Factor level", opts + [x for x in T[["factor", "level"]].astype(str).agg(" = ".join, axis=1).unique() if x not in opts])
    f, l = choice.split(" = ", 1)
    t = T[(T["factor"] == f) & (T["level"].astype(str) == l)]
    x = t["run"].astype(str) + "<br>" + pd.to_datetime(t["date"]).dt.strftime("%m-%d")
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=x, y=t["rate"], name=f"{l}", mode="lines+markers", line=dict(color=CAT[1], width=2), marker=dict(size=8),
                             customdata=np.stack([t["unexpected"], t["n"], t["p"]], axis=-1),
                             hovertemplate="%{x}<br>rate %{y:.0%} (%{customdata[0]}/%{customdata[1]})<br>p=%{customdata[2]:.3g}<extra></extra>"))
    fig.add_trace(go.Scatter(x=x, y=t["rate_rest"], name="rest of lab", mode="lines+markers", line=dict(color=CAT[0], width=2), marker=dict(size=8)))
    al = t[t["alarm"]]
    if len(al):
        fx = x.loc[al.index[0]]
        fig.add_vline(x=list(x).index(fx), line=dict(color=STATUS["critical"], width=2, dash="dash"))
        fig.add_annotation(x=fx, y=1, yref="paper", text="⚠ alarm", showarrow=False, font=dict(color=STATUS["critical"]), yanchor="bottom")
    ev = RP["events"]
    st.plotly_chart(layout(fig, 380, yaxis_tickformat=".0%", yaxis_title="cumulative unexpected-positive rate", legend=dict(orientation="h", y=1.12)), width="stretch")
    c1, c2 = st.columns(2)
    c1.markdown("#### Alarms (first crossing per level)")
    c1.dataframe(A, width="stretch", hide_index=True)
    c2.markdown("#### Bench axis replay (per hood, past data only)")
    bb = RP["bench"]
    if len(bb):
        fig2 = go.Figure()
        for h, g in bb.groupby(bb["hood"].astype(str)):
            fig2.add_trace(go.Scatter(x=g["run"].astype(str), y=g["bench_ratio"], name=f"hood {h}", mode="lines+markers", line=dict(color=HOOD_COL.get(h, MUTED), width=2)))
        fig2.add_hline(y=1, line=dict(color=MUTED, dash="dot"))
        c2.plotly_chart(layout(fig2, 300, yaxis_title="low-support share / lab share", legend=dict(orientation="h", y=1.15)), width="stretch")

# ================================================================== ⑧ evidence map
elif page == PAGES[7]:
    st.title("Evidence map")
    st.caption("Each test → the files and columns its verdict rests on → the verdict. Every conclusion can be traced to its pieces.")
    from pyvis.network import Network
    mode = st.radio("Show", ["positives", "non-reliable negatives", "pick tests"], horizontal=True)
    if mode == "positives": T = V[V["target"].notna()]
    elif mode == "non-reliable negatives": T = V[V["target"].isna() & (V["final_call"] != "NEGATIVE_RELIABLE")]
    else: T = V[V["test_id"].isin(st.multiselect("Tests", V["test_id"].tolist(), default=V["test_id"].tolist()[:3]))]
    net = Network(height="640px", width="100%", bgcolor=SURF, font_color=INK, directed=True, cdn_resources="in_line")
    net.barnes_hut(gravity=-6000, spring_length=140)
    for fc in T["final_call"].unique():
        net.add_node("V:" + fc, label=f"{CALL[fc][0]} {fc}", color=CALL[fc][1], shape="box", font={"color": "#0b0b0b"})
    for _, r in T.iterrows():
        net.add_node("T:" + str(r["test_id"]), label=str(r["test_id"]), color=CAT[0], shape="dot", size=14, title=r["justification"])
        for e in [x.strip() for x in str(r["evidence"]).split(";") if x.strip()]:
            net.add_node("E:" + e, label=e, color=INK2, shape="ellipse", size=8, font={"color": "#0b0b0b", "size": 12})
            net.add_edge("T:" + str(r["test_id"]), "E:" + e, color=GRID)
            net.add_edge("E:" + e, "V:" + r["final_call"], color=AXIS, width=.5)
        net.add_edge("T:" + str(r["test_id"]), "V:" + r["final_call"], color=CALL[r["final_call"]][1], width=2)
    components.html(net.generate_html(), height=660)
    st.caption("Hover a test node for its justification. Thick edge = the verdict; thin edges = the evidence used.")

# ================================================================== ⑨ family cluster
elif page == PAGES[8]:
    st.title("Family cluster")
    fam = C["family"]
    if fam not in B.columns:
        st.info(f"No '{fam}' column: cluster analysis unavailable."); st.stop()
    hit_fams = VB.loc[VB["target"].notna(), fam].dropna().unique()
    groups = VB[VB[fam].isin(hit_fams)].groupby(fam)[C["sample"]].nunique()
    groups = groups[groups >= 2].index.tolist()
    if not groups:
        st.info("No family name shared by ≥ 2 patients with a detected target."); st.stop()
    g_sel = st.selectbox("Family name (fictitious)", groups)
    F = VB[VB[fam] == g_sel].copy()
    F["csf_signs"] = [f"{int(n)}/{int(m)}" if pd.notna(n) else "" for n, m in zip(F["n_signs"], F["n_signs_max"])]
    cols = [c for c in ["test_id", C["sample"], C["dept"], C[ "date"], C["run"], C["hood"], C["well"], "target", "ct_min", "csf_signs",
                        C["wbc"], C["glucose"], C["gram"], C["culture"], C["abx"], "final_call", "justification"] if c in F.columns]
    st.dataframe(F[cols].sort_values(C["date"] if C["date"] in F else "test_id"), width="stretch", hide_index=True)
    det = F[F["target"].notna()]
    ctrl = R["data"]["controls"].copy(); ctrl["ct_num"] = pd.to_numeric(ctrl[C["ct"]], errors="coerce")
    cp_t = ctrl[ctrl[C["ctrl_type"]].astype(str).str.upper().str.contains("CP|POS") & (ctrl["ct_num"] <= CT_MAX)]
    checks = []
    checks.append(("Same species detected?", ", ".join(sorted(det["target"].astype(str).unique()))))
    checks.append(("Shared run?", "yes: " + ", ".join(det[C["run"]].astype(str)[det[C["run"]].duplicated(keep=False)].unique()) if det[C["run"]].duplicated().any() else "no, all different runs"))
    checks.append(("Shared setup hood?", ", ".join(f"{h}: {n}" for h, n in det[C["hood"]].astype(str).value_counts().items())))
    checks.append(("Departments", ", ".join(det[C["dept"]].astype(str).unique()) if C["dept"] in det else "n/a"))
    same_cp = [f"{r['test_id']} ({r[C['run']]})" for _, r in det.iterrows()
               if ((cp_t[C["run"]] == r[C["run"]]) & (cp_t[C["t_code"]] == r["target"])).any()]
    checks.append(("Target also in that run's CP (possible CP leak)?", ", ".join(same_cp) if same_cp else "no"))
    checks.append(("Splash source flagged by the engine?", ", ".join(f"{t} ← well {w}" for t, w in zip(det["test_id"], det["splash_source"]) if w) or "none"))
    checks.append(("Our verdicts", ", ".join(f"{t}: {CALL[f][0]} {f}" for t, f in zip(det["test_id"], det["final_call"]))))
    st.markdown("#### What the PCR data can and cannot say")
    st.table(pd.DataFrame(checks, columns=["question", "answer from the data"]))
    st.warning("PCR proves the SPECIES, never the STRAIN. Same family name + same target is not evidence of a family outbreak, "
               "and different runs/hoods do not prove different strains either.")
    st.markdown("""#### Sequencing plan (to decide)
1. **Genogroup PCR** (e.g. serogroup-specific PCR) on the original CSF extracts of the three patients: different genogroups ⇒ not one strain.
2. **Culture-free whole-genome sequencing directly from the original CSF**: selective whole-genome amplification (SWGA) or probe capture,
   then **cgMLST** and **porA / fetA** typing compared on **PubMLST**.
3. **Also sequence the positive-control (CP) strain** used on those runs. *If the three patients match the CP strain, it is lab contamination, not a family outbreak.*
4. Precautions: late-Ct samples carry little DNA and may fail to give a genome (≈ half of CSF specimens gave high-quality genomes in surveillance studies);
   a failed sequence is *no result*, not a negative. Process in a separate clean hood, with an extraction blank and a no-template control sequenced alongside.
5. In parallel, check epidemiological links (shared household, contact dates) — the data here only contain a fictitious family name.""")

# ================================================================== ⑩ seal & report
elif page == PAGES[9]:
    st.title("Seal & report")
    sl = R["seal"]
    st.markdown(f"#### Merkle root\n`{sl['merkle_root']}`")
    st.caption(f"SHA-256 of every input file + every verdict row ({sl['n_verdicts']}) → one Merkle root. Change one Ct or one verdict and the root changes.")
    st.dataframe(pd.DataFrame([{"file": os.path.basename(p), "sha256": h} for p, h in sl["files"].items()]), width="stretch", hide_index=True)
    st.download_button("⬇ seal.json", json.dumps(sl, indent=1).encode(), "seal.json", "application/json")
    chk = st.file_uploader("Verify: upload a previous seal.json", type="json")
    if chk:
        old = json.load(chk)
        same = old.get("merkle_root") == sl["merkle_root"]
        st.markdown(badge("✓ identical: nothing was rewritten" if same else "✗ root differs: data or verdicts changed", STATUS["good"] if same else STATUS["critical"]), unsafe_allow_html=True)
        if not same:
            oldf = {os.path.basename(k): v for k, v in old.get("files", {}).items()}
            diff = [f for f, h in ((os.path.basename(p), h) for p, h in sl["files"].items()) if oldf.get(f) not in (None, h)]
            st.write("Files whose hash changed:", diff or "none (so the verdicts changed)")
    st.divider()
    st.markdown("#### Investigation report")
    try:
        from report.export import build_html
        html = build_html(R)
        st.download_button("⬇ report.html", html.encode("utf-8"), "aletheia_report.html", "text/html", type="primary")
        with st.expander("Preview"):
            components.html(html, height=700, scrolling=True)
    except ImportError:
        st.info("report/export.py not available.")
