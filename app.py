import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from analysis import (
    compute_funnel,
    compute_kpis,
    compute_rfm,
    compute_transaction_trends,
    load_data,
)

st.set_page_config(
    page_title="App Performance Dashboard",
    page_icon="\U0001F4CA",
    layout="wide",
)

SEGMENT_COLORS = {
    "High-Value Active": "#2E7D32",
    "At-Risk": "#F9A825",
    "Dormant": "#C62828",
}


@st.cache_data
def get_data():
    df = load_data("agent_transactions.csv")
    rfm = compute_rfm(df)
    return df, rfm


df, rfm = get_data()

st.title("Agent Performance Dashboard")
st.caption(
    "Mobile financial services (MFS) agent transaction analytics — "
    "activity, retention, and re-engagement opportunity."
)

# ---- Sidebar filters -------------------------------------------------
st.sidebar.header("Filters")
regions = sorted(df["region"].unique())
selected_regions = st.sidebar.multiselect("Region", regions, default=regions)

filtered_df = df[df["region"].isin(selected_regions)]
filtered_rfm = rfm[rfm["region"].isin(selected_regions)]

# ---- KPI row -----------------------------------------------------------
kpis = compute_kpis(filtered_df, filtered_rfm)
col1, col2, col3 = st.columns(3)
col1.metric("Active Agents", f"{kpis['active_agents']:,} / {kpis['total_agents']:,}")
col2.metric("Total Transaction Value", f"৳{kpis['total_value']:,.0f}")
col3.metric("Churn Rate (Dormant)", f"{kpis['churn_rate']:.1f}%")

st.divider()

# ---- Transaction volume trend ------------------------------------------
st.subheader("Transaction Volume Over Time")
freq_label = st.radio("Granularity", ["Weekly", "Daily"], horizontal=True, index=0)
freq = "W" if freq_label == "Weekly" else "D"

trend = compute_transaction_trends(filtered_df, freq=freq, by="region")
fig_trend = px.line(
    trend,
    x="period",
    y="volume",
    color="region",
    markers=True,
    labels={"period": "Date", "volume": "Transactions", "region": "Region"},
)
fig_trend.update_layout(legend_title_text="Region", hovermode="x unified")
st.plotly_chart(fig_trend, use_container_width=True)

# ---- RFM segment bar chart + funnel side by side ------------------------
left, right = st.columns(2)

with left:
    st.subheader("Agents by RFM Segment")
    segment_counts = (
        filtered_rfm["segment"].value_counts().reindex(SEGMENT_COLORS.keys()).fillna(0).reset_index()
    )
    segment_counts.columns = ["segment", "count"]
    fig_seg = px.bar(
        segment_counts,
        x="segment",
        y="count",
        color="segment",
        color_discrete_map=SEGMENT_COLORS,
        text="count",
    )
    fig_seg.update_layout(showlegend=False, xaxis_title="", yaxis_title="Agents")
    st.plotly_chart(fig_seg, use_container_width=True)

with right:
    st.subheader("Agent Funnel")
    funnel = compute_funnel(filtered_df)
    fig_funnel = go.Figure(
        go.Funnel(
            y=["Registered", "Transacting", "Repeat (2+/month)"],
            x=[funnel["registered"], funnel["transacting"], funnel["repeat"]],
            textinfo="value+percent initial",
            marker={"color": ["#90A4AE", "#42A5F5", "#1565C0"]},
        )
    )
    fig_funnel.update_layout(margin=dict(l=10, r=10, t=10, b=10))
    st.plotly_chart(fig_funnel, use_container_width=True)
    st.caption(
        "ℹ️ *Registered* is estimated: transactions data only captures "
        f"agents who transacted at least once, so registered count assumes "
        f"~15% of the roster never transacted."
    )

st.divider()

# ---- Business case section ----------------------------------------------
st.markdown("## Business Case: Re-engagement Campaign")

at_risk = filtered_rfm[filtered_rfm["segment"] == "At-Risk"]
n_at_risk = len(at_risk)

active_agents_df = filtered_rfm[filtered_rfm["segment"] == "High-Value Active"]
if len(active_agents_df) > 0:
    avg_monthly_value_per_agent = active_agents_df["monetary"].mean() / 6  # ~6-month window
else:
    avg_monthly_value_per_agent = 0.0

reactivation_pct = st.slider(
    "Assumed reactivation rate for At-Risk agents (%)",
    min_value=5,
    max_value=100,
    value=25,
    step=5,
)

n_reactivated = round(n_at_risk * reactivation_pct / 100)
estimated_monthly_impact = n_reactivated * avg_monthly_value_per_agent
estimated_annual_impact = estimated_monthly_impact * 12

st.markdown(
    f"""
There are currently **{n_at_risk} agents** in the **At-Risk** segment
(agents who transacted in the last 30 days, but whose activity is
declining relative to the prior 30-day window) within the selected
region filter.

If a targeted re-engagement campaign (SMS nudges, cash-back incentives,
or a check-in call from a field officer) reactivates **{reactivation_pct}%**
of At-Risk agents back to a "High-Value Active" transaction pattern
(avg. ৳{avg_monthly_value_per_agent:,.0f}/agent/month, based on current
High-Value Active agents), the estimated impact is:

- **{n_reactivated} agents** reactivated
- **৳{estimated_monthly_impact:,.0f}** in incremental monthly transaction value
- **৳{estimated_annual_impact:,.0f}** in estimated incremental annual transaction value
"""
)

st.caption(
    "Estimates are directional, based on synthetic data — intended to "
    "demonstrate how agent segmentation ties to a quantifiable business case."
)
