"""
Crisis Tail-Risk & Volatility Shield
------------------------------------
Streamlit app for the IE NYC Python for Finance final project.

Investor: a high-net-worth individual with a $1M+ liquid growth portfolio
who wants to know how much of that portfolio to shift into crash-protection
assets (Treasuries, Gold, Managed Futures) to limit maximum drawdown in a
severe sell-off, without giving up so much equity exposure that the
portfolio stops behaving like a growth portfolio in normal markets.

Decision the app answers: "Given how much tracking error vs. a pure equity
portfolio I'm willing to tolerate, what's the drawdown-minimizing allocation
across SPY / TLT / GLD / DBMF -- and how would it have performed through
real historical stress events?"
"""

import datetime as dt

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import engine

st.set_page_config(page_title="Crisis Tail-Risk & Volatility Shield", layout="wide")

# ---------------------------------------------------------------------------
# Data loading (cached so we don't re-hit yfinance on every slider move)
# ---------------------------------------------------------------------------

@st.cache_data(ttl=60 * 60 * 12, show_spinner="Pulling market data (SPY, TLT, GLD, DBMF)...")
def get_prices():
    return engine.load_prices()


st.title("Crisis Tail-Risk & Volatility Shield")
st.caption(
    "For a $1M+ liquid growth-portfolio investor deciding how much crash "
    "protection to hold, and what it costs them in equity-like upside."
)

try:
    prices = get_prices()
except RuntimeError as e:
    st.error(f"Data load failed: {e}")
    st.stop()

returns = engine.daily_returns(prices)
retrieval_date = dt.date.today().isoformat()

# ---------------------------------------------------------------------------
# Sidebar controls
# ---------------------------------------------------------------------------

st.sidebar.header("Investor controls")

max_te = st.sidebar.slider(
    "Max tracking error vs. 100% equity (SPY), annualized",
    min_value=1.0,
    max_value=15.0,
    value=6.0,
    step=0.5,
    help=(
        "How far the protected portfolio is allowed to drift from a pure "
        "SPY portfolio in normal markets. A tighter limit forces the "
        "optimizer to keep more weight in equities, which leaves less room "
        "for crash protection."
    ),
) / 100.0

st.sidebar.markdown("**Include in the protection sleeve:**")
include_tlt = st.sidebar.checkbox("Treasuries (TLT)", value=True)
include_gld = st.sidebar.checkbox("Gold (GLD)", value=True)
include_dbmf = st.sidebar.checkbox("Managed Futures (DBMF)", value=True)

selected = ["SPY"]
if include_tlt:
    selected.append("TLT")
if include_gld:
    selected.append("GLD")
if include_dbmf:
    selected.append("DBMF")

if len(selected) < 2:
    st.sidebar.warning("Select at least one protection asset alongside SPY.")
    st.stop()

sub_returns = returns[selected]

# ---------------------------------------------------------------------------
# Run the optimizer (respects which protection assets are toggled on)
# ---------------------------------------------------------------------------

bounds_by_ticker = {t: (0.0, 1.0) for t in selected}
opt_weights_raw = engine.optimize_min_drawdown(sub_returns, max_tracking_error=max_te)
solver_warning = opt_weights_raw.pop("_solver_warning", None)
opt_weights = {t: opt_weights_raw[t] for t in selected}

eq_weights = engine.equal_weight(selected)
spy_only_weights = {t: (1.0 if t == "SPY" else 0.0) for t in selected}

portfolios = {
    "Optimized (drawdown-min)": opt_weights,
    "Equal-Weight": eq_weights,
    "100% SPY (benchmark)": spy_only_weights,
}

if solver_warning:
    st.warning(
        f"Optimizer could not fully satisfy the tracking-error constraint "
        f"({solver_warning}); falling back to equal weight for the "
        f"'Optimized' line. Try loosening the tracking-error slider."
    )

# ---------------------------------------------------------------------------
# Compute metrics for each portfolio
# ---------------------------------------------------------------------------

metric_rows = []
port_return_series = {}
for name, w in portfolios.items():
    pr = engine.portfolio_returns(sub_returns, w)
    port_return_series[name] = pr
    metric_rows.append(
        {
            "Portfolio": name,
            "Max Drawdown": engine.max_drawdown(pr),
            "Ann. Return": engine.annualized_return(pr),
            "Ann. Volatility": engine.annualized_vol(pr),
            "Sharpe": engine.sharpe_ratio(pr),
            "Tracking Error vs SPY": engine.tracking_error(pr, sub_returns["SPY"]),
        }
    )
metrics_df = pd.DataFrame(metric_rows).set_index("Portfolio")

# ---------------------------------------------------------------------------
# KPI tiles for the optimized portfolio
# ---------------------------------------------------------------------------

opt_row = metrics_df.loc["Optimized (drawdown-min)"]
eq_row = metrics_df.loc["Equal-Weight"]

col1, col2, col3, col4 = st.columns(4)
col1.metric(
    "Max Drawdown (optimized)",
    f"{opt_row['Max Drawdown']:.1%}",
    delta=f"{(opt_row['Max Drawdown'] - eq_row['Max Drawdown']):.1%} vs equal-weight",
    delta_color="inverse",
)
col2.metric("Annualized Return", f"{opt_row['Ann. Return']:.1%}")
col3.metric("Annualized Volatility", f"{opt_row['Ann. Volatility']:.1%}")
col4.metric("Tracking Error vs SPY", f"{opt_row['Tracking Error vs SPY']:.1%}")

st.markdown("### Recommended allocation")
alloc_cols = st.columns(len(selected))
for i, t in enumerate(selected):
    alloc_cols[i].metric(engine.ASSET_LABELS[t], f"{opt_weights[t]:.1%}")

# ---------------------------------------------------------------------------
# Narrative recommendation (rule-based, not an LLM -- deterministic and
# defensible in Q&A)
# ---------------------------------------------------------------------------

dd_improvement = eq_row["Max Drawdown"] - opt_row["Max Drawdown"]
return_give_up = eq_row["Ann. Return"] - opt_row["Ann. Return"]

st.markdown(
    f"""
> **Recommendation.** At a {max_te:.1%} tracking-error tolerance, the optimizer
> allocates **{opt_weights.get('SPY', 0):.0%} to equities (SPY)** and the rest to
> the protection sleeve. Historically this would have cut the portfolio's
> worst drawdown to **{opt_row['Max Drawdown']:.1%}**, versus
> **{eq_row['Max Drawdown']:.1%}** for an equal-weight mix and
> **{metrics_df.loc['100% SPY (benchmark)', 'Max Drawdown']:.1%}** for pure equities --
> a **{abs(dd_improvement):.1%}** improvement over equal-weight, at a cost of
> roughly **{abs(return_give_up):.1%}** of annualized return.
"""
)

# ---------------------------------------------------------------------------
# Charts
# ---------------------------------------------------------------------------

tab1, tab2, tab3, tab4 = st.tabs(
    ["Growth & Drawdown", "Stress-Test Detail", "Correlation", "Data & Limitations"]
)

with tab1:
    growth_fig = go.Figure()
    for name, pr in port_return_series.items():
        curve = engine.cumulative_value(pr)
        growth_fig.add_trace(go.Scatter(x=curve.index, y=curve.values, mode="lines", name=name))
    growth_fig.update_layout(
        title="Growth of $1 (log scale)",
        yaxis_type="log",
        height=420,
        legend=dict(orientation="h", yanchor="bottom", y=1.02),
    )
    st.plotly_chart(growth_fig, use_container_width=True)

    dd_fig = go.Figure()
    for name, pr in port_return_series.items():
        dd = engine.drawdown_series(pr)
        dd_fig.add_trace(go.Scatter(x=dd.index, y=dd.values, mode="lines", name=name, fill="tozeroy"))
    for label, (start, end) in engine.STRESS_PERIODS.items():
        dd_fig.add_vrect(x0=start, x1=end, fillcolor="gray", opacity=0.15, line_width=0)
    dd_fig.update_layout(
        title="Underwater chart (drawdown from prior peak) -- shaded bands are stress windows",
        yaxis_tickformat=".0%",
        height=420,
    )
    st.plotly_chart(dd_fig, use_container_width=True)

with tab2:
    st.markdown("Max drawdown realized **within each historical stress window**, by portfolio:")
    stress_rows = []
    for name, w in portfolios.items():
        dd_by_period = engine.stress_period_drawdowns(sub_returns, w)
        dd_by_period["Portfolio"] = name
        stress_rows.append(dd_by_period)
    stress_df = pd.DataFrame(stress_rows).set_index("Portfolio")
    st.dataframe(stress_df.style.format("{:.1%}"), use_container_width=True)

    st.markdown("Full-period summary metrics:")
    fmt = {
        "Max Drawdown": "{:.1%}",
        "Ann. Return": "{:.1%}",
        "Ann. Volatility": "{:.1%}",
        "Sharpe": "{:.2f}",
        "Tracking Error vs SPY": "{:.1%}",
    }
    st.dataframe(metrics_df.style.format(fmt), use_container_width=True)

with tab3:
    corr = sub_returns.corr()
    heat_fig = go.Figure(
        data=go.Heatmap(
            z=corr.values,
            x=[engine.ASSET_LABELS[t] for t in corr.columns],
            y=[engine.ASSET_LABELS[t] for t in corr.index],
            zmin=-1,
            zmax=1,
            colorscale="RdBu",
            reversescale=True,
            text=corr.round(2).values,
            texttemplate="%{text}",
        )
    )
    heat_fig.update_layout(title="Daily-return correlation matrix", height=420)
    st.plotly_chart(heat_fig, use_container_width=True)
    st.caption(
        "Diversification only helps if correlations stay low in a crisis. "
        "Check the Stress-Test Detail tab to see whether that held up."
    )

with tab4:
    st.markdown("#### Data provenance")
    st.markdown(
        f"""
- **Source:** Yahoo Finance via the `yfinance` Python library
- **Instruments:** {', '.join(f'{t} ({engine.ASSET_LABELS[t]})' for t in selected)}
- **Field:** daily adjusted close (`auto_adjust=True`)
- **Date range used:** {prices.index.min().date()} to {prices.index.max().date()}
- **Retrieval date:** {retrieval_date}
- **Why this start date:** DBMF (the managed-futures ETF) launched 2019-05-07;
  that's the earliest date all four instruments have overlapping history.
"""
    )
    st.markdown("#### Known limitations")
    st.markdown(
        """
- **No 2008-style stress test.** DBMF didn't exist during the 2008 Global
  Financial Crisis, so this backtest cannot show how the protection sleeve
  would have performed in that specific crisis. We chose not to substitute
  a proxy managed-futures index for DBMF's real fund data, since that would
  break the "real data with provenance" requirement -- but it means the
  drawdown-minimization result is fit to only 3 stress episodes since 2019,
  which is a small sample and a real overfitting risk.
- **No transaction costs, taxes, or rebalancing frequency** are modeled;
  the optimizer assumes frictionless daily rebalancing to target weights.
- **Past stress events are not a guarantee of future ones.** Managed
  futures strategies in particular can behave very differently in a crisis
  their trend-following models weren't trained to recognize.
- **Long-only, static weights.** The optimizer does not allow shorting or
  time-varying allocations, which a real tail-risk hedging program might use.
"""
    )
