"""Insights: lead times, on-time packing, product mix, O&M parts, customers - with animated charts."""
from __future__ import annotations

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

import theme
import ui
from components import SEL, clicked, drill, explorer

d = st.session_state["data"]
orders: pd.DataFrame = d["orders"].copy()
orders["Status"] = orders["Status"].astype(str)
projects: pd.DataFrame = d["projects"].copy()
om: pd.DataFrame = d["om"].copy()
K = "ins"
to_open = None

PROJ_COLS = ["Project ID", "Organization", "Product", "Product Type", "Qty", "Status", "Initiation Date",
             "Expected Packing", "Packaging Date", "Dispatch Date", "Lead Days", "Packing On Time", "Application",
             "Location", "POC", "PO Number"]
OM_COLS = ["O&M KT ID", "Organization", "Device ID", "Components", "Qty", "Type", "Paid", "Status",
           "Initiation Date", "Dispatch Date", "Location", "POC", "PO Number"]


def want(title, df, cols, summary=None):
    global to_open
    if to_open is None:
        to_open = (title, df, dict(cols=cols, summary=summary or []))


# --------------------------------------------------------------------------- derived metrics
projects["Product"] = projects["Product"].fillna("Not set").str.replace("AQBOT_L", "AQBot Lite")
projects["Lead Days"] = (projects["Dispatch Date"] - projects["Initiation Date"]).dt.days
projects.loc[projects["Lead Days"] < 0, "Lead Days"] = pd.NA
has_pack = projects["Packaging Date"].notna() & projects["Expected Packing"].notna()
projects["Packing On Time"] = pd.NA
projects.loc[has_pack, "Packing On Time"] = projects.loc[has_pack, "Packaging Date"] <= projects.loc[
    has_pack, "Expected Packing"]
projects["Month"] = projects["Initiation Date"].dt.to_period("M").dt.to_timestamp()

with st.sidebar:
    st.markdown("#### Filters")
    prod_f = st.multiselect("Product", sorted(projects["Product"].unique()), key=f"{K}_prod", placeholder="All")
    app_f = st.multiselect("Application", sorted(projects["Application"].dropna().unique()), key=f"{K}_app",
                           placeholder="All")
    omtype_f = st.multiselect("O&M type", sorted(om["Type"].unique()), key=f"{K}_omt", placeholder="All")
pv = projects
if prod_f:
    pv = pv[pv["Product"].isin(prod_f)]
if app_f:
    pv = pv[pv["Application"].isin(app_f)]
ov = om[om["Type"].isin(omtype_f)] if omtype_f else om

lead = pv["Lead Days"].dropna()
ontime = pv["Packing On Time"].dropna().astype(bool)
units = int(pv.loc[pv["Status"].isin(["Dispatched", "Delivered"]), "Qty"].sum())
top_prod = pv.groupby("Product")["Qty"].sum().sort_values(ascending=False)
warranty = (ov["Type"] == "Under Warranty").mean() if len(ov) else 0
cust_counts = orders.groupby("Organization")["ID"].nunique()
repeat = int((cust_counts > 1).sum())

theme.hero("Insights", "Lead times, on-time packing, product mix, O&M parts and customers · press ▶ on the "
                       "animated charts", [f"{len(pv):,} project lines", f"{len(ov):,} O&M orders",
                                          f"{orders['Organization'].nunique():,} customers"])

hit = theme.kpi_tiles([
    dict(id="lead", label="Avg lead time", value=f"{lead.mean():.0f} d" if len(lead) else "–",
         sub=f"Initiation → dispatch · median {lead.median():.0f} d" if len(lead) else "", icon="⏱️",
         accent="#2563eb"),
    dict(id="ontime", label="On-time packing", value=f"{ontime.mean():.0%}" if len(ontime) else "–",
         sub=f"{int(ontime.sum())} of {len(ontime)} packed by expected date", icon="🎯", accent="#16a34a",
         share=ontime.mean() if len(ontime) else 0),
    dict(id="units", label="Units shipped", value=f"{units:,}", sub="Projects dispatched / delivered", icon="📦",
         accent="#f97316"),
    dict(id="top", label="Top product", value=top_prod.index[0] if len(top_prod) else "–",
         sub=f"{int(top_prod.iloc[0]):,} units ordered" if len(top_prod) else "", icon="🏆", accent="#8b5cf6"),
    dict(id="warranty", label="O&M under warranty", value=f"{warranty:.0%}", sub="Free-of-charge service",
         icon="🛡️", accent="#eab308", share=warranty),
    dict(id="repeat", label="Repeat customers", value=f"{repeat:,}",
         sub=f"of {len(cust_counts):,} ordered more than once", icon="🔁", accent="#0ea5e9",
         share=repeat / max(len(cust_counts), 1)),
], key=K)
if hit == "lead":
    want("Project lead times (slowest first)", pv.dropna(subset=["Lead Days"]).sort_values("Lead Days",
                                                                                         ascending=False), PROJ_COLS)
elif hit == "ontime":
    want("Packing vs expected date (late first)", pv[pv["Packing On Time"].notna()].sort_values("Packing On Time"),
         PROJ_COLS)
elif hit == "units":
    want("Units shipped", pv[pv["Status"].isin(["Dispatched", "Delivered"])], PROJ_COLS)
elif hit == "top" and len(top_prod):
    want(f"All {top_prod.index[0]} orders", pv[pv["Product"] == top_prod.index[0]], PROJ_COLS)
elif hit == "warranty":
    want("O&M under warranty", ov[ov["Type"] == "Under Warranty"], OM_COLS)
elif hit == "repeat":
    rc = cust_counts[cust_counts > 1].index
    want("Orders from repeat customers", orders[orders["Organization"].isin(rc)].sort_values(
        ["Organization", "Initiated"]), ["Organization", "Type", "ID", "Items", "Qty", "Status", "Initiated", "POC"])

st.write("")
# --------------------------------------------------------------------------- motion
c1, c2 = st.columns(2)
with c1, st.container(border=True, key="card_race"):
    theme.card_title("🏁 Customer race", "Top 10 customers by cumulative orders, month by month · press ▶")
    o = orders.dropna(subset=["Initiated", "Organization"]).copy()
    o["Month"] = o["Initiated"].dt.to_period("M").dt.to_timestamp()
    months = sorted(o["Month"].unique())
    top = o["Organization"].value_counts().head(10).index
    grid = (o[o["Organization"].isin(top)].groupby(["Month", "Organization"]).size()
            .unstack(fill_value=0).reindex(months, fill_value=0).cumsum())
    race = grid.stack().rename("Orders").reset_index()
    race["Month"] = race["Month"].dt.strftime("%b %Y")
    fig = px.bar(race, x="Orders", y="Organization", orientation="h", animation_frame="Month", text="Orders",
                 range_x=[0, grid.values.max() * 1.15], color_discrete_sequence=[ui.ONE_SERIES])
    fig.update_yaxes(categoryorder="total ascending")
    fig.update_traces(textposition="outside", marker_cornerradius=6)
    ui.style(fig, height=440, legend=False)
    fig.update_layout(margin=dict(l=4, r=16, t=10, b=60))
    st.plotly_chart(ui.animate(fig), width="stretch", config={"displayModeBar": False}, key=f"{K}_race")

with c2, st.container(border=True, key="card_mix"):
    theme.card_title("📈 Product mix over time", "Cumulative units ordered per product · press ▶")
    mix = pv.dropna(subset=["Month"]).groupby(["Month", "Product"])["Qty"].sum().unstack(fill_value=0)
    mix = mix.reindex(sorted(mix.index)).cumsum()
    prods = mix.iloc[-1].sort_values(ascending=False).index.tolist() if len(mix) else []
    mix_l = mix.stack().rename("Units").reset_index()
    mix_l["Month"] = mix_l["Month"].dt.strftime("%b %Y")
    palette = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2", "#ec4647"]
    fig = px.bar(mix_l, y="Product", x="Units", orientation="h", animation_frame="Month", color="Product",
                 text="Units", category_orders={"Product": prods},
                 range_x=[0, mix.values.max() * 1.18 if len(mix) else 1], color_discrete_sequence=palette)
    fig.update_traces(textposition="outside", marker_cornerradius=6)
    ui.style(fig, height=440, legend=False)
    fig.update_layout(margin=dict(l=4, r=16, t=10, b=60))
    st.plotly_chart(ui.animate(fig), width="stretch", config={"displayModeBar": False}, key=f"{K}_mix")

# --------------------------------------------------------------------------- lead time + on-time
c3, c4 = st.columns(2)
with c3, st.container(border=True, key="card_lead"):
    theme.card_title("⏱️ Lead time by product", "Average days from initiation to dispatch · click a bar")
    lp = pv.dropna(subset=["Lead Days"]).groupby("Product")["Lead Days"].agg(["mean", "count"]).sort_values("mean")
    fig = go.Figure(go.Bar(x=lp["mean"], y=lp.index, orientation="h", marker_color=ui.ONE_SERIES,
                           marker_cornerradius=6, text=[f"{v:.0f} d  ({c})" for v, c in zip(lp["mean"], lp["count"])],
                           textposition="outside", cliponaxis=False,
                           hovertemplate="<b>%{y}</b>: %{x:.0f} days avg<extra></extra>"))
    fig.update_xaxes(showticklabels=False, showgrid=False)
    ev = st.plotly_chart(ui.style(fig, height=330, legend=False), key=f"{K}_c_lead", **SEL)
    sel = clicked(ev, f"{K}_c_lead", "y")
    if sel:
        want(f"Lead times · {', '.join(sel)}", pv[pv["Product"].isin(sel)].sort_values("Lead Days", ascending=False),
             PROJ_COLS)

with c4, st.container(border=True, key="card_ontime"):
    theme.card_title("🎯 On-time packing trend", "Share of projects packed by their expected date · click a month")
    t = pv[pv["Packing On Time"].notna()].dropna(subset=["Month"]).copy()
    t["ok"] = t["Packing On Time"].astype(bool)
    tr = t.groupby("Month")["ok"].agg(["mean", "count"]).reset_index()
    tr["M"] = tr["Month"].dt.strftime("%Y-%m")
    fig = go.Figure()
    fig.add_scatter(x=tr["M"], y=tr["mean"], mode="lines+markers+text", line=dict(color="#16a34a", width=3,
                    shape="spline"), marker=dict(size=10, color="#16a34a", line=dict(color="#fff", width=2)),
                    fill="tozeroy", fillcolor="rgba(22,163,74,.08)", text=[f"{v:.0%}" for v in tr["mean"]],
                    textposition="top center", customdata=tr["count"],
                    hovertemplate="%{x}: <b>%{y:.0%}</b> on time (%{customdata} projects)<extra></extra>")
    fig.update_xaxes(type="category", tickvals=tr["M"], ticktext=[pd.Timestamp(x + "-01").strftime("%b") for x in tr["M"]])
    fig.update_yaxes(tickformat=".0%", range=[0, 1.15])
    ev = st.plotly_chart(ui.style(fig, height=330, legend=False), key=f"{K}_c_ontime", **SEL)
    sel = clicked(ev, f"{K}_c_ontime")
    if sel:
        want(f"Packing vs expected · {pd.Timestamp(sel[0] + '-01'):%B %Y}",
             t[t["Month"].dt.strftime("%Y-%m").isin(sel)].sort_values("Packing On Time"), PROJ_COLS)

# --------------------------------------------------------------------------- products & applications
c5, c6 = st.columns(2)
with c5, st.container(border=True, key="card_units"):
    theme.card_title("📦 Units by product & type", "Click a bar to list the project lines")
    u = pv.groupby(["Product", "Product Type"], dropna=False)["Qty"].sum().reset_index()
    type_colors = {"Custom": "#257de0", "Smart": "#f47230", "Pro": "#00b894", "Lite": "#f2a600"}
    u["Product Type"] = u["Product Type"].where(u["Product Type"].isin(type_colors), "Other")
    u = u.groupby(["Product", "Product Type"])["Qty"].sum().reset_index()
    order_p = u.groupby("Product")["Qty"].sum().sort_values().index.tolist()
    fig = go.Figure()
    for pt in list(type_colors) + ["Other"]:
        s = u[u["Product Type"] == pt].set_index("Product")["Qty"].reindex(order_p, fill_value=0)
        if s.sum():
            fig.add_bar(y=order_p, x=s, name=pt, orientation="h", marker_color=type_colors.get(pt, ui.MUTED),
                        hovertemplate=f"%{{y}} · {pt}: <b>%{{x}}</b> units<extra></extra>")
    fig.update_layout(barmode="stack", bargap=0.35)
    ev = st.plotly_chart(ui.style(fig, height=340), key=f"{K}_c_units", **SEL)
    sel = clicked(ev, f"{K}_c_units", "y")
    if sel:
        want(f"Project lines · {', '.join(sel)}", pv[pv["Product"].isin(sel)], PROJ_COLS)

with c6, st.container(border=True, key="card_app"):
    theme.card_title("🏭 Where devices go (application)", "Units by application · click a bar")
    ap = pv.groupby(pv["Application"].fillna("Not set"))["Qty"].sum().sort_values().tail(12)
    fig = go.Figure(go.Bar(x=ap.values, y=ap.index, orientation="h", marker_color="#00b894", marker_cornerradius=6,
                           text=ap.values.astype(int), textposition="outside", cliponaxis=False,
                           hovertemplate="<b>%{y}</b>: %{x} units<extra></extra>"))
    fig.update_xaxes(showticklabels=False, showgrid=False)
    ev = st.plotly_chart(ui.style(fig, height=340, legend=False), key=f"{K}_c_app", **SEL)
    sel = clicked(ev, f"{K}_c_app", "y")
    if sel:
        want(f"Application · {', '.join(sel)}", pv[pv["Application"].fillna("Not set").isin(sel)], PROJ_COLS)

# --------------------------------------------------------------------------- O&M parts
c7, c8 = st.columns(2)
with c7, st.container(border=True, key="card_parts"):
    theme.card_title("🔧 Most-sent O&M parts", "How often each component appears in O&M orders · click a part")
    parts = (ov["Components"].dropna().str.split(r"\s*,\s*").explode().str.strip()
             .str.replace(r"(?i)^mppt.*", "MPPT", regex=True).str.replace(r"(?i)^psu.*", "PSU", regex=True))
    parts = parts[parts != ""]
    pc = parts.str.upper().map(lambda s: s.replace("CABLE", "Cable")).value_counts().head(15).sort_values()
    fig = go.Figure(go.Bar(x=pc.values, y=pc.index, orientation="h", marker_color="#f47230", marker_cornerradius=6,
                           text=pc.values, textposition="outside", cliponaxis=False,
                           hovertemplate="<b>%{y}</b> in %{x} O&M orders<extra></extra>"))
    fig.update_xaxes(showticklabels=False, showgrid=False)
    ev = st.plotly_chart(ui.style(fig, height=430, legend=False), key=f"{K}_c_parts", **SEL)
    sel = clicked(ev, f"{K}_c_parts", "y")
    if sel:
        pat = "|".join(s.split()[0] for s in sel)
        want(f"O&M orders with {', '.join(sel)}",
             ov[ov["Components"].fillna("").str.contains(pat, case=False, regex=True)], OM_COLS)

with c8, st.container(border=True, key="card_omtype"):
    theme.card_title("💳 O&M type × payment", "Click a bar segment to list those orders")
    ot = ov.groupby(["Type", "Paid"]).size().unstack(fill_value=0)
    ot = ot.loc[ot.sum(axis=1).sort_values().index]
    fig = go.Figure()
    for p in [c for c in ["Paid", "Unpaid", "Not set"] if c in ot.columns]:
        fig.add_bar(y=ot.index, x=ot[p], name=p, orientation="h", marker_color=ui.PAYMENT_COLORS.get(p, ui.MUTED),
                    text=[str(v) if v else "" for v in ot[p]], textposition="inside", insidetextanchor="middle",
                    textfont=dict(color="#fff"), hovertemplate=f"<b>%{{y}}</b> · {p}: %{{x}}<extra></extra>")
    fig.update_layout(barmode="stack", bargap=0.35)
    fig.update_xaxes(showticklabels=False, showgrid=False)
    ev = st.plotly_chart(ui.style(fig, height=430), key=f"{K}_c_omtype", **SEL)
    try:
        pts = ev.selection.points
    except Exception:
        pts = []
    sig = tuple((p.get("y"), p.get("curve_number")) for p in pts)
    if pts and st.session_state.get("_sel_omtype") != sig:
        p0 = pts[0]
        paid_names = [c for c in ["Paid", "Unpaid", "Not set"] if c in ot.columns]
        pay_name = paid_names[p0.get("curve_number", 0)] if p0.get("curve_number", 0) < len(paid_names) else None
        rows = ov[ov["Type"] == p0.get("y")]
        if pay_name:
            rows = rows[rows["Paid"] == pay_name]
        want(f"O&M · {p0.get('y')} · {pay_name or ''}", rows, OM_COLS)
    st.session_state["_sel_omtype"] = sig

# --------------------------------------------------------------------------- customer leaderboard
with st.container(border=True, key="card_customers"):
    theme.card_title("👥 Customer leaderboard", "Every customer at a glance · search, filter, click a row for all "
                                                "their orders")
    g = orders.groupby("Organization")
    lb = pd.DataFrame({
        "Orders": g["ID"].nunique(),
        "Projects": g.apply(lambda x: (x["Type"] == "Project").sum(), include_groups=False),
        "O&M": g.apply(lambda x: (x["Type"] == "O&M").sum(), include_groups=False),
        "Units": g["Qty"].sum().astype(int),
        "Open": g.apply(lambda x: (~x["Status"].isin(["Delivered", "Cancel"])).sum(), include_groups=False),
        "First order": g["Initiated"].min(),
        "Last order": g["Initiated"].max(),
        "Location": g["Location"].agg(lambda s: s.dropna().iloc[0] if s.notna().any() else ""),
        "POC": g["POC"].agg(lambda s: s.dropna().iloc[0] if s.notna().any() else ""),
    }).sort_values("Orders", ascending=False).reset_index()
    _, row = explorer(lb, f"{K}_lb", height=420, selectable=True, file_name="customers.csv", column_config={
        "Orders": st.column_config.ProgressColumn(format="%d", min_value=0, max_value=int(lb["Orders"].max())),
    })
    if row is not None:
        if st.session_state.get("_ins_row") != row["Organization"] and to_open is None:
            st.session_state["_ins_row"] = row["Organization"]
            want(f"All orders · {row['Organization']}",
                 orders[orders["Organization"] == row["Organization"]].sort_values("Initiated", ascending=False),
                 ["Type", "ID", "Items", "Qty", "Status", "Initiated", "Dispatched", "AWB", "Logistics Payment",
                  "PO Number", "POC"])
    else:
        st.session_state["_ins_row"] = None

if to_open is not None:
    title, df_, kw = to_open
    drill(title, df_, **kw)
