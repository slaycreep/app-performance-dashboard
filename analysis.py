"""
Pandas analysis functions for the agent performance dashboard.

All functions take the raw transactions DataFrame (as loaded by
load_data) and return a derived DataFrame/dict. Nothing here talks to
Streamlit directly, so it can be unit tested or reused outside app.py.
"""

import numpy as np
import pandas as pd

# Registered agents are not present in the transactions data (an agent
# that never transacts leaves no rows). We approximate the roster size
# from the transacting population: ~15% of registered agents are
# assumed to have never made a single transaction. This is a stated
# assumption for the funnel chart, not something derived from data.
NEVER_TRANSACTED_RATE = 0.15


def load_data(path: str = "agent_transactions.csv") -> pd.DataFrame:
    df = pd.read_csv(path, parse_dates=["transaction_date"])
    df["is_active"] = df["is_active"].astype(bool)
    return df


def compute_dau_wau(df: pd.DataFrame) -> pd.DataFrame:
    """Daily and weekly active-agent counts (unique agents transacting per period)."""
    daily = (
        df.groupby(df["transaction_date"].dt.date)["agent_id"]
        .nunique()
        .rename("dau")
        .reset_index()
        .rename(columns={"transaction_date": "date"})
    )
    daily["date"] = pd.to_datetime(daily["date"])

    weekly = (
        df.groupby(pd.Grouper(key="transaction_date", freq="W"))["agent_id"]
        .nunique()
        .rename("wau")
        .reset_index()
        .rename(columns={"transaction_date": "week"})
    )
    return daily, weekly


def compute_transaction_trends(
    df: pd.DataFrame,
    freq: str = "W",
    by: str | None = None,
) -> pd.DataFrame:
    """
    Transaction volume (count) and value (sum of amount) over time.
    Optionally grouped by an extra column ('region' or 'transaction_type').
    """
    group_cols = [pd.Grouper(key="transaction_date", freq=freq)]
    if by:
        group_cols.append(by)

    trends = (
        df.groupby(group_cols)
        .agg(volume=("amount", "count"), value=("amount", "sum"))
        .reset_index()
        .rename(columns={"transaction_date": "period"})
    )
    return trends


def compute_rfm(df: pd.DataFrame, reference_date: pd.Timestamp | None = None) -> pd.DataFrame:
    """
    Recency / Frequency / Monetary segmentation.

    Segments:
      - Dormant: no transaction in the last 30 days (matches the
        generated "churned" cohort).
      - At-Risk: transacted within the last 30 days, but transaction
        frequency in the last 30 days is lower than in the prior
        30-60 day window (declining engagement).
      - High-Value Active: transacted within the last 30 days and
        frequency is flat or growing.
    """
    if reference_date is None:
        reference_date = df["transaction_date"].max()

    last_30_start = reference_date - pd.Timedelta(days=30)
    prev_30_start = reference_date - pd.Timedelta(days=60)

    rfm = (
        df.groupby("agent_id")
        .agg(
            last_transaction=("transaction_date", "max"),
            frequency=("transaction_date", "count"),
            monetary=("amount", "sum"),
            region=("region", "first"),
        )
        .reset_index()
    )
    rfm["recency_days"] = (reference_date - rfm["last_transaction"]).dt.days

    last_30_counts = (
        df[df["transaction_date"] > last_30_start]
        .groupby("agent_id")
        .size()
        .rename("freq_last_30")
    )
    prev_30_counts = (
        df[(df["transaction_date"] > prev_30_start) & (df["transaction_date"] <= last_30_start)]
        .groupby("agent_id")
        .size()
        .rename("freq_prev_30")
    )
    rfm = rfm.join(last_30_counts, on="agent_id").join(prev_30_counts, on="agent_id")
    rfm["freq_last_30"] = rfm["freq_last_30"].fillna(0)
    rfm["freq_prev_30"] = rfm["freq_prev_30"].fillna(0)

    def classify(row):
        if row["recency_days"] > 30:
            return "Dormant"
        if row["freq_last_30"] < row["freq_prev_30"]:
            return "At-Risk"
        return "High-Value Active"

    rfm["segment"] = rfm.apply(classify, axis=1)
    return rfm


def compute_funnel(df: pd.DataFrame) -> dict:
    """
    registered -> transacting -> repeat (2+ transactions in any calendar month).
    """
    transacting_agents = df["agent_id"].nunique()
    registered_agents = int(round(transacting_agents / (1 - NEVER_TRANSACTED_RATE)))

    monthly_counts = (
        df.groupby(["agent_id", df["transaction_date"].dt.to_period("M")])
        .size()
        .rename("txns_in_month")
        .reset_index()
    )
    repeat_agents = monthly_counts[monthly_counts["txns_in_month"] >= 2]["agent_id"].nunique()

    return {
        "registered": registered_agents,
        "transacting": transacting_agents,
        "repeat": repeat_agents,
    }


def compute_kpis(df: pd.DataFrame, rfm: pd.DataFrame) -> dict:
    total_agents = rfm["agent_id"].nunique()
    active_agents = (rfm["segment"] != "Dormant").sum()
    churn_rate = (rfm["segment"] == "Dormant").mean() * 100
    total_value = df["amount"].sum()
    return {
        "active_agents": int(active_agents),
        "total_agents": int(total_agents),
        "total_value": float(total_value),
        "churn_rate": float(churn_rate),
    }
