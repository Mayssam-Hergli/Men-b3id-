"""Shared look & feel for the Streamlit cockpit (app.py) and the digital twin (twin.py)."""
import pandas as pd
import streamlit as st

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


def inject_css():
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
.feed {{ background:{SURF}; border:1px solid rgba(255,255,255,.08); border-radius:8px; padding:4px 12px; max-height:360px; overflow-y:auto; }}
.feed .ev {{ padding:6px 0; border-bottom:1px solid rgba(255,255,255,.06); font-size:.86rem; color:{INK2}; }}
.feed .ev b {{ color:{INK}; }}
.feed .ev .when {{ color:{MUTED}; font-size:.74rem; margin-right:6px; font-variant-numeric:tabular-nums; }}
.feed .ev.new {{ border-left:3px solid {CAT[0]}; padding-left:8px; }}
.chain {{ display:flex; flex-wrap:wrap; gap:6px; align-items:center; margin:4px 0 10px; }}
.chain .st {{ background:{SURF}; border:1px solid rgba(255,255,255,.12); border-radius:8px; padding:5px 10px; font-size:.82rem; color:{INK2}; }}
.chain .st.on {{ border-color:{CAT[0]}; color:{INK}; box-shadow:0 0 0 1px {CAT[0]} inset; }}
.chain .st.done {{ color:{INK}; }}
.chain .ar {{ color:{MUTED}; }}
.hash {{ font-family: ui-monospace, Consolas, monospace; font-size:.78rem; color:{INK2}; word-break:break-all; }}
</style>""", unsafe_allow_html=True)


def layout(fig, h=380, **kw):
    kw.setdefault("margin", dict(l=50, r=20, t=40, b=40))
    fig.update_layout(template="plotly_dark", paper_bgcolor=SURF, plot_bgcolor=SURF, height=h,
                      font=dict(family="system-ui, -apple-system, Segoe UI, sans-serif", color=INK2, size=12),
                      hoverlabel=dict(bgcolor=PAGE, font_color=INK), **kw)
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
