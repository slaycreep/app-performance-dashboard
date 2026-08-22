"""
Generates a synthetic dataset of mobile financial services (MFS) agent
transactions and writes it to agent_transactions.csv.

Simulates ~150 agents transacting over a rolling 6-month window with:
  - a mix of high / medium / low activity agents
  - a churned segment that stops transacting in the final 30-90 days
  - a "declining" trend applied to a slice of agents (feeds the At-Risk
    RFM segment computed later in analysis.py)
  - weekly seasonality (Fri/Sat weekend dip, Bangladesh-style)
  - a monthly "festival" seasonality bump
  - a payday bump around month-start / month-end for cash-out

Run: python generate_data.py
"""

import numpy as np
import pandas as pd

RNG = np.random.default_rng(42)

NUM_AGENTS = 150
REGIONS = ["Dhaka", "Chattogram", "Khulna", "Rajshahi", "Sylhet"]
TRANSACTION_TYPES = ["cash-in", "cash-out", "bill-pay", "mobile-recharge"]
TXN_TYPE_PROBS = [0.35, 0.35, 0.15, 0.15]

END_DATE = pd.Timestamp("2026-08-22")
START_DATE = END_DATE - pd.Timedelta(days=182)  # ~6 months
ALL_DAYS = pd.date_range(START_DATE, END_DATE, freq="D")

# One month in the window gets a seasonal ("festival") demand bump.
FESTIVAL_START = START_DATE + pd.Timedelta(days=95)
FESTIVAL_END = FESTIVAL_START + pd.Timedelta(days=15)

AMOUNT_PARAMS = {
    # type: (low, high, lognormal mean/sigma on the *underlying* scale)
    "cash-in": (500, 20000, 8.2, 0.6),
    "cash-out": (500, 20000, 8.1, 0.6),
    "bill-pay": (200, 5000, 6.8, 0.55),
    "mobile-recharge": (20, 1000, 4.8, 0.5),
}


def sample_amount(txn_type: str) -> float:
    lo, hi, mu, sigma = AMOUNT_PARAMS[txn_type]
    val = RNG.lognormal(mean=mu, sigma=sigma)
    val = np.clip(val, lo, hi)
    return round(val / 5) * 5


def day_weights(trend: str, agent_days: pd.DatetimeIndex) -> np.ndarray:
    """Base per-day sampling weight before global seasonality is applied."""
    n = len(agent_days)
    idx = np.arange(n)
    if trend == "declining":
        # Skewed toward the earlier part of the agent's active window.
        w = np.linspace(1.6, 0.4, n)
    elif trend == "growing":
        # New-ish agent ramping up activity toward the present.
        w = np.linspace(0.4, 1.6, n)
    else:
        w = np.ones(n)
    return w


def build_global_seasonality(days: pd.DatetimeIndex, txn_type: str) -> np.ndarray:
    weights = np.ones(len(days), dtype=float)
    dow = days.dayofweek.to_numpy()  # Mon=0 ... Sun=6
    # Bangladesh weekend: Friday(4) / Saturday(5) dip.
    weights[(dow == 4) | (dow == 5)] *= 0.5

    is_festival = (days >= FESTIVAL_START) & (days <= FESTIVAL_END)
    weights[is_festival] *= 1.5

    if txn_type == "cash-out":
        dom = days.day.to_numpy()
        payday = (dom <= 3) | (dom >= 28)
        weights[payday] *= 1.3

    return weights


def assign_segment() -> str:
    return RNG.choice(
        ["high", "medium", "low", "churned"],
        p=[0.20, 0.40, 0.25, 0.15],
    )


def assign_trend(segment: str) -> str:
    if segment == "churned":
        return "churned"
    return RNG.choice(["stable", "declining", "growing"], p=[0.55, 0.30, 0.15])


def n_transactions_for(segment: str) -> int:
    if segment == "high":
        return int(RNG.integers(20, 36))
    if segment == "medium":
        return int(RNG.integers(8, 19))
    if segment == "low":
        return int(RNG.integers(2, 7))
    return int(RNG.integers(2, 11))  # churned


def active_window_for(trend: str):
    """Returns (start, end) date bounds an agent is allowed to transact in."""
    if trend == "churned":
        # Stops transacting somewhere between 30 and 90 days before END_DATE.
        cutoff = END_DATE - pd.Timedelta(days=int(RNG.integers(30, 91)))
        return START_DATE, cutoff
    return START_DATE, END_DATE


def generate_agent_transactions(agent_id: str, region: str) -> list[dict]:
    segment = assign_segment()
    trend = assign_trend(segment)
    n_txn = n_transactions_for(segment)
    win_start, win_end = active_window_for(trend)

    agent_days = pd.date_range(win_start, win_end, freq="D")
    if len(agent_days) == 0:
        return []

    base_w = day_weights(trend, agent_days)

    rows = []
    for _ in range(n_txn):
        txn_type = RNG.choice(TRANSACTION_TYPES, p=TXN_TYPE_PROBS)
        season_w = build_global_seasonality(agent_days, txn_type)
        combined = base_w * season_w
        combined = combined / combined.sum()
        txn_date = RNG.choice(agent_days, p=combined)

        is_active = trend != "churned"
        rows.append(
            {
                "agent_id": agent_id,
                "region": region,
                "transaction_type": txn_type,
                "amount": sample_amount(txn_type),
                "transaction_date": pd.Timestamp(txn_date).date().isoformat(),
                "is_active": is_active,
            }
        )
    return rows


def main():
    all_rows = []
    for i in range(1, NUM_AGENTS + 1):
        agent_id = f"AGT{i:04d}"
        region = RNG.choice(REGIONS)
        all_rows.extend(generate_agent_transactions(agent_id, region))

    df = pd.DataFrame(all_rows)
    df = df.sort_values(["transaction_date", "agent_id"]).reset_index(drop=True)

    out_path = "agent_transactions.csv"
    df.to_csv(out_path, index=False)
    print(f"Wrote {len(df)} rows for {df['agent_id'].nunique()} agents to {out_path}")
    print(df.head())


if __name__ == "__main__":
    main()
