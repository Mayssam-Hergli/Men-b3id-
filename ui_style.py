"""Shared look & feel for the cockpit (app.py) and the digital twin (twin.py).
Same identity as the pitch deck: grey paper, navy ink, one orange accent, heavy uppercase headlines,
dashed rules, square outlined boxes, big numbers over small uppercase labels. No shadows, no rounding."""
import pandas as pd
import streamlit as st

PAPER, NAVY, ORANGE, SLATE = "#F1F1F1", "#13355B", "#D9622B", "#DDE3EC"
SURF, PAGE, INK, INK2, MUTED, GRID, AXIS = PAPER, PAPER, NAVY, "#3D5A80", "#6F7884", "#D3D9E1", NAVY
CAT = [NAVY, ORANGE, "#23804A", "#7A93B3", "#C62828", "#A07A1C", "#8A8F98", "#6B4E8C"]  # fixed order
STATUS = {"good": "#23804A", "warning": "#B54A17", "serious": "#8C6A12", "critical": "#C62828", "muted": MUTED}
CALL = {  # verdict -> (glyph, status colour, short label)   colour never alone: glyph + label everywhere
    "CONFIRMED_POSITIVE": ("✚", STATUS["critical"], "confirmed positive"),
    "PROBABLE_CONTAMINATION": ("▲", STATUS["warning"], "probable contamination"),
    "INCONCLUSIVE": ("◆", STATUS["serious"], "inconclusive"),
    "NEGATIVE_LIMITED": ("◐", STATUS["muted"], "negative, limited"),
    "NEGATIVE_RELIABLE": ("✓", STATUS["good"], "negative, reliable"),
}
SYMBOL = {"CONFIRMED_POSITIVE": "cross", "PROBABLE_CONTAMINATION": "triangle-up", "INCONCLUSIVE": "diamond",
          "NEGATIVE_LIMITED": "circle-open", "NEGATIVE_RELIABLE": "circle"}
LABEL_FONT = "'Open Sans', Arial, sans-serif"
BODY_FONT = "Archivo, 'Arial Narrow', Arial, sans-serif"


def inject_css():
    st.markdown(f"""<style>
@import url('https://fonts.googleapis.com/css2?family=Open+Sans:wght@600;700;800&display=swap');
.stApp {{ background:{PAPER}; }}
[data-testid="stHeader"] {{ background:transparent; }}
[data-testid="stHeaderActionElements"] {{ display:none; }}
section[data-testid="stSidebar"] {{ border-right:2px solid {NAVY}; }}

/* headlines: the deck's heavy uppercase */
h1 {{ font-weight:900 !important; text-transform:uppercase; letter-spacing:-.015em; line-height:.92 !important;
      font-size:clamp(2.3rem, 4.2vw, 4.1rem) !important; color:{NAVY}; padding-bottom:.35rem !important; }}
h2, h3 {{ text-transform:uppercase; letter-spacing:-.01em; color:{NAVY}; }}
h4 {{ font-family:{LABEL_FONT} !important; font-weight:800 !important; text-transform:uppercase; font-size:.92rem !important;
      letter-spacing:.02em; color:{NAVY}; border-top:2px dashed {NAVY}; padding-top:.7rem !important; margin-top:1.1rem !important; }}
h5 {{ font-family:{LABEL_FONT} !important; font-weight:800 !important; text-transform:uppercase; font-size:.8rem !important;
      letter-spacing:.02em; color:{NAVY}; }}
[data-testid="stCaptionContainer"], [data-testid="stCaptionContainer"] *, .stCaption, .stCaption * {{ color:{INK2} !important; opacity:1 !important;
  font-size:.86rem; line-height:1.45; }}
hr {{ border:none !important; border-top:2px dashed {NAVY} !important; opacity:1; }}

/* labels, buttons, tabs: Open Sans bold uppercase, like the deck's section labels */
.stButton button, .stDownloadButton button, .stFormSubmitButton button {{
  font-family:{LABEL_FONT}; font-weight:700; text-transform:uppercase; letter-spacing:.03em; border-width:2px; }}
.stButton button p, .stDownloadButton button p, .stFormSubmitButton button p {{ font-family:{LABEL_FONT}; font-weight:700; font-size:.76rem; }}
[role="tab"] p, [role="tab"] div {{ font-family:{LABEL_FONT} !important; font-weight:800 !important; text-transform:uppercase; font-size:.8rem !important;
  letter-spacing:.03em; color:{NAVY}; }}
[role="tab"][aria-selected="true"] p, [role="tab"][aria-selected="true"] div {{ color:{ORANGE} !important; }}
[data-baseweb="tab-highlight"], [role="tablist"] + div[style*="background"] {{ background:{ORANGE} !important; height:3px !important; }}
[data-baseweb="tab-border"] {{ background:{NAVY} !important; height:2px !important; }}
[data-testid="stButtonGroup"] button p, [data-testid="stSegmentedControl"] button p, button[role="radio"] p {{
  font-family:{LABEL_FONT} !important; font-weight:700 !important; text-transform:uppercase; font-size:.74rem !important; letter-spacing:.03em; }}
[data-testid="stWidgetLabel"] p {{ font-family:{LABEL_FONT}; font-weight:700; text-transform:uppercase; font-size:.72rem; letter-spacing:.03em; }}
section[data-testid="stSidebar"] [role="radiogroup"] label p {{ font-family:{LABEL_FONT}; font-weight:700; text-transform:uppercase; font-size:.76rem; letter-spacing:.02em; }}
section[data-testid="stSidebar"] [role="radiogroup"] {{ gap:.15rem; }}

/* the deck's pieces */
.deck-top {{ display:flex; justify-content:space-between; font-family:{LABEL_FONT}; font-weight:800; font-size:.78rem;
            text-transform:uppercase; color:{NAVY}; letter-spacing:.01em; margin:-1.2rem 0 1.6rem; }}
.wordmark {{ font-family:{BODY_FONT}; font-weight:900; font-size:2.3rem; line-height:.9; color:{NAVY}; letter-spacing:-.02em; }}
.sub {{ font-family:{LABEL_FONT}; font-weight:700; font-size:.72rem; text-transform:uppercase; color:{NAVY}; margin-top:.4rem; }}
.sim {{ color:{INK2}; font-size:.76rem; }}
.tile {{ border-top:2px dashed {NAVY}; padding:12px 2px 4px; }}
.lead, .stMarkdown p.lead {{ font-family:{BODY_FONT}; font-weight:900; font-size:clamp(1.9rem, 3.4vw, 3.2rem) !important; line-height:.95 !important; text-transform:uppercase;
         letter-spacing:-.02em; color:{NAVY}; margin:.6rem 0 .4rem; }}
.lead em {{ font-style:normal; color:{ORANGE}; }}
.tile .v {{ font-family:{LABEL_FONT}; font-size:2.5rem; font-weight:800; color:{NAVY}; line-height:1; letter-spacing:-.02em; }}
.tile .l {{ font-family:{LABEL_FONT}; font-size:.7rem; font-weight:800; color:{NAVY}; text-transform:uppercase; letter-spacing:.02em; margin-top:.45rem; }}
.badge {{ display:inline-block; padding:2px 8px; font-family:{LABEL_FONT}; font-size:.68rem; font-weight:700; text-transform:uppercase;
          letter-spacing:.02em; border:1.5px solid currentColor; margin:0 5px 4px 0; }}
.headline {{ background:{NAVY}; color:{PAPER}; padding:16px 20px; font-size:1.02rem; line-height:1.45; }}
.headline b {{ color:#F4B08C; }}
.headline .sim {{ color:{SLATE}; }}
.feed {{ border:2px solid {NAVY}; padding:2px 14px; max-height:380px; overflow-y:auto; }}
.feed .ev {{ padding:8px 0; border-bottom:1px dashed #9AA6B5; font-size:.88rem; color:{NAVY}; line-height:1.4; }}
.feed .ev:last-child {{ border-bottom:none; }}
.feed .ev .when {{ font-family:{LABEL_FONT}; font-weight:700; font-size:.66rem; text-transform:uppercase; color:{MUTED}; margin-right:8px; }}
.feed .ev .tag {{ font-family:{LABEL_FONT}; font-weight:800; font-size:.66rem; text-transform:uppercase; margin-right:8px; }}
.feed .ev.new {{ border-left:4px solid {ORANGE}; padding-left:10px; }}
.hash {{ font-family:Consolas, ui-monospace, monospace; font-size:.78rem; color:{NAVY}; word-break:break-all; line-height:1.6; }}
.stations {{ display:flex; align-items:flex-start; margin:.6rem 0 1.1rem; }}
.stations .s {{ flex:1; position:relative; padding-top:22px; font-family:{LABEL_FONT}; font-weight:800; font-size:.66rem;
               text-transform:uppercase; color:{MUTED}; }}
.stations .s::before {{ content:""; position:absolute; top:6px; left:0; right:0; border-top:2px dashed {NAVY}; }}
.stations .s::after {{ content:""; position:absolute; top:0; left:0; width:14px; height:14px; border-radius:50%; background:{NAVY}; }}
.stations .s.done {{ color:{NAVY}; }}
.stations .s.on {{ color:{ORANGE}; }}
.stations .s.on::after {{ background:{ORANGE}; }}
.stations .s.todo::after {{ background:{PAPER}; border:2px solid {NAVY}; width:10px; height:10px; }}
</style>""", unsafe_allow_html=True)


def layout(fig, h=380, **kw):
    kw.setdefault("margin", dict(l=50, r=20, t=40, b=40))
    fig.update_layout(template="plotly_white", paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)", height=h,
                      font=dict(family=BODY_FONT, color=NAVY, size=12),
                      hoverlabel=dict(bgcolor=NAVY, font_color=PAPER, bordercolor=NAVY, font_family=BODY_FONT), **kw)
    fig.update_xaxes(gridcolor=GRID, griddash="dash", linecolor=NAVY, linewidth=1.5, zerolinecolor=GRID, tickfont=dict(color=NAVY))
    fig.update_yaxes(gridcolor=GRID, griddash="dash", linecolor=NAVY, linewidth=1.5, zerolinecolor=GRID, tickfont=dict(color=NAVY))
    return fig


def tile(col, value, label):
    col.markdown(f'<div class="tile"><div class="v">{value}</div><div class="l">{label}</div></div>', unsafe_allow_html=True)


def badge(text, colour):
    return f'<span class="badge" style="color:{colour}">{text}</span>'


def call_badge(fc):
    i, c, l = CALL.get(fc, ("•", MUTED, fc))
    return badge(f"{i} {l}", c)


def deck_top(left="BIOCRYPT 1.0 · Project Zero: The Sterile Lie", right="INSAT · Tunis"):
    st.markdown(f'<div class="deck-top"><span>{left}</span><span>{right}</span></div>', unsafe_allow_html=True)


ENTITY = [NAVY, "#7A93B3", "#23804A", "#A07A1C", "#6B4E8C", "#8A8F98"]   # hoods etc.: orange stays reserved for "now" / warnings


def colour_map(values):
    """Colour follows the entity (sorted, fixed slot order), never its rank on screen."""
    vals = sorted(map(str, pd.Series(values).dropna().unique()))
    return {v: ENTITY[i] if i < len(ENTITY) else MUTED for i, v in enumerate(vals)}
