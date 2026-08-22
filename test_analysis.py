"""
Unit tests for the pure pandas functions in analysis.py.

Uses small, hand-built DataFrames (not the generated CSV) so each test
is self-contained and the expected segment/funnel outcome is obvious
from the input.
"""

import pandas as pd
import pytest

from analysis import compute_dau_wau, compute_funnel, compute_kpis, compute_rfm

REFERENCE_DATE = pd.Timestamp("2026-08-22")


def _txns(rows):
    """Build a transactions DataFrame from (agent_id, days_ago, amount) tuples."""
    return pd.DataFrame(
        [
            {
                "agent_id": agent_id,
                "transaction_date": REFERENCE_DATE - pd.Timedelta(days=days_ago),
                "amount": amount,
                "region": "Dhaka",
                "transaction_type": "cash-in",
            }
            for agent_id, days_ago, amount in rows
        ]
    )


def test_compute_rfm_flags_dormant_agent():
    df = _txns([("AGT_DORMANT", 45, 1000)])
    rfm = compute_rfm(df, reference_date=REFERENCE_DATE)
    segment = rfm.loc[rfm["agent_id"] == "AGT_DORMANT", "segment"].iloc[0]
    assert segment == "Dormant"


def test_compute_rfm_flags_at_risk_agent_on_declining_frequency():
    # 2 transactions in the prior 30-60 day window, only 1 in the last 30 days.
    df = _txns(
        [
            ("AGT_AT_RISK", 5, 1000),
            ("AGT_AT_RISK", 40, 1000),
            ("AGT_AT_RISK", 50, 1000),
        ]
    )
    rfm = compute_rfm(df, reference_date=REFERENCE_DATE)
    segment = rfm.loc[rfm["agent_id"] == "AGT_AT_RISK", "segment"].iloc[0]
    assert segment == "At-Risk"


def test_compute_rfm_flags_high_value_active_agent():
    # Frequency flat/growing: 2 in the last 30 days, 1 in the prior window.
    df = _txns(
        [
            ("AGT_ACTIVE", 2, 1000),
            ("AGT_ACTIVE", 10, 1000),
            ("AGT_ACTIVE", 45, 1000),
        ]
    )
    rfm = compute_rfm(df, reference_date=REFERENCE_DATE)
    segment = rfm.loc[rfm["agent_id"] == "AGT_ACTIVE", "segment"].iloc[0]
    assert segment == "High-Value Active"


def test_compute_funnel_counts_repeat_agents_needing_two_txns_same_month():
    df = _txns(
        [
            ("AGT_REPEAT", 2, 1000),
            ("AGT_REPEAT", 5, 1000),  # same month as above -> repeat
            ("AGT_ONE_AND_DONE_1", 3, 1000),  # only transaction -> not repeat
            ("AGT_ONE_AND_DONE_2", 4, 1000),
            ("AGT_ONE_AND_DONE_3", 6, 1000),
        ]
    )
    funnel = compute_funnel(df)
    assert funnel["transacting"] == 4
    assert funnel["repeat"] == 1
    # registered is derived from NEVER_TRANSACTED_RATE, so it must exceed
    # transacting count.
    assert funnel["registered"] > funnel["transacting"]


def test_compute_dau_wau_counts_unique_agents_per_day():
    df = _txns(
        [
            ("AGT_A", 1, 1000),
            ("AGT_B", 1, 1000),  # same day as AGT_A
            ("AGT_A", 2, 1000),  # different day
        ]
    )
    daily, weekly = compute_dau_wau(df)
    day1 = REFERENCE_DATE - pd.Timedelta(days=1)
    dau_day1 = daily.loc[daily["date"] == day1, "dau"].iloc[0]
    assert dau_day1 == 2


def test_compute_kpis_matches_rfm_segment_counts():
    df = _txns(
        [
            ("AGT_DORMANT", 45, 1000),
            ("AGT_ACTIVE", 2, 2000),
        ]
    )
    rfm = compute_rfm(df, reference_date=REFERENCE_DATE)
    kpis = compute_kpis(df, rfm)
    assert kpis["total_agents"] == 2
    assert kpis["active_agents"] == 1
    assert kpis["churn_rate"] == pytest.approx(50.0)
    assert kpis["total_value"] == pytest.approx(3000.0)
