"""Operations dashboard: Projects + O&M, linked to Logistics by Project / KT ID.

Everything is clickable: KPI cards, pipeline stages, chart bars and table rows open a pop-up with
the exact sheet rows behind them.
"""
from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import theme
import ui
from components import SEL, clicked, drill, explorer, search_all, table
from data import STATUS_ORDER

d = st.session_state["data"]
orders: pd.DataFrame = d["orders"].copy()
orders["Status"] = orders["Status"].astype(str)
logistics: pd.DataFrame = d["logistics"].copy()
projects: pd.DataFrame = d["projects"]
om: pd.DataFrame = d["om"]
today = pd.Timestamp.today().normalize()
K = "ops"


def reset_filters():
    for k in list(st.session_state):
        if k.startswith(f"{K}_"):
            del st.session_state[k]


# --------------------------------------------------------------------------- sidebar filters
with st.sidebar:
    st.markdown("#### Filters")
    q = st.text_input("Search", key=f"{K}_q", placeholder="🔎 ID, org, PO, AWB, device…")
    types = st.pills("Type", ["Project", "O&M"], selection_mode="multi", default=["Project", "O&M"],
                     key=f"{K}_type") or ["Project", "O&M"]
    status_opts = [s for s in STATUS_ORDER if s in set(orders["Status"])]
    statuses = st.multiselect("Status", status_opts, key=f"{K}_status", placeholder="All statuses")
    pocs = st.multiselect("POC", sorted(ui.explode_poc(orders["POC"]).unique()), key=f"{K}_poc",
                          placeholder="All POCs")
    orgs = st.multiselect("Organisation", sorted(orders["Organization"].dropna().unique()), key=f"{K}_org",
                          placeholder="All organisations")
    locs = st.multiselect("Location", sorted(orders["Location"].dropna().str.title().unique()), key=f"{K}_loc",
                          placeholder="All locations")
    lo_d, hi_d = orders["Initiated"].min(), max(orders["Initiated"].max(), today)
    dates = st.date_input("Initiated between", (lo_d.date(), hi_d.date()), min_value=lo_d.date(),
                          max_value=hi_d.date(), key=f"{K}_dates", format="DD/MM/YYYY")
    st.button("Clear all filters", on_click=reset_filters, icon=":material/filter_alt_off:", width="stretch")

view = orders[orders["Type"].isin(types)]
if statuses:
    view = view[view["Status"].isin(statuses)]
if pocs:
    view = view[view["POC"].fillna("").map(lambda s: any(p in s for p in pocs))]
if orgs:
    view = view[view["Organization"].isin(orgs)]
if locs:
    view = view[view["Location"].str.title().isin(locs)]
if isinstance(dates, (tuple, list)) and len(dates) == 2:
    view = view[view["Initiated"].between(pd.Timestamp(dates[0]), pd.Timestamp(dates[1]))
                | view["Initiated"].isna()]
view = search_all(view, q)

# --------------------------------------------------------------------------- shared table setup
DATE = lambda label=None: st.column_config.DateColumn(label, format="DD MMM YY")  # noqa: E731
ORDER_CFG = {
    "Qty": st.column_config.NumberColumn(format="%d"),
    "Ship Date": DATE("Shipped (logistics)"),
    "Days Open": st.column_config.ProgressColumn(format="%d days", min_value=0,
                                                 max_value=int(orders["Days Open"].max() or 1)),
    "Overdue": st.column_config.CheckboxColumn("⚠️ Overdue"),
    "In Logistics": st.column_config.CheckboxColumn(),
    "Category": st.column_config.TextColumn("O&M type"),
}
ORDER_COLS = ["Type", "ID", "Organization", "Items", "Qty", "Status", "Initiated", "Expected Packing",
              "Dispatched", "Ship Date", "AWB", "Logistics Payment", "Paid (O&M)", "POC", "Location",
              "PO Number", "Category", "Days Open", "Overdue"]
to_open = None  # (title, df, kwargs) - only one pop-up per run


def open_orders(title: str, df: pd.DataFrame, extra: list[str] | None = None):
    global to_open
    if to_open is None:
        s = df["Status"].value_counts()
        summary = [f"{v} {k}" for k, v in s.head(4).items()]
        if "Qty" in df:
            summary.append(f"{int(df['Qty'].sum()):,} units")
        to_open = (title, df.sort_values("Initiated", ascending=False),
                   dict(cols=ORDER_COLS, column_config=ORDER_CFG, summary=summary + (extra or [])))


# --------------------------------------------------------------------------- hero + KPI tiles
status = view["Status"]
n = max(len(view), 1)
active = view[~status.isin(["Delivered", "Cancel"])]
transit = view[status == "Dispatched"]
overdue = view[view["Overdue"]]
hold = view[status == "Hold"]
deliv = view[status == "Delivered"]
unpaid = view[view["Logistics Payment"].isin(["Unpaid", "Partial"])]

theme.hero(
    "Operations",
    "Projects & O&M orders, linked to logistics by Project ID / O&M KT ID · click anything to see its rows",
    [f"{len(view):,} of {len(orders):,} orders in view",
     f"{int((view['Type'] == 'Project').sum()):,} projects · {int((view['Type'] == 'O&M').sum()):,} O&M",
     f"{int(view['In Logistics'].sum()):,} with shipments", f"Today {today:%d %b %Y}"],
)
hit = theme.kpi_tiles([
    dict(id="active", label="Active orders", value=f"{len(active):,}", sub=f"{len(active) / n:.0%} still open",
         icon="⚙️", accent="#2563eb", share=len(active) / n),
    dict(id="transit", label="In transit", value=f"{len(transit):,}", sub="Dispatched, awaiting delivery",
         icon="🚚", accent="#f97316", share=len(transit) / n),
    dict(id="overdue", label="Overdue packing", value=f"{len(overdue):,}", sub="Past expected packing date",
         icon="⚠️", accent="#dc2626", share=len(overdue) / max(len(active), 1), alert=len(overdue) > 0),
    dict(id="hold", label="On hold", value=f"{len(hold):,}", sub="Waiting on customer / internal", icon="⏸️",
         accent="#a855f7", share=len(hold) / max(len(active), 1)),
    dict(id="deliv", label="Delivered", value=f"{len(deliv):,}", sub=f"{len(deliv) / n:.0%} completion rate",
         icon="✅", accent="#16a34a", share=len(deliv) / n),
    dict(id="unpaid", label="Unpaid shipments", value=f"{len(unpaid):,}", sub="Unpaid or partly paid",
         icon="💳", accent="#eab308", share=len(unpaid) / max(int(view["In Logistics"].sum()), 1)),
], key=K)
if hit == "active":
    open_orders("Active orders (not delivered / cancelled)", active)
elif hit == "transit":
    open_orders("In transit (dispatched)", transit)
elif hit == "overdue":
    od = overdue.assign(**{"Days Late": (today - overdue["Expected Packing"]).dt.days})
    open_orders("Overdue packing", od)
    to_open[2]["cols"] = ["Days Late"] + ORDER_COLS
elif hit == "hold":
    open_orders("On hold", hold)
elif hit == "deliv":
    open_orders("Delivered", deliv)
elif hit == "unpaid":
    open_orders("Shipments unpaid / partly paid", unpaid)

st.write("")
# --------------------------------------------------------------------------- pipeline stage tiles
STAGE_COLORS = {"Initiated": "#94a3b8", "Kick-off": "#60a5fa", "Production": "#8b5cf6", "Packed": "#eab308",
                "Dispatched": "#f97316", "Delivered": "#16a34a", "Hold": "#a855f7", "Cancel": "#ef4444"}
stage_rows = []
for s in ["Initiated", "Kick-off", "Production", "Packed", "Dispatched", "Delivered", "Hold", "Cancel"]:
    sub = view[status == s]
    if s in ("Hold", "Cancel") and sub.empty:
        continue
    p_, o_ = int((sub["Type"] == "Project").sum()), int((sub["Type"] == "O&M").sum())
    stage_rows.append(dict(name=s, count=len(sub), split=f"{p_} project · {o_} O&M", color=STAGE_COLORS[s],
                           share=len(sub) / n))
with st.container(border=True, key="card_stages"):
    theme.card_title("Order pipeline", "Where every order sits right now · click a stage to list its orders")
    st_hit = theme.stage_tiles(stage_rows, key=f"{K}_stage")
    if st_hit:
        open_orders(f"Stage: {st_hit}", view[status == st_hit])

# --------------------------------------------------------------------------- charts (click → rows)
c1, c2 = st.columns([1.35, 1])
with c1, st.container(border=True, key="card_month"):
    theme.card_title("New orders per month", "Click a month to list the orders started that month")
    m = view.dropna(subset=["Initiated"]).assign(Month=lambda x: x["Initiated"].dt.strftime("%Y-%m"))
    months = sorted(m["Month"].unique())
    fig = go.Figure()
    for t in [t for t in ["Project", "O&M"] if t in types]:
        counts = m[m["Type"] == t]["Month"].value_counts().reindex(months, fill_value=0)
        fig.add_bar(x=months, y=counts, name=t, marker_color=ui.TYPE_COLORS[t],
                    hovertemplate=f"{t}: <b>%{{y}}</b><extra></extra>")
    totals = m["Month"].value_counts().reindex(months, fill_value=0)
    fig.add_scatter(x=months, y=totals, mode="text", text=totals, textposition="top center",
                    textfont=dict(size=11, color="#334155"), showlegend=False, hoverinfo="skip")
    fig.update_layout(barmode="stack", hovermode="x unified")
    fig.update_xaxes(type="category", tickvals=months,
                     ticktext=[pd.Timestamp(x + "-01").strftime("%b") for x in months])
    fig.update_yaxes(range=[0, (totals.max() if len(totals) else 1) * 1.18])
    ev = st.plotly_chart(ui.style(fig, height=320, legend=len(types) > 1), key=f"{K}_c_month", **SEL)
    sel = [p for p in clicked(ev, f"{K}_c_month") if isinstance(p, str)]
    if sel:
        open_orders(f"Orders started in {pd.Timestamp(sel[0] + '-01'):%B %Y}",
                    m[m["Month"].isin(sel)].drop(columns="Month"))

with c2, st.container(border=True, key="card_pay"):
    theme.card_title("Shipment payments", "Click a status to list those orders")
    pay = view.loc[view["In Logistics"], "Logistics Payment"].fillna("Not set").value_counts()
    pay = pay.reindex([p for p in ["Received", "Partial", "Swift sent", "Unpaid", "Not set"] if p in pay.index])
    if pay.empty:
        st.info("No shipments in this filter.")
    else:
        fig = go.Figure(go.Bar(y=pay.index[::-1], x=pay.values[::-1], orientation="h", marker_cornerradius=6,
                               marker_color=[ui.PAYMENT_COLORS.get(p, ui.MUTED) for p in pay.index[::-1]],
                               text=[f"{v}  ·  {v / pay.sum():.0%}" for v in pay.values[::-1]],
                               textposition="outside", cliponaxis=False,
                               hovertemplate="<b>%{y}</b>: %{x} orders<extra></extra>"))
        fig.update_xaxes(showticklabels=False, showgrid=False)
        fig.update_layout(bargap=0.35)
        ev = st.plotly_chart(ui.style(fig, height=320, legend=False), key=f"{K}_c_pay", **SEL)
        sel = clicked(ev, f"{K}_c_pay", "y")
        if sel:
            lp = view["Logistics Payment"].fillna("Not set")
            open_orders(f"Shipment payment: {', '.join(sel)}", view[view["In Logistics"] & lp.isin(sel)])

c3, c4 = st.columns(2)
with c3, st.container(border=True, key="card_poc"):
    theme.card_title("Open orders by POC", "Click a name to see their open orders")
    poc = ui.explode_poc(active["POC"]).value_counts().sort_values()
    if poc.empty:
        st.info("No open orders in this filter.")
    else:
        fig = go.Figure(go.Bar(x=poc.values, y=poc.index, orientation="h", marker_color=ui.ONE_SERIES,
                               marker_cornerradius=6, text=poc.values, textposition="outside", cliponaxis=False,
                               hovertemplate="<b>%{y}</b>: %{x} open<extra></extra>"))
        fig.update_xaxes(showticklabels=False, showgrid=False)
        fig.update_layout(bargap=0.4)
        ev = st.plotly_chart(ui.style(fig, height=max(260, 30 * len(poc) + 20), legend=False),
                             key=f"{K}_c_poc", **SEL)
        sel = clicked(ev, f"{K}_c_poc", "y")
        if sel:
            open_orders(f"Open orders · POC {', '.join(sel)}",
                        active[active["POC"].fillna("").map(lambda s: any(p in s for p in sel))])

with c4, st.container(border=True, key="card_active"):
    theme.card_title("Active pipeline by type", "Open orders only · click a bar")
    act_order = [s for s in ["Initiated", "Kick-off", "Production", "Packed", "Dispatched", "Hold"]
                 if s in set(active["Status"])]
    if not act_order:
        st.info("No open orders in this filter.")
    else:
        fig = go.Figure()
        for t in [t for t in ["Project", "O&M"] if t in types]:
            cnt = active[active["Type"] == t]["Status"].value_counts().reindex(act_order[::-1], fill_value=0)
            fig.add_bar(y=cnt.index, x=cnt.values, name=t, orientation="h", marker_color=ui.TYPE_COLORS[t],
                        text=[str(v) if v else "" for v in cnt.values], textposition="inside",
                        insidetextanchor="middle", textfont=dict(color="#ffffff", size=12),
                        hovertemplate=f"<b>%{{y}}</b> · {t}: %{{x}}<extra></extra>")
        fig.update_layout(barmode="stack", bargap=0.4)
        fig.update_xaxes(showticklabels=False, showgrid=False)
        ev = st.plotly_chart(ui.style(fig, height=max(260, 34 * len(act_order) + 60), legend=len(types) > 1),
                             key=f"{K}_c_stage", **SEL)
        sel = clicked(ev, f"{K}_c_stage", "y")
        if sel:
            open_orders(f"Active · {', '.join(sel)}", active[active["Status"].isin(sel)])

# --------------------------------------------------------------------------- tables
st.write("")
no_log = view[view["Status"].isin(["Dispatched", "Delivered"]) & ~view["In Logistics"]]
tabs = st.tabs([f"📋 Order tracker ({len(view)})", f"🚚 Logistics ({len(logistics)})",
                f"❓ Missing in logistics ({len(no_log)})", "📁 Projects sheet", "🔧 O&M sheet"])


@st.dialog("📦 Order details", width="large")
def order_details(row: pd.Series):
    key = row["key"]
    st.markdown(f"### {row['ID']} · {row['Organization'] or ''}")
    theme.pills([row["Type"], str(row["Status"]), f"POC {row['POC'] or '–'}", f"PO {row['PO Number'] or '–'}"])
    a, b, c, e, f = st.columns(5)
    fmt = lambda v: f"{v:%d %b %Y}" if pd.notna(v) else "–"  # noqa: E731
    a.metric("Initiated", fmt(row["Initiated"]))
    b.metric("Expected packing", fmt(row["Expected Packing"]))
    c.metric("Dispatched", fmt(row["Dispatched"]))
    e.metric("Shipped (logistics)", fmt(row["Ship Date"]))
    f.metric("Days open", "–" if pd.isna(row["Days Open"]) else f"{int(row['Days Open'])}")
    src = projects if row["Type"] == "Project" else om
    st.markdown(f"**{row['Type']} sheet rows**")
    table(src[src["key"] == key].drop(columns=["key", "po_key"]).dropna(axis=1, how="all"))
    st.markdown("**Logistics rows**")
    lg = logistics[logistics["keys"].map(lambda ks: key in ks)]
    if lg.empty:
        st.info("No logistics entry for this ID yet.")
    else:
        table(lg.drop(columns=["keys", "po_key"]).dropna(axis=1, how="all"))


with tabs[0]:
    _, sel_row = explorer(view.sort_values("Initiated", ascending=False)[ORDER_COLS + ["key"]], f"{K}_orders",
                          column_config=ORDER_CFG, height=480, selectable=True, file_name="orders.csv",
                          hidden=("key",),
                          default_cols=["Type", "ID", "Organization", "Items", "Qty", "Status", "Initiated",
                                        "Expected Packing", "Dispatched", "AWB", "Logistics Payment", "POC",
                                        "PO Number", "Days Open", "Overdue"])
    if sel_row is not None:
        sig = f"{sel_row['Type']}|{sel_row['ID']}"
        if st.session_state.get("_ops_row") != sig and to_open is None:
            st.session_state["_ops_row"] = sig
            order_details(orders[(orders["ID"] == sel_row["ID"]) & (orders["Type"] == sel_row["Type"])].iloc[0])
    else:
        st.session_state["_ops_row"] = None

with tabs[1]:
    nl = int((~logistics["Linked"]).sum())
    if nl:
        st.caption(f"{nl} logistics row(s) have an ID not found in the Projects / O&M sheets (Linked = unticked).")
    explorer(logistics.sort_values("Ship Date", ascending=False), f"{K}_log", file_name="logistics.csv",
             hidden=("keys", "po_key"), height=520,
             column_config={"Linked": st.column_config.CheckboxColumn()})

with tabs[2]:
    st.caption("Orders marked Dispatched/Delivered in Projects / O&M but with no matching row in the logistics sheet.")
    explorer(no_log[ORDER_COLS], f"{K}_nolog", column_config=ORDER_CFG, height=420, file_name="missing_logistics.csv")

with tabs[3]:
    explorer(projects, f"{K}_proj", hidden=("key", "po_key"), height=520, file_name="projects.csv")

with tabs[4]:
    explorer(om, f"{K}_om", hidden=("key", "po_key", "Type Raw", "Paid Raw"), height=520, file_name="om.csv")

# --------------------------------------------------------------------------- open the pop-up (one per run)
if to_open is not None:
    title, df_, kw = to_open
    drill(title, df_, **kw)
