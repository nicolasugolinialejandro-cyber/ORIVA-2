# AI-Use Disclosure

**Group:** ___ (fill in) | **Members:** ___ (fill in)

## Tools used

- **Claude** (Anthropic), used in an agentic coding session (Cowork), for:
  - Drafting the initial project structure (`engine.py`, `app.py`,
    `verify_calculations.py`), including the drawdown-minimization
    optimizer, the Streamlit UI, and the independent verification script.
  - Researching DBMF's (iMGP DBi Managed Futures Strategy ETF) inception
    date via web search to correctly bound the backtest period, rather
    than guessing it.
  - Running smoke tests against synthetic price data to catch logic bugs
    (weights not summing to 1, drawdown sign errors, etc.) before the team
    tested against live data.

*(Fill in any other tools — e.g. ChatGPT for debugging a specific
Streamlit deployment error, GitHub Copilot for autocomplete — that any
team member used, with what each was used for.)*

## How the work was verified

- **Independent recomputation:** `verify_calculations.py` recomputes
  portfolio max drawdown using a hand-written day-by-day loop, completely
  separate from the vectorized calculation used in the app, and checks
  the two agree to within 1e-9.
- **Edge-case test:** a 100%-SPY-weighted portfolio is checked to exactly
  reproduce SPY's own standalone max drawdown — a case where a weighting
  or sign bug would be obvious even if it looked fine on a blended
  portfolio.
- **Manual spot-check:** *(team to fill in — e.g. "we independently
  pulled SPY's max drawdown for the 2022 window from a source like
  portfoliovisualizer.com or stockanalysis.com and confirmed it matched
  the app's reported figure to within rounding.")*
- **Team review:** every member read through `engine.py` line by line and
  can explain the optimizer's objective function and constraints.
  *(Confirm this is actually true before submitting — you will be asked
  about it in the Q&A.)*

## Known limitations

- The AI-drafted optimizer objective (minimize full-period max drawdown
  subject to a tracking-error ceiling) is one reasonable method among
  several; the team chose it for interpretability, not because it was
  proven optimal.
- The backtest is limited to 2019-05-07 onward due to DBMF's inception
  date, so the drawdown-minimizing weights are fit to a small number of
  stress episodes (COVID crash, 2022 bear market, 2023 banking
  mini-crisis) and do not include a 2008-style event.
- AI assistance accelerated the initial build, but the team is
  responsible for, and independently verified, the correctness of the
  financial logic — not just that the code runs.
