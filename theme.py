"""Visual layer: global CSS, hero header, KPI cards and the stage tracker (pure HTML/CSS)."""
from __future__ import annotations

import html

import streamlit as st

CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&display=swap');

html, body, .stApp, .stMarkdown p, .stMarkdown li, input, textarea, button p, label p {
  font-family: 'Inter', system-ui, -apple-system, 'Segoe UI', sans-serif;
}

/* page */
[data-testid="stAppViewContainer"] { background: #f4f6fb; }
[data-testid="stHeader"] { background: transparent; }
.block-container { padding-top: 1.4rem !important; padding-bottom: 3rem; max-width: 1500px; }
#MainMenu, [data-testid="stToolbar"] [data-testid="stAppDeployButton"], footer { display: none !important; }

/* sidebar */
[data-testid="stSidebar"] { background: #ffffff; border-right: 1px solid #e6e9f2; }
[data-testid="stSidebar"] h4 { font-size: .78rem; letter-spacing: .08em; text-transform: uppercase;
  color: #64748b; font-weight: 700; margin: .4rem 0 .2rem; }
[data-testid="stSidebar"] label p { font-weight: 600; color: #334155; font-size: .85rem; }
[data-testid="stSidebarNav"] a span { font-weight: 600; }

/* bordered containers become cards */
[class*="st-key-card"] {
  background: #ffffff; border: 1px solid #e6e9f2 !important; border-radius: 16px !important;
  padding: 18px 18px 10px !important;
  box-shadow: 0 1px 2px rgba(15,23,42,.04), 0 4px 16px rgba(15,23,42,.04);
}
.card-title { font-size: 1rem; font-weight: 700; color: #0f172a; margin: 0; }
.card-sub { font-size: .8rem; color: #64748b; margin: 2px 0 6px; }

/* tabs */
.stTabs [data-baseweb="tab-list"] { gap: 6px; border-bottom: 1px solid #e6e9f2; }
.stTabs [data-baseweb="tab"] { padding: 10px 16px; border-radius: 10px 10px 0 0; font-weight: 600; color: #475569; }
.stTabs [aria-selected="true"] { color: #1d4ed8 !important; background: #eef4ff; }

/* tables */
[data-testid="stDataFrame"] { border: 1px solid #e6e9f2; border-radius: 12px; overflow: hidden; background: #fff; }

/* hero */
.hero { position: relative; overflow: hidden; border-radius: 20px; padding: 26px 30px; margin-bottom: 18px;
  background: radial-gradient(1200px 300px at 90% -40%, rgba(96,165,250,.55), transparent 60%),
              linear-gradient(120deg, #0b1b3f 0%, #12306e 55%, #1d4ed8 100%);
  color: #fff; box-shadow: 0 10px 30px rgba(29,78,216,.25); }
.hero h1 { color: #fff; font-size: 1.9rem; font-weight: 800; margin: 0; padding: 0; letter-spacing: -.02em; }
.hero p { color: rgba(255,255,255,.78); margin: 6px 0 0; font-size: .95rem; }
.hero .chips { display: flex; gap: 8px; flex-wrap: wrap; margin-top: 14px; }
.hero .chip { background: rgba(255,255,255,.12); border: 1px solid rgba(255,255,255,.18); color: #fff;
  padding: 5px 12px; border-radius: 999px; font-size: .8rem; font-weight: 500; backdrop-filter: blur(4px); }

/* KPI cards */
.kpis { display: grid; grid-template-columns: repeat(auto-fit, minmax(170px, 1fr)); gap: 14px; margin: 4px 0 18px; }
.kpi { background: #fff; border: 1px solid #e6e9f2; border-radius: 16px; padding: 16px 18px; position: relative;
  box-shadow: 0 1px 2px rgba(15,23,42,.04), 0 4px 16px rgba(15,23,42,.04); overflow: hidden; }
.kpi:before { content: ""; position: absolute; left: 0; top: 0; bottom: 0; width: 4px; background: var(--accent); }
.kpi .top { display: flex; align-items: center; justify-content: space-between; }
.kpi .label { font-size: .78rem; font-weight: 600; color: #64748b; text-transform: uppercase; letter-spacing: .05em; }
.kpi .icon { width: 34px; height: 34px; border-radius: 10px; display: grid; place-items: center; font-size: 1.05rem;
  background: var(--tint); }
.kpi .value { font-size: 1.95rem; font-weight: 800; color: #0f172a; margin-top: 6px; letter-spacing: -.02em; line-height: 1.1; }
.kpi .sub { font-size: .8rem; color: #64748b; margin-top: 4px; }
.kpi .bar { height: 6px; background: #eef2f7; border-radius: 99px; margin-top: 10px; overflow: hidden; }
.kpi .bar > span { display: block; height: 100%; background: var(--accent); border-radius: 99px; }

/* stage tracker */
.stages { display: grid; grid-template-columns: repeat(var(--n), 1fr); gap: 10px; margin: 6px 0 4px; }
.stage { background: #fff; border: 1px solid #e6e9f2; border-radius: 14px; padding: 12px 14px; position: relative; }
.stage .dot { width: 10px; height: 10px; border-radius: 50%; background: var(--c); display: inline-block; margin-right: 6px; }
.stage .name { font-size: .78rem; font-weight: 600; color: #475569; }
.stage .num { font-size: 1.6rem; font-weight: 800; color: #0f172a; margin-top: 4px; line-height: 1.1; }
.stage .split { font-size: .74rem; color: #64748b; margin-top: 2px; }
.stage .meter { height: 5px; background: #eef2f7; border-radius: 99px; margin-top: 8px; overflow: hidden; }
.stage .meter > span { display: block; height: 100%; background: var(--c); }
.stage:not(:last-child):after { content: "›"; position: absolute; right: -9px; top: 50%; transform: translateY(-50%);
  color: #cbd5e1; font-size: 1.2rem; font-weight: 700; z-index: 1; }
@media (max-width: 900px) { .stages { grid-template-columns: repeat(3, 1fr); } .stage:after { display: none; } }

.legend-hint { font-size: .8rem; color: #64748b; margin: 0 0 8px; }

/* ---------- motion ---------- */
@keyframes fadeUp { from { opacity: 0; transform: translateY(14px); } to { opacity: 1; transform: none; } }
@keyframes grow { from { width: 0; } }
@keyframes shimmer { 0% { background-position: -400px 0; } 100% { background-position: 400px 0; } }
@keyframes pulse { 0%,100% { box-shadow: 0 0 0 0 rgba(220,38,38,.35); } 50% { box-shadow: 0 0 0 6px rgba(220,38,38,0); } }
.hero { animation: fadeUp .5s ease both; }
.kpi, .stage { animation: fadeUp .55s ease both; transition: transform .18s ease, box-shadow .18s ease, border-color .18s ease; }
.kpi .bar > span, .stage .meter > span { animation: grow 1.1s cubic-bezier(.2,.8,.2,1) both; }
[class*="st-key-card"] { animation: fadeUp .6s ease both; }
.kpi.alert .icon { animation: pulse 1.8s infinite; }
.kpi .hint, .stage .hint { font-size: .7rem; color: #94a3b8; margin-top: 8px; opacity: 0; transition: opacity .18s; }

/* ---------- clickable tiles: an invisible Streamlit button covers each card ---------- */
[class*="st-key-tile_"] { position: relative; gap: 0 !important; }
[class*="st-key-tile_"] [data-testid="stElementContainer"]:has(.stButton) {
  position: absolute !important; inset: 0; z-index: 4; margin: 0 !important; width: 100% !important; }
[class*="st-key-tile_"] .stButton, [class*="st-key-tile_"] .stButton button { width: 100%; height: 100%; }
[class*="st-key-tile_"] .stButton button { opacity: 0; cursor: pointer; }
[class*="st-key-tile_"]:hover .kpi, [class*="st-key-tile_"]:hover .stage {
  transform: translateY(-4px); box-shadow: 0 14px 30px rgba(15,23,42,.12); border-color: var(--accent, var(--c)); }
[class*="st-key-tile_"]:hover .hint { opacity: 1; }
[class*="st-key-tile_"] .kpi { min-height: 178px; margin: 0; }
[class*="st-key-tile_"] .stage { min-height: 152px; margin: 0; }
[class*="st-key-tile_"] .stage:after { display: none; }

/* dialog */
div[role="dialog"] { border-radius: 18px !important; }
.drill-head { display:flex; gap:10px; flex-wrap:wrap; margin: 2px 0 12px; }
.drill-head .pill { background:#eef4ff; color:#1d4ed8; border-radius:999px; padding:5px 12px; font-size:.8rem; font-weight:600; }
</style>
"""


def inject():
    st.html(CSS)


def hero(title: str, subtitle: str, chips: list[str]):
    chips_html = "".join(f'<span class="chip">{html.escape(c)}</span>' for c in chips)
    st.html(f'<div class="hero"><h1>{html.escape(title)}</h1><p>{html.escape(subtitle)}</p>'
            f'<div class="chips">{chips_html}</div></div>')


def _kpi_html(c: dict, i: int) -> str:
    accent = c.get("accent", "#2563eb")
    bar = ""
    if c.get("share") is not None:
        pct = max(0.0, min(1.0, float(c["share"]))) * 100
        bar = f'<div class="bar"><span style="width:{pct:.1f}%"></span></div>'
    cls = "kpi alert" if c.get("alert") else "kpi"
    return (f'<div class="{cls}" style="--accent:{accent};--tint:{accent}1a;animation-delay:{i * 60}ms">'
            f'<div class="top"><span class="label">{html.escape(c["label"])}</span>'
            f'<span class="icon">{c.get("icon", "")}</span></div>'
            f'<div class="value">{html.escape(str(c["value"]))}</div>'
            f'<div class="sub">{html.escape(c.get("sub", ""))}</div>{bar}'
            f'<div class="hint">Click to see the rows →</div></div>')


def kpi_tiles(cards: list[dict], key: str) -> str | None:
    """Clickable KPI cards. Each card: {id, label, value, sub?, icon?, accent?, share?, alert?}.
    Returns the id of the card clicked on this run (or None)."""
    clicked = None
    cols = st.columns(len(cards), gap="small")
    for i, (col, c) in enumerate(zip(cols, cards)):
        with col, st.container(key=f"tile_{key}_{c['id']}"):
            st.html(_kpi_html(c, i))
            if st.button(c["label"], key=f"btn_{key}_{c['id']}"):
                clicked = c["id"]
    return clicked


def stage_tiles(stages: list[dict], key: str) -> str | None:
    """Clickable pipeline stages. Each: {name, count, split, color, share}. Returns the clicked stage name."""
    clicked = None
    cols = st.columns(len(stages), gap="small")
    for i, (col, s) in enumerate(zip(cols, stages)):
        with col, st.container(key=f"tile_{key}_{i}"):
            st.html(f'<div class="stage" style="--c:{s["color"]};animation-delay:{i * 50}ms">'
                    f'<div class="name"><span class="dot"></span>{html.escape(s["name"])}</div>'
                    f'<div class="num">{s["count"]:,}</div>'
                    f'<div class="split">{html.escape(s.get("split", ""))}</div>'
                    f'<div class="meter"><span style="width:{max(2, s.get("share", 0) * 100):.1f}%"></span></div>'
                    f'<div class="hint">Click for rows →</div></div>')
            if st.button(s["name"], key=f"btn_{key}_{i}"):
                clicked = s["name"]
    return clicked


def pills(items: list[str]):
    st.html('<div class="drill-head">' + "".join(f'<span class="pill">{html.escape(t)}</span>' for t in items)
            + "</div>")


def card_title(title: str, sub: str = ""):
    st.html(f'<div class="card-title">{html.escape(title)}</div>'
            + (f'<div class="card-sub">{html.escape(sub)}</div>' if sub else ""))
