"""
engine.py
Core data + analytics layer for the Crisis Tail-Risk & Volatility Shield app.

Kept separate from app.py on purpose: this module has no Streamlit imports,
so it can be unit-tested and re-used by verify_calculations.py (our
independent verification script) without spinning up the UI.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
import yfinance as yf
from scipy.optimize import minimize

# ---------------------------------------------------------------------------
# Universe & data provenance
# ---------------------------------------------------------------------------

TICKERS = ["SPY", "TLT", "GLD", "DBMF"]

ASSET_LABELS = {
    "SPY": "S&P 500 (equities)",
    "TLT": "20+Y Treasuries",
    "GLD": "Gold",
    "DBMF": "Managed Futures (DBi/iMGP)",
}

# DBMF (iMGP DBi Managed Futures Strategy ETF) launched 2019-05-07, so that's
# the earliest date all four tickers have a shared history. Confirmed via
# web search (iM Global Partner / ETF Trends "5 Years Later" coverage), not
# assumed.
DATA_START = "2019-05-07"

# Historical stress windows we can actually test given DBMF's short history.
# We deliberately do NOT try to backfill or simulate a 2008-style window for
# DBMF -- that would mean substituting a proxy index for real fund data,
# which breaks "real data with provenance." Instead this gap is disclosed as
# a known limitation (see README / app limitations section).
STRESS_PERIODS = {
    "COVID Crash (Feb-Mar 2020)": ("2020-02-19", "2020-03-23"),
    "2022 Rate-Hike Bear Market": ("2022-01-03", "2022-10-12"),
    "2023 Banking Mini-Crisis (SVB)": ("2023-03-08", "2023-03-13"),
}


# ---------------------------------------------------------------------------
# Data loading
# ---------------------------------------------------------------------------

def load_prices(start: str = DATA_START, end: str | None = None) -> pd.DataFrame:
    """Download daily adjusted close for the fixed 4-asset universe.

    Raises a RuntimeError with a clear message if yfinance returns nothing,
    so the Streamlit layer can show a friendly error instead of crashing.
    """
    raw = yf.download(TICKERS, start=start, end=end, auto_adjust=True, progress=False)

    if raw is None or raw.empty:
        raise RuntimeError(
            "yfinance returned no data. Check your internet connection or "
            "try again in a few minutes (Yahoo Finance occasionally rate-limits)."
        )

    prices = raw["Close"] if isinstance(raw.columns, pd.MultiIndex) else raw
    prices = prices[TICKERS].dropna(how="all")

    # Forward-fill isolated single-day gaps (holidays misalignment across
    # exchanges); if any ticker is still missing more than 2% of rows after
    # that, surface it rather than silently proceeding.
    prices = prices.ffill()
    missing_frac = prices.isna().mean()
    bad = missing_frac[missing_frac > 0.02]
    if not bad.empty:
        raise RuntimeError(
            f"More than 2% of rows missing for: {', '.join(bad.index)}. "
            "Data quality issue -- investigate before trusting the analysis."
        )

    return prices.dropna()


def daily_returns(prices: pd.DataFrame) -> pd.DataFrame:
    return prices.pct_change().dropna()


# ---------------------------------------------------------------------------
# Portfolio math
# ---------------------------------------------------------------------------

def portfolio_returns(returns: pd.DataFrame, weights: dict[str, float]) -> pd.Series:
    w = pd.Series(weights)[returns.columns]
    return returns.dot(w)


def cumulative_value(ret_series: pd.Series, start_value: float = 1.0) -> pd.Series:
    return start_value * (1 + ret_series).cumprod()


def max_drawdown(ret_series: pd.Series) -> float:
    """Max drawdown as a negative fraction, e.g. -0.23 for a 23% drawdown."""
    curve = cumulative_value(ret_series)
    running_max = curve.cummax()
    drawdown = curve / running_max - 1.0
    return float(drawdown.min())


def drawdown_series(ret_series: pd.Series) -> pd.Series:
    curve = cumulative_value(ret_series)
    running_max = curve.cummax()
    return curve / running_max - 1.0


def annualized_return(ret_series: pd.Series) -> float:
    total_growth = (1 + ret_series).prod()
    years = len(ret_series) / 252.0
    return float(total_growth ** (1 / years) - 1) if years > 0 else float("nan")


def annualized_vol(ret_series: pd.Series) -> float:
    return float(ret_series.std() * np.sqrt(252))


def sharpe_ratio(ret_series: pd.Series, rf_annual: float = 0.0) -> float:
    ann_ret = annualized_return(ret_series)
    ann_vol = annualized_vol(ret_series)
    return float((ann_ret - rf_annual) / ann_vol) if ann_vol > 0 else float("nan")


def tracking_error(ret_series: pd.Series, benchmark_series: pd.Series) -> float:
    """Annualized std dev of (portfolio - benchmark) daily return difference."""
    diff = ret_series.align(benchmark_series, join="inner")
    active = diff[0] - diff[1]
    return float(active.std() * np.sqrt(252))


def stress_period_drawdowns(returns: pd.DataFrame, weights: dict[str, float]) -> dict[str, float]:
    port_ret = portfolio_returns(returns, weights)
    results = {}
    for label, (start, end) in STRESS_PERIODS.items():
        window = port_ret.loc[(port_ret.index >= start) & (port_ret.index <= end)]
        if window.empty:
            results[label] = float("nan")
        else:
            results[label] = max_drawdown(window)
    return results


# ---------------------------------------------------------------------------
# Optimizer: minimize full-period max drawdown subject to a tracking-error
# ceiling versus a 100%-equity (SPY-only) benchmark.
# ---------------------------------------------------------------------------

def optimize_min_drawdown(
    returns: pd.DataFrame,
    max_tracking_error: float,
    bounds: tuple[float, float] = (0.0, 1.0),
) -> dict[str, float]:
    """Solve for long-only weights across TICKERS that minimize historical
    max drawdown, subject to:
      - weights sum to 1
      - each weight within `bounds`
      - annualized tracking error vs. 100% SPY <= max_tracking_error

    Returns a dict of {ticker: weight}.
    """
    cols = list(returns.columns)
    n = len(cols)
    spy_ret = returns["SPY"]
    x0 = np.repeat(1 / n, n)

    def objective_abs(w):
        port_ret = pd.Series(returns.values @ w, index=returns.index)
        return abs(max_drawdown(port_ret))

    def te_constraint(w):
        port_ret = pd.Series(returns.values @ w, index=returns.index)
        te = tracking_error(port_ret, spy_ret)
        return max_tracking_error - te  # must be >= 0

    constraints = [
        {"type": "eq", "fun": lambda w: np.sum(w) - 1.0},
        {"type": "ineq", "fun": te_constraint},
    ]
    bnds = [bounds] * n

    result = minimize(
        objective_abs,
        x0,
        method="SLSQP",
        bounds=bnds,
        constraints=constraints,
        options={"maxiter": 500, "ftol": 1e-9},
    )

    if not result.success:
        # Fall back to equal weight if the solver can't satisfy the
        # constraint (e.g. tracking-error ceiling set too tight) -- better
        # than crashing the app, and the UI surfaces this to the user.
        weights = dict(zip(cols, x0))
        weights["_solver_warning"] = result.message
        return weights

    weights = dict(zip(cols, result.x))
    return weights


def equal_weight(cols: list[str]) -> dict[str, float]:
    n = len(cols)
    return {c: 1 / n for c in cols}
