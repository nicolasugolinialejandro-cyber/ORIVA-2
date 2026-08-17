# Crisis Tail-Risk & Volatility Shield

**IE New York College · Python for Finance · Final Project (Group ___)**

**Deployed app:** `<PASTE YOUR STREAMLIT COMMUNITY CLOUD URL HERE BEFORE SUBMITTING>`

## Who this is for, and the decision it answers

**Investor:** a high-net-worth individual holding a $1M+ liquid growth
portfolio, worried about a sudden market crash but reluctant to give up
meaningful equity upside just to hedge against it.

**Decision:** given a tracking-error budget (how far they're willing to let
the portfolio drift from pure equities in normal markets), what mix of
**SPY / TLT / GLD / DBMF** minimizes maximum historical drawdown, and how
would that mix actually have performed through real market stress events?

The app lets the investor set that tracking-error tolerance on a slider and
toggle which protection assets are eligible, and returns a specific
allocation plus its backtested performance versus an equal-weight mix and a
100%-equity benchmark.

## Data provenance

| | |
|---|---|
| Provider | Yahoo Finance, via the `yfinance` Python library |
| Instruments | SPY (S&P 500), TLT (20+Y Treasuries), GLD (Gold), DBMF (iMGP DBi Managed Futures Strategy ETF) |
| Field | Daily adjusted close (`auto_adjust=True`) |
| Date range | 2019-05-07 (DBMF inception) through the current date, pulled live at runtime |
| Retrieval | Automatic — the app fetches fresh data on load (cached 12h in-app) |

DBMF is the youngest fund in the universe (launched May 2019), which sets
the floor on how far back the shared backtest history goes. This is
discussed as a known limitation below and inside the app's "Data &
Limitations" tab.

## Method

1. **Pipeline:** pull daily prices for all 4 tickers, forward-fill isolated
   single-day gaps (exchange holiday misalignment), and hard-fail with a
   clear error if any ticker is missing more than 2% of expected rows
   rather than silently proceeding on bad data.
2. **Portfolio construction:** a constrained optimizer (`scipy.optimize`,
   SLSQP) finds long-only weights across the selected assets that minimize
   full-period **maximum drawdown**, subject to weights summing to 1 and
   annualized **tracking error vs. a 100%-SPY portfolio** staying under the
   user's slider value.
3. **Comparison:** the optimized portfolio is benchmarked against an
   equal-weight portfolio (required by the assignment) and a 100%-SPY
   portfolio (the natural reference point for "how much protection did we
   actually buy, and what did it cost").
4. **Stress testing:** in addition to full-period drawdown, the app reports
   drawdown realized specifically within three historical stress windows —
   the Feb–Mar 2020 COVID crash, the 2022 rate-hike bear market, and the
   March 2023 regional-banking mini-crisis — for each portfolio.

## Meaningful interaction

- **Tracking-error slider (1%–15%):** directly re-solves the optimization;
  a tighter budget forces more equity weight and less protection.
- **Protection-asset toggles (TLT / GLD / DBMF on/off):** re-runs the
  optimization over whatever subset is selected, showing how much each
  individual asset actually contributes to drawdown protection.

## Independent verification

`verify_calculations.py` is a standalone script (not imported by the app)
that:

1. Recomputes max drawdown with a hand-written day-by-day loop — a
   completely separate code path from the vectorized `cummax`-based
   calculation in `engine.py` — and confirms the two agree to within
   1e-9 on a real optimized portfolio.
2. Tests one meaningful edge case: a 100%-SPY-weighted portfolio must
   reproduce SPY's own standalone max drawdown exactly. This is the kind
   of bug (e.g. a weighting or sign error) that could easily produce a
   plausible-looking wrong number at a 50/50 blend but shows up
   immediately at this edge case.

Run it yourself with:

```bash
python verify_calculations.py
```

## Known limitations (see also the in-app "Data & Limitations" tab)

- **No 2008 Global Financial Crisis test.** DBMF didn't exist in 2008, so
  the backtest cannot include it. We chose not to substitute a proxy
  managed-futures index, since that would mean the app is no longer
  analyzing DBMF's real, provenanced return stream. This is a genuine gap,
  not a design choice we're papering over.
- **Small sample of stress events (3).** The drawdown-minimizing weights
  are fit to a limited set of historical episodes and carry real
  overfitting risk — there is no guarantee the same mix minimizes drawdown
  in the *next* crisis.
- **No transaction costs, taxes, or rebalancing frictions** are modeled.
- **Long-only, static weights** — no shorting, no time-varying allocation.

## Setup & running locally

```bash
python -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate
pip install -r requirements.txt
streamlit run app.py
```

Requires outbound internet access to Yahoo Finance (`yfinance`). If you're
behind a restrictive firewall/proxy, the data pull will fail with a clear
error message rather than crashing silently.

## Deploying to Streamlit Community Cloud

1. Push this folder to a public (or Community-Cloud-connected private) GitHub repo.
2. Go to [share.streamlit.io](https://share.streamlit.io), sign in, and click "New app."
3. Point it at this repo, branch `main`, main file `app.py`.
4. Deploy, wait for the build to finish, and paste the resulting URL at the
   top of this README **and** in the presentation PDF before submitting.

## Repository contents

```
app.py                   Streamlit UI
engine.py                Data loading, portfolio math, optimizer (no Streamlit imports)
verify_calculations.py   Standalone independent verification script
requirements.txt         Dependencies
README.md                This file
AI_USE_DISCLOSURE.md     Required AI-use disclosure
```
