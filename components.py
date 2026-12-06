"""Reusable filter / search / table widgets."""
from __future__ import annotations

import pandas as pd
import streamlit as st
from pandas.api.types import is_bool_dtype, is_datetime64_any_dtype, is_numeric_dtype

STATUS_DOT = {
    "Initiated": "⚪", "Kick-off": "🔵", "Production": "🟣", "Packed": "🟡", "Dispatched": "🟠",
    "Delivered": "🟢", "Hold": "⏸️", "Cancel": "🔴", "Not set": "▫️", "Not linked": "▫️",
    "Received": "🟢", "Paid": "🟢", "Partial": "🟡", "Swift sent": "🟠", "Unpaid": "🔴", "Pending": "🔴",
}
DOT_COLUMNS = {"Status", "Order Status", "Payment", "Logistics Payment", "Paid (O&M)", "Paid"}


def prep(df: pd.DataFrame, cfg: dict | None = None):
    """Display copy: coloured dots on status columns, blanks instead of 'None', dates as sortable
    YYYY-MM-DD text. Returns (df, column_config) with date configs swapped to text."""
    out = df.copy()
    cfg = dict(cfg or {})
    for c in out.columns:
        s = out[c]
        if c in DOT_COLUMNS:
            out[c] = s.map(lambda v: f"{STATUS_DOT.get(str(v), '')} {v}".strip() if pd.notna(v) else "")
        elif is_datetime64_any_dtype(s):
            out[c] = s.dt.strftime("%Y-%m-%d").fillna("")
            label = cfg.get(c, {}).get("label") if isinstance(cfg.get(c), dict) else None
            cfg[c] = st.column_config.TextColumn(label or c)
        elif s.dtype == object or str(s.dtype).startswith("string"):
            out[c] = s.astype("string").fillna("")
    return out, cfg


def table(df: pd.DataFrame, column_config: dict | None = None, **kw):
    d, cfg = prep(df, column_config)
    kw.setdefault("hide_index", True)
    kw.setdefault("width", "stretch")
    return st.dataframe(d, column_config=cfg, **kw)


def search_all(df: pd.DataFrame, query: str) -> pd.DataFrame:
    """Case-insensitive search over every column. Several words = all must match (anywhere in the row)."""
    if not query or not query.strip():
        return df
    text = df.astype("string").fillna("").agg(" | ".join, axis=1).str.lower()
    mask = pd.Series(True, index=df.index)
    for word in query.lower().split():
        mask &= text.str.contains(word, regex=False)
    return df[mask]


def _date_bounds(s: pd.Series):
    s = s.dropna()
    return (s.min().date(), s.max().date()) if not s.empty else (None, None)


def column_filters(df: pd.DataFrame, key: str, exclude: tuple = ()) -> pd.DataFrame:
    """'Add filter' builder: pick any columns, get the right widget for each one."""
    candidates = [c for c in df.columns if c not in exclude]
    chosen = st.multiselect("Filter on columns", candidates, key=f"{key}_cols",
                            placeholder="➕ Add a column filter (e.g. Country, Status, Date…)")
    out = df
    if not chosen:
        return out
    cols = st.columns(min(3, len(chosen)))
    for i, col in enumerate(chosen):
        s = df[col]
        with cols[i % len(cols)]:
            if is_datetime64_any_dtype(s):
                lo, hi = _date_bounds(s)
                if lo is None:
                    st.caption(f"{col}: no dates")
                    continue
                rng = st.date_input(col, (lo, hi), min_value=lo, max_value=hi, key=f"{key}_f_{col}",
                                    format="DD/MM/YYYY")
                if isinstance(rng, (tuple, list)) and len(rng) == 2:
                    out = out[out[col].between(pd.Timestamp(rng[0]), pd.Timestamp(rng[1]))]
            elif is_bool_dtype(s):
                v = st.segmented_control(col, ["Yes", "No"], key=f"{key}_f_{col}")
                if v:
                    out = out[out[col] == (v == "Yes")]
            elif is_numeric_dtype(s) and s.nunique() > 12:
                lo, hi = float(s.min()), float(s.max())
                if lo < hi:
                    rng = st.slider(col, lo, hi, (lo, hi), key=f"{key}_f_{col}")
                    out = out[out[col].between(*rng) | (out[col].isna() & (rng == (lo, hi)))]
            else:
                vals = s.astype("string").fillna("(blank)")
                opts = vals.value_counts().index.tolist()
                if len(opts) <= 300:
                    picked = st.multiselect(col, opts, key=f"{key}_f_{col}", placeholder="Any")
                    if picked:
                        out = out[vals.loc[out.index].isin(picked)]
                else:
                    txt = st.text_input(f"{col} contains", key=f"{key}_f_{col}")
                    if txt:
                        out = out[vals.loc[out.index].str.contains(txt, case=False, regex=False)]
    return out


def explorer(df: pd.DataFrame, key: str, *, column_config: dict | None = None, height: int = 480,
             default_cols: list[str] | None = None, selectable: bool = False, file_name: str = "data.csv",
             hidden: tuple = ()):
    """Search box + column filters + column picker + table + download.

    Returns (filtered_df, selected_row or None).
    """
    df = df.drop(columns=[c for c in hidden if c in df.columns])
    top = st.columns([3, 1.2, 1])
    q = top[0].text_input("Search", key=f"{key}_q", placeholder="🔎 Search anything in this table…",
                          label_visibility="collapsed")
    with top[1].popover("Columns", icon=":material/view_column:", width="stretch"):
        all_cols = list(df.columns)
        show = st.multiselect("Show columns", all_cols, default=default_cols or all_cols, key=f"{key}_show")
    filtered = column_filters(search_all(df, q), key)
    top[2].download_button("CSV", filtered.to_csv(index=False).encode("utf-8"), file_name=file_name,
                           mime="text/csv", icon=":material/download:", key=f"{key}_dl", width="stretch")
    st.caption(f"Showing **{len(filtered):,}** of {len(df):,} rows"
               + (" · click a row to open its details" if selectable else ""))
    shown = filtered[[c for c in (show or all_cols) if c in filtered.columns]].reset_index(drop=True)
    kwargs = dict(height=height, column_config=column_config or {}, key=f"{key}_tbl")
    if selectable:
        event = table(shown, on_select="rerun", selection_mode="single-row", **kwargs)
        rows = event.selection.rows if event else []
        return filtered, (filtered.iloc[rows[0]] if rows and rows[0] < len(filtered) else None)
    table(shown, **kwargs)
    return filtered, None


@st.dialog("🔎 Breakdown", width="large")
def drill(title: str, df: pd.DataFrame, *, cols: list[str] | None = None, column_config: dict | None = None,
          summary: list[str] | None = None, hidden: tuple = ()):
    """Modal that shows exactly the rows behind whatever was clicked, sheet-style."""
    import theme  # local import avoids a cycle

    st.markdown(f"#### {title}")
    theme.pills([f"{len(df):,} rows"] + (summary or []))
    if df.empty:
        st.info("No rows match.")
        return
    show = df[[c for c in (cols or df.columns) if c in df.columns]]
    explorer(show, f"drill_{abs(hash(title)) % 10**8}", column_config=column_config, height=460,
             file_name=f"{title[:40].strip().replace(' ', '_')}.csv", hidden=hidden)


def clicked(event, key: str, field: str = "x") -> list:
    """Chart values selected on THIS click (so closing the pop-up doesn't reopen it on the next rerun)."""
    vals = chart_points(event, field)
    sig = tuple(map(str, vals))
    last = st.session_state.get(f"_sel_{key}")
    st.session_state[f"_sel_{key}"] = sig
    return vals if vals and sig != last else []


def chart_points(event, field: str = "x") -> list:
    """Values clicked/box-selected on a plotly chart."""
    try:
        pts = event.selection.points
    except Exception:
        return []
    return [p.get(field) for p in pts if p.get(field) is not None]


SEL = dict(on_select="rerun", selection_mode=("points",), width="stretch", config={"displayModeBar": False})
