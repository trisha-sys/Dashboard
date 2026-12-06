"""Accounts dashboard: purchase orders and payment status for the invoice team.

Click any card, bar or row to see the POs behind it.
"""
from __future__ import annotations

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

import theme
import ui
from components import SEL, clicked, drill, explorer, search_all, table

d = st.session_state["data"]
po: pd.DataFrame = d["po"].copy()
po["Order Status"] = po["Order Status"].astype(str)
po["Terms"] = (po["Payment Terms"].fillna("Not set")
               .str.replace(r"(?i)^100\s*% advance.*", "100% advance", regex=True))
today = pd.Timestamp.today().normalize()
po["Age (days)"] = (today - po["Date"]).dt.days
K = "acc"
to_open = None

COLS = ["Date", "PO Number", "Company", "Country", "Amount", "Currency", "PI", "Payment Terms", "Payment",
        "Payment Raw", "Order Status", "Linked IDs", "Shipped On", "AWB", "Age (days)"]
CFG = {
    "Amount": st.column_config.NumberColumn(format="localized"),
    "Payment Raw": st.column_config.TextColumn("Payment (as entered)"),
    "Age (days)": st.column_config.NumberColumn(format="%d d"),
}


def open_po(title: str, df: pd.DataFrame):
    global to_open
    if to_open is None:
        usd_ = df.loc[df["Currency"] == "USD", "Amount"].sum()
        summary = [f"{ui.money(usd_)} USD"] + [f"{v} {k}" for k, v in df["Payment"].value_counts().items()]
        to_open = (title, df.sort_values("Date", ascending=False), dict(cols=COLS, column_config=CFG, summary=summary))


def reset_filters():
    for k in list(st.session_state):
        if k.startswith(f"{K}_"):
            del st.session_state[k]


# --------------------------------------------------------------------------- sidebar filters
with st.sidebar:
    st.markdown("#### Filters")
    q = st.text_input("Search", key=f"{K}_q", placeholder="🔎 PO, company, PI, country…")
    pay_f = st.pills("Payment", ["Received", "Partial", "Pending"], selection_mode="multi", key=f"{K}_pay")
    months = sorted(po["Month"].dropna().unique())
    month_f = st.multiselect("Month", months, key=f"{K}_month", placeholder="All months",
                             format_func=lambda m: pd.Timestamp(m).strftime("%b %Y"))
    country_f = st.multiselect("Country", sorted(po["Country"].dropna().unique()), key=f"{K}_country",
                               placeholder="All countries")
    company_f = st.multiselect("Company", sorted(po["Company"].dropna().unique()), key=f"{K}_company",
                               placeholder="All companies")
    status_f = st.multiselect("Order status", sorted(po["Order Status"].unique()), key=f"{K}_ostatus",
                              placeholder="Any")
    cur_f = st.pills("Currency", sorted(po["Currency"].unique()), selection_mode="multi", key=f"{K}_cur")
    st.button("Clear all filters", on_click=reset_filters, icon=":material/filter_alt_off:", width="stretch")

view = po
if pay_f:
    view = view[view["Payment"].isin(pay_f)]
if month_f:
    view = view[view["Month"].isin(month_f)]
if country_f:
    view = view[view["Country"].isin(country_f)]
if company_f:
    view = view[view["Company"].isin(company_f)]
if status_f:
    view = view[view["Order Status"].isin(status_f)]
if cur_f:
    view = view[view["Currency"].isin(cur_f)]
view = search_all(view, q)

usd = view[view["Currency"] == "USD"]
pending = view[view["Payment"].isin(["Pending", "Partial"])]
shipped_unpaid = view[view["Shipped"] & view["Payment"].isin(["Pending", "Partial"])]
not_linked = view[view["Order Status"] == "Not linked"]
n = max(len(view), 1)
recv = int((view["Payment"] == "Received").sum())

# --------------------------------------------------------------------------- hero + KPI tiles
other = view[view["Currency"] != "USD"].groupby("Currency")["Amount"].sum()
chips = [f"{len(view):,} of {len(po):,} POs in view", f"{view['Company'].nunique():,} customers",
         f"{view['Country'].nunique():,} countries"] + [f"+ {ui.money(v, c)} {c} (separate)" for c, v in other.items()]
theme.hero("Accounts · Purchase Orders",
           "Invoice & payment tracking · click any card, bar or row to see the POs behind it", chips)

hit = theme.kpi_tiles([
    dict(id="all", label="PO value (USD)", value=ui.money(usd["Amount"].sum()), sub=f"{len(usd):,} USD POs",
         icon="💰", accent="#2563eb"),
    dict(id="recv", label="Payment received", value=f"{recv / n:.0%}", sub=f"{recv:,} of {len(view):,} fully paid",
         icon="✅", accent="#16a34a", share=recv / n),
    dict(id="pending", label="Awaiting payment", value=f"{len(pending):,}",
         sub=f"{ui.money(pending.loc[pending['Currency'] == 'USD', 'Amount'].sum())} USD outstanding", icon="⏳",
         accent="#dc2626", share=len(pending) / n, alert=len(pending) > 0),
    dict(id="shipped", label="Shipped, not paid", value=f"{len(shipped_unpaid):,}", sub="Goods out, money not in",
         icon="🚚", accent="#f97316", share=len(shipped_unpaid) / max(len(pending), 1), alert=len(shipped_unpaid) > 0),
    dict(id="unlinked", label="Not linked", value=f"{len(not_linked):,}", sub="PO no. not found in ops sheets",
         icon="🔗", accent="#94a3b8", share=len(not_linked) / n),
], key=K)
if hit == "all":
    open_po("All POs in view", view)
elif hit == "recv":
    open_po("Fully paid POs", view[view["Payment"] == "Received"])
elif hit == "pending":
    open_po("Awaiting payment (oldest first)", pending.sort_values("Date"))
elif hit == "shipped":
    open_po("Shipped but not fully paid", shipped_unpaid)
elif hit == "unlinked":
    open_po("POs not linked to any Project / O&M order", not_linked)

st.write("")
# --------------------------------------------------------------------------- charts
c1, c2 = st.columns(2)
with c1, st.container(border=True, key="card_acc1"):
    theme.card_title("PO value per month (USD)", "Click a bar to list that month's POs")
    m = usd.dropna(subset=["Month"]).assign(M=lambda x: x["Month"].dt.strftime("%Y-%m"))
    ms = sorted(m["M"].unique())
    fig = go.Figure()
    for p in ["Received", "Partial", "Pending"]:
        s = m[m["Payment"] == p].groupby("M")["Amount"].sum().reindex(ms, fill_value=0)
        if s.sum():
            fig.add_bar(x=ms, y=s, name=p, marker_color=ui.PAYMENT_COLORS[p],
                        hovertemplate=f"{p}: <b>$%{{y:,.0f}}</b><extra></extra>")
    fig.update_layout(barmode="stack", hovermode="x unified")
    fig.update_xaxes(type="category", tickvals=ms, ticktext=[pd.Timestamp(x + "-01").strftime("%b") for x in ms])
    fig.update_yaxes(tickprefix="$", tickformat="~s")
    ev = st.plotly_chart(ui.style(fig, height=330), key=f"{K}_c_month", **SEL)
    sel = clicked(ev, f"{K}_c_month")
    if sel:
        open_po(f"POs in {pd.Timestamp(sel[0] + '-01'):%B %Y}", view[view["Month"].dt.strftime("%Y-%m").isin(sel)])

with c2, st.container(border=True, key="card_acc2"):
    theme.card_title("⏳ Payment ageing", "Unpaid / partly paid POs by days since PO date · click a bucket")
    labels = ["0–15 d", "16–30 d", "31–60 d", "61–90 d", "90+ d"]
    pend = pending.copy()
    pend["Bucket"] = pd.cut(pend["Age (days)"], bins=[-1, 15, 30, 60, 90, 10_000], labels=labels).astype(str)
    pend["USD"] = pend["Amount"].where(pend["Currency"] == "USD", 0)
    ag = pend.groupby("Bucket").agg(n=("PO Number", "size"), usd=("USD", "sum")).reindex(labels, fill_value=0)
    colors = ["#16a34a", "#84cc16", "#eab308", "#f97316", "#dc2626"]
    fig = go.Figure(go.Bar(x=labels, y=ag["n"], marker_color=colors, marker_cornerradius=6,
                           text=[f"{c} · {ui.money(u)}" if c else "" for c, u in zip(ag["n"], ag["usd"])],
                           textposition="outside", cliponaxis=False,
                           hovertemplate="<b>%{x}</b>: %{y} POs<extra></extra>"))
    fig.update_yaxes(range=[0, max(int(ag["n"].max()), 1) * 1.25])
    ev = st.plotly_chart(ui.style(fig, height=330, legend=False), key=f"{K}_c_age", **SEL)
    sel = clicked(ev, f"{K}_c_age")
    if sel:
        open_po(f"Awaiting payment · {', '.join(sel)}",
                pend[pend["Bucket"].isin(sel)].drop(columns=["Bucket", "USD"]))

# Animated world map
with st.container(border=True, key="card_map"):
    theme.card_title("🌍 Where the money comes from",
                     "Cumulative USD PO value by country, month by month · press ▶ · hover for details")
    MAPN = {"USA": "United States", "UK": "United Kingdom", "UAE": "United Arab Emirates"}
    mp = usd.dropna(subset=["Month", "Country"]).copy()
    mp["Map"] = mp["Country"].map(lambda c: MAPN.get(c, c))
    mlist = sorted(mp["Month"].unique())
    cum = (mp.groupby(["Month", "Map"])["Amount"].sum().unstack(fill_value=0).reindex(mlist, fill_value=0)
           .cumsum().stack().rename("USD").reset_index())
    cum = cum[cum["USD"] > 0]
    cum["Month"] = cum["Month"].dt.strftime("%b %Y")
    if cum.empty:
        st.info("No USD POs in this filter.")
    else:
        fig = px.choropleth(cum, locations="Map", locationmode="country names", color="USD",
                            animation_frame="Month", hover_name="Map", range_color=[0, cum["USD"].max()],
                            color_continuous_scale=["#cce3fd", "#84b9f3", "#338ced", "#1b64be", "#0e3d7e"])
        fig.update_traces(hovertemplate="<b>%{hovertext}</b><br>$%{z:,.0f}<extra></extra>",
                          marker_line_color="#ffffff", marker_line_width=0.6)
        for fr in fig.frames:
            fr.data[0].hovertemplate = "<b>%{hovertext}</b><br>$%{z:,.0f}<extra></extra>"
        fig.update_geos(showframe=False, showcoastlines=False, showland=True, landcolor="#eef2f7",
                        showcountries=True, countrycolor="#ffffff", projection_type="natural earth",
                        projection_rotation=dict(lon=20, lat=0), lataxis_range=[-58, 85],
                        bgcolor="rgba(0,0,0,0)")
        fig.update_layout(height=470, margin=dict(l=0, r=0, t=0, b=0), paper_bgcolor="rgba(0,0,0,0)",
                          coloraxis_colorbar=dict(title="", tickprefix="$", tickformat="~s", thickness=12, len=0.6),
                          font=dict(family="Inter, system-ui, sans-serif", color="#475569"))
        st.plotly_chart(ui.animate(fig, 600, 300), width="stretch", config={"displayModeBar": False},
                        key=f"{K}_map")

c3, c4 = st.columns(2)
with c3, st.container(border=True, key="card_acc3"):
    theme.card_title("Top customers (USD)", "Click a customer to list their POs")
    tc = usd.groupby("Company")["Amount"].sum().nlargest(12).sort_values()
    fig = go.Figure(go.Bar(x=tc.values, y=tc.index, orientation="h", marker_color=ui.ONE_SERIES, marker_cornerradius=6,
                           text=[ui.money(v) for v in tc.values], textposition="outside", cliponaxis=False,
                           hovertemplate="<b>%{y}</b>: $%{x:,.0f}<extra></extra>"))
    fig.update_xaxes(showticklabels=False, showgrid=False)
    ev = st.plotly_chart(ui.style(fig, height=400, legend=False), key=f"{K}_c_cust", **SEL)
    sel = clicked(ev, f"{K}_c_cust", "y")
    if sel:
        open_po(f"POs · {', '.join(sel)}", view[view["Company"].isin(sel)])

with c4, st.container(border=True, key="card_acc4"):
    theme.card_title("Top countries (USD)", "Click a country to list its POs")
    ctry = usd.groupby("Country")["Amount"].sum().nlargest(12).sort_values()
    fig = go.Figure(go.Bar(x=ctry.values, y=ctry.index, orientation="h", marker_color="#00b894",
                           marker_cornerradius=6, text=[ui.money(v) for v in ctry.values], textposition="outside",
                           cliponaxis=False, hovertemplate="<b>%{y}</b>: $%{x:,.0f}<extra></extra>"))
    fig.update_xaxes(showticklabels=False, showgrid=False)
    ev = st.plotly_chart(ui.style(fig, height=400, legend=False), key=f"{K}_c_country", **SEL)
    sel = clicked(ev, f"{K}_c_country", "y")
    if sel:
        open_po(f"POs · {', '.join(sel)}", view[view["Country"].isin(sel)])

c5, c6 = st.columns(2)
with c5, st.container(border=True, key="card_acc5"):
    theme.card_title("Payment terms", "Click a term to list its POs")
    top = view["Terms"].value_counts().head(7).sort_values()
    fig = go.Figure(go.Bar(x=top.values, y=top.index, orientation="h", marker_color="#8b5cf6", marker_cornerradius=6,
                           text=top.values, textposition="outside", cliponaxis=False,
                           hovertemplate="<b>%{y}</b>: %{x} POs<extra></extra>"))
    fig.update_xaxes(showticklabels=False, showgrid=False)
    ev = st.plotly_chart(ui.style(fig, height=320, legend=False), key=f"{K}_c_terms", **SEL)
    sel = clicked(ev, f"{K}_c_terms", "y")
    if sel:
        open_po(f"Terms · {', '.join(sel)}", view[view["Terms"].isin(sel)])

with c6, st.container(border=True, key="card_acc6"):
    theme.card_title("Order status of these POs", "Matched by PO number to Projects / O&M · click a bar")
    os_ = view["Order Status"].value_counts()
    os_ = os_.reindex([s for s in ["Initiated", "Kick-off", "Production", "Packed", "Dispatched", "Delivered",
                                   "Hold", "Cancel", "Not linked"] if s in os_.index])[::-1]
    fig = go.Figure(go.Bar(y=os_.index, x=os_.values, orientation="h", text=os_.values, textposition="outside",
                           cliponaxis=False, marker_cornerradius=6,
                           marker_color=[ui.MUTED if s == "Not linked" else ui.ONE_SERIES for s in os_.index],
                           hovertemplate="<b>%{y}</b>: %{x} POs<extra></extra>"))
    fig.update_xaxes(showticklabels=False, showgrid=False)
    ev = st.plotly_chart(ui.style(fig, height=320, legend=False), key=f"{K}_c_status", **SEL)
    sel = clicked(ev, f"{K}_c_status", "y")
    if sel:
        open_po(f"Order status · {', '.join(sel)}", view[view["Order Status"].isin(sel)])

# --------------------------------------------------------------------------- table
with st.container(border=True, key="card_acc_table"):
    theme.card_title(f"All purchase orders ({len(view)})",
                     "Search, add column filters, pick columns, download · click a row for its full story")
    _, sel_row = explorer(view.sort_values("Date", ascending=False)[COLS], f"{K}_po", column_config=CFG, height=520,
                          selectable=True, file_name="purchase_orders.csv",
                          default_cols=["Date", "PO Number", "Company", "Country", "Amount", "Currency", "PI",
                                        "Payment Terms", "Payment", "Order Status", "Linked IDs", "Shipped On"])


@st.dialog("🧾 PO details", width="large")
def po_details(r: pd.Series):
    st.markdown(f"### PO {r['PO Number']} · {r['Company']}")
    theme.pills([r["Country"] or "–", f"PI {r['PI'] or '–'}", r["Payment Terms"] or "No terms"])
    a, b, c, e = st.columns(4)
    a.metric("Amount", f"{ui.money(r['Amount'], r['Currency'])} {r['Currency']}")
    b.metric("Payment", r["Payment"])
    c.metric("Order status", r["Order Status"])
    e.metric("Shipped on", f"{r['Shipped On']:%d %b %Y}" if pd.notna(r["Shipped On"]) else "–")
    pk = po.loc[po["PO Number"] == r["PO Number"], "po_key"].iloc[0]
    rel = pd.concat([
        d["projects"].loc[d["projects"]["po_key"] == pk, ["Project ID", "Organization", "Product", "Qty", "Status",
                                                          "Dispatch Date"]]
        .rename(columns={"Project ID": "ID", "Product": "Items"}).assign(Type="Project"),
        d["om"].loc[d["om"]["po_key"] == pk, ["O&M KT ID", "Organization", "Components", "Qty", "Status",
                                              "Dispatch Date"]]
        .rename(columns={"O&M KT ID": "ID", "Components": "Items"}).assign(Type="O&M"),
    ])
    st.markdown("**Linked orders**")
    if rel.empty:
        st.info("No Project / O&M rows carry this PO number.")
    else:
        table(rel)
    lg = d["logistics"][d["logistics"]["po_key"] == pk]
    st.markdown("**Shipments**")
    if lg.empty:
        st.info("No logistics rows for this PO.")
    else:
        table(lg.drop(columns=["keys", "po_key"]).dropna(axis=1, how="all"))


if sel_row is not None:
    if st.session_state.get("_acc_row") != sel_row["PO Number"] and to_open is None:
        st.session_state["_acc_row"] = sel_row["PO Number"]
        po_details(sel_row)
else:
    st.session_state["_acc_row"] = None

if to_open is not None:
    title, df_, kw = to_open
    drill(title, df_, **kw)
