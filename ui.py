"""Shared colours, chart styling and small UI helpers."""
from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

# Categorical slots (fixed order: colour follows the entity, never its rank).
TYPE_COLORS = {"Project": "#257de0", "O&M": "#f47230"}
ONE_SERIES = "#257de0"
MUTED = "#9c9c9c"

# Status palette - always shown with a text label, never colour alone.
PAYMENT_COLORS = {
    "Received": "#0aac23", "Paid": "#0aac23",
    "Partial": "#fbb315", "Swift sent": "#f18a59",
    "Unpaid": "#dc3c3d", "Pending": "#dc3c3d",
    "Not set": MUTED,
}

CURRENCY_SYMBOL = {"USD": "$", "EUR": "€", "INR": "₹"}


def style(fig: go.Figure, height: int = 320, legend: bool = True) -> go.Figure:
    fig.update_layout(
        height=height,
        margin=dict(l=4, r=16, t=30 if legend else 6, b=4),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font=dict(family="Inter, system-ui, sans-serif", size=12, color="#475569"),
        showlegend=legend,
        legend=dict(orientation="h", yanchor="bottom", y=1.0, xanchor="left", x=0, title_text="",
                    traceorder="normal",
                    font=dict(size=12, color="#334155")),
        bargap=0.35,
        hoverlabel=dict(font_size=13, font_family="Inter, system-ui, sans-serif", bgcolor="#0f172a",
                        font_color="#ffffff", bordercolor="#0f172a"),
        dragmode=False,
    )
    fig.update_xaxes(showgrid=False, title_text="", linecolor="#e2e8f0", tickangle=0, ticks="",
                     tickfont=dict(color="#64748b"), automargin=True)
    fig.update_yaxes(gridcolor="#eef2f7", zeroline=False, title_text="", ticks="", tickfont=dict(color="#64748b"),
                     automargin=True)
    fig.update_traces(marker_line_width=0, selector=dict(type="bar"))
    # Leave room for outside labels on single-trace horizontal bars so they never get clipped.
    bars = [t for t in fig.data if t.type == "bar"]
    if len(bars) == 1 and bars[0].orientation == "h" and bars[0].textposition == "outside" and not fig.frames:
        xmax = max((v for v in bars[0].x if v is not None), default=0)
        fig.update_xaxes(range=[0, xmax * 1.22 or 1])
    return fig


def animate(fig: go.Figure, frame_ms: int = 700, transition_ms: int = 450) -> go.Figure:
    """Tune a plotly-express animation and open it on the LAST frame (latest month); ▶ replays it."""
    if not fig.frames:
        return fig
    if fig.layout.updatemenus:
        btn = fig.layout.updatemenus[0].buttons[0].args[1]
        btn["frame"]["duration"] = frame_ms
        btn["transition"]["duration"] = transition_ms
        btn["transition"]["easing"] = "cubic-in-out"
    if fig.layout.sliders:
        fig.layout.sliders[0].active = len(fig.frames) - 1
        fig.layout.sliders[0].currentvalue.prefix = ""
        fig.layout.sliders[0].pad = dict(t=30)
    last = fig.frames[-1]
    for i, tr in enumerate(last.data):
        if i < len(fig.data):
            fig.data[i].update(tr)
    return fig


def chart(fig: go.Figure):
    st.plotly_chart(fig, width="stretch", config={"displayModeBar": False})


def money(v: float, cur: str = "USD") -> str:
    if v is None or pd.isna(v):
        return "–"
    sym = CURRENCY_SYMBOL.get(cur, "")
    if abs(v) >= 1_000_000:
        return f"{sym}{v / 1_000_000:,.2f}M"
    if abs(v) >= 1_000:
        return f"{sym}{v / 1_000:,.1f}K"
    return f"{sym}{v:,.0f}"


def explode_poc(s: pd.Series) -> pd.Series:
    return s.dropna().str.split(r"\s*,\s*").explode().str.strip().replace("", pd.NA).dropna()


def csv_download(df: pd.DataFrame, name: str, label: str = "Download CSV"):
    st.download_button(label, df.to_csv(index=False).encode("utf-8"), file_name=name,
                       mime="text/csv", icon=":material/download:")


def _run_app_if_main():
    """The cloud app was deployed with ui.py as its main file; if run directly, start the real app."""
    if __name__ == "__main__":
        import runpy
        from pathlib import Path

        runpy.run_path(str(Path(__file__).with_name("app.py")), run_name="__main__")


def search_filter(df: pd.DataFrame, query: str, cols: list[str]) -> pd.DataFrame:
    if not query:
        return df
    q = query.strip().lower()
    mask = pd.Series(False, index=df.index)
    for c in cols:
        if c in df:
            mask |= df[c].astype("string").str.lower().str.contains(q, regex=False, na=False)
    return df[mask]


_run_app_if_main()
