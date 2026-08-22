# Agent Performance Dashboard

![Dashboard screenshot](assets/dashboard-screenshot.png)

An analytics dashboard for a mobile financial services (MFS) agent
network, the kind of agent banking network where field agents process
cash-in, cash-out, bill-pay, and
mobile-recharge transactions on behalf of end customers. This project
generates a synthetic transaction dataset for such a network and turns
it into a Streamlit dashboard covering activity, retention (RFM
segmentation), and a funnel-driven re-engagement business case.

## Problem

A network of field agents is only valuable while it's actively
transacting. A churned agent stops generating transaction fee revenue
and can strand customers in a region with poor service coverage, but
raw transaction logs don't make that visible on their own. What's
missing is a lightweight, repeatable way to answer:

- How many agents are actively transacting, and is that number trending
  up or down?
- Which agents are showing early warning signs of disengagement (before
  they go fully dormant)?
- Where should a re-engagement campaign focus, and what's the revenue
  case for running one?

## Glossary

Terms used throughout this README and the dashboard, for anyone new to
agent banking or the analytics concepts involved:

- **MFS (mobile financial services)**: banking-like services (deposits,
  withdrawals, payments, transfers) delivered through mobile money
  accounts rather than a traditional bank branch.
- **Agent**: a person or shop (often an existing small retailer) that
  acts as a human ATM/teller for an MFS network, handling cash
  transactions on behalf of customers in exchange for a commission.
- **Cash-in**: a customer hands an agent physical cash, which the agent
  deposits into the customer's mobile account.
- **Cash-out**: the reverse; the customer withdraws money from their
  mobile account as physical cash from the agent.
- **Bill-pay**: a customer pays a utility or service bill through the
  agent using their mobile account.
- **Mobile-recharge**: a customer tops up prepaid mobile phone credit
  through the agent.
- **Churn**: when an agent (or customer) stops transacting altogether,
  typically inferred after a period of complete inactivity.
- **DAU / WAU (daily/weekly active agents)**: the count of unique agents
  who processed at least one transaction on a given day, or within a
  given week; a standard measure of how much of the network is actually
  in use.
- **RFM segmentation**: a way of grouping agents by behavior using
  Recency (how long since their last transaction) and Frequency (how
  often they transact). This project uses it to sort agents into:
  - **High-Value Active**: transacting regularly and recently.
  - **At-Risk**: still transacting recently, but noticeably less often
    than before, a warning sign ahead of full churn.
  - **Dormant**: no transaction in a defined recent window (30 days
    here), effectively churned.
- **Funnel**: a sequence of stages a population moves through, with a
  measured drop-off at each step. Here it's Registered → Transacting →
  Repeat, showing what fraction of agents ever process a transaction,
  and of those, how many come back to transact again.
- **Re-engagement campaign**: an outreach effort (e.g., SMS, a small
  cash incentive) aimed at getting an At-Risk or Dormant agent
  transacting again.
- **BDT**: Bangladeshi Taka, the currency unit used for the synthetic
  transaction amounts in this dataset.
- **Seasonality**: predictable, recurring patterns in transaction
  volume, such as a weekly dip on weekends or a spike during a
  month-long festival period.

## Approach

1. **`generate_data.py`**: synthesizes ~1,900 transaction records across
   150 agents over a rolling 6-month window, with:
   - a mix of high/medium/low activity agents, plus a churned cohort that
     stops transacting in the final 30–90 days,
   - weekly seasonality (a Friday/Saturday weekend dip),
   - a month-long seasonal ("festival") demand spike,
   - a payday bump in cash-out volume around month-start/month-end,
   - realistic BDT amount ranges per transaction type.
2. **`analysis.py`**: pure pandas functions, decoupled from the UI:
   - `compute_dau_wau`: daily/weekly active agent counts.
   - `compute_transaction_trends`: volume & value over time, sliceable
     by region or transaction type.
   - `compute_rfm`: segments every agent into **High-Value Active**,
     **At-Risk**, or **Dormant** using Recency (days since last
     transaction), and a Frequency comparison between the trailing
     30-day window and the prior 30-day window (a real decline in
     activity, not just a raw threshold).
   - `compute_funnel`: Registered → Transacting → Repeat (2+
     transactions in any calendar month), a standard activation funnel.
3. **`app.py`**: a Streamlit dashboard (Plotly charts) that surfaces all
   of the above with a region filter, and ends with an interactive
   business case calculator for a re-engagement campaign.

### A note on the "Registered" funnel stage

The transaction data only contains agents who transacted at least once;
an agent that signed up and never transacted leaves no rows. The funnel's
"Registered" count is therefore an explicit, documented assumption
(`NEVER_TRANSACTED_RATE = 0.15` in `analysis.py`): roughly 15% of a
registered agent roster never completes a first transaction, in line with
typical activation drop-off in agent banking onboarding. This is flagged
in-app rather than hidden.

## Findings

With the default synthetic dataset:

- Roughly **40% of agents are Dormant** (no transaction in the last 30
  days), meaningfully higher than a healthy network, driven by the
  built-in churned cohort and a long tail of low-activity agents.
- **~18% of agents sit in the At-Risk segment**, still transacting
  within the last 30 days, but at a lower frequency than their prior
  30-day baseline. This is the highest-leverage group: they haven't
  churned yet, so a lighter-touch intervention (SMS nudge, small
  cash-back incentive) is more likely to work than trying to win back an
  already-dormant agent.
- The funnel shows meaningful drop-off from Transacting to Repeat
  (2+ transactions/month): a chunk of agents transact once and don't
  return within the same month, which is a strong candidate for a
  first-30-days onboarding nudge rather than a long-term retention fix.
- Transaction volume shows a clear weekend dip and a festival-period
  spike, which matters for staffing support/ops coverage and for timing
  campaign sends (avoid competing with a natural high-volume period).

*(Exact numbers shift slightly run-to-run if you regenerate the data
without a fixed seed; `generate_data.py` currently uses a fixed
`np.random.default_rng(42)` seed for reproducibility.)*

## Recommendation

1. **Prioritize the At-Risk segment for a re-engagement campaign**, not
   Dormant agents, since they're cheaper to win back because they haven't
   fully disengaged. The dashboard's business case section makes this
   quantifiable: pick an assumed reactivation rate and see the estimated
   incremental monthly/annual transaction value.
2. **Target onboarding, not just retention.** The Transacting → Repeat
   funnel drop-off suggests a first-transaction-to-second-transaction
   nudge (e.g., a small incentive for a second transaction within 14
   days) could convert one-and-done agents into repeat agents before
   they ever become At-Risk.
3. **Instrument recency/frequency decline as an early-warning signal**,
   not just a lagging churn flag. The At-Risk logic here (30-day vs.
   prior-30-day frequency comparison) is deliberately simple and could
   run as a weekly scheduled job flagging agents for proactive outreach.

## Running it

```bash
pip install -r requirements.txt
python generate_data.py   # writes agent_transactions.csv (~2,000 rows)
streamlit run app.py
```

## Testing

`analysis.py` is pure pandas with no Streamlit dependency, so it's
covered by a small pytest suite that checks the RFM segmentation logic,
the funnel counts, and the DAU/WAU aggregation against hand-built
inputs with a known expected outcome.

```bash
pip install -r requirements-dev.txt
pytest
```

## Project structure

```
app-performance-dashboard/
├── generate_data.py         # synthetic data generator
├── analysis.py               # pandas analysis functions (DAU/WAU, trends, RFM, funnel)
├── test_analysis.py          # pytest suite for analysis.py
├── app.py                    # Streamlit dashboard
├── requirements.txt
├── requirements-dev.txt      # adds pytest
├── agent_transactions.csv    # generated dataset (~2,000 rows)
├── assets/
│   └── dashboard-screenshot.png
└── README.md
```

## Stack

`pandas` · `numpy` · `streamlit` · `plotly`
