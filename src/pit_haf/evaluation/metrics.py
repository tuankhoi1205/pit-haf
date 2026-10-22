"""Financial evaluation metrics for trading strategies and quantitative baselines.

Includes standard risk-adjusted return measures: Sharpe, Sortino, Max Drawdown, Calmar.
Designed for 252 annual trading days.
"""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

TRADING_DAYS_PER_YEAR = 252


def calculate_performance_metrics(
    equity_curve: pd.Series,
    *,
    risk_free_rate: float = 0.04,
) -> dict[str, float]:
    """Calculate comprehensive performance and risk metrics from an equity curve series.

    Args:
        equity_curve: Series of portfolio equity values over time (sorted by date).
        risk_free_rate: Annualized risk-free rate (default 4.0% in Vietnam).

    Returns:
        Dictionary of calculated financial performance metrics.
    """
    if len(equity_curve) < 2:
        return {
            "total_return": 0.0,
            "annualized_return": 0.0,
            "annualized_volatility": 0.0,
            "sharpe_ratio": 0.0,
            "sortino_ratio": 0.0,
            "max_drawdown": 0.0,
            "calmar_ratio": 0.0,
        }

    initial_val = float(equity_curve.iloc[0])
    final_val = float(equity_curve.iloc[-1])
    n_days = len(equity_curve)

    # Total and Annualized Return (CAGR)
    total_return = (final_val / initial_val) - 1.0
    if n_days > 1:
        years = n_days / TRADING_DAYS_PER_YEAR
        annualized_return = (final_val / initial_val) ** (1.0 / max(years, 1e-4)) - 1.0
    else:
        annualized_return = 0.0

    # Daily returns
    daily_returns = equity_curve.pct_change().dropna()

    if daily_returns.empty or daily_returns.std() == 0:
        annualized_vol = 0.0
        sharpe = 0.0
        sortino = 0.0
    else:
        daily_rf = (1.0 + risk_free_rate) ** (1.0 / TRADING_DAYS_PER_YEAR) - 1.0
        excess_daily = daily_returns - daily_rf
        daily_vol = float(daily_returns.std())
        annualized_vol = daily_vol * np.sqrt(TRADING_DAYS_PER_YEAR)

        # Sharpe ratio
        sharpe = (
            float(excess_daily.mean()) / daily_vol * np.sqrt(TRADING_DAYS_PER_YEAR)
            if daily_vol > 0
            else 0.0
        )

        # Downside deviation for Sortino
        downside = daily_returns[daily_returns < daily_rf] - daily_rf
        downside_std = float(downside.std()) if len(downside) > 1 else 0.0
        sortino = (
            float(excess_daily.mean()) / downside_std * np.sqrt(TRADING_DAYS_PER_YEAR)
            if downside_std > 0
            else 0.0
        )

    # Maximum Drawdown
    running_max = equity_curve.cummax()
    drawdowns = (equity_curve - running_max) / running_max
    max_drawdown = float(drawdowns.min())  # negative or 0

    # Calmar ratio: CAGR / abs(MDD)
    calmar = (
        annualized_return / abs(max_drawdown)
        if abs(max_drawdown) > 1e-6
        else 0.0
    )

    return {
        "total_return": round(total_return, 4),
        "annualized_return": round(annualized_return, 4),
        "annualized_volatility": round(annualized_vol, 4),
        "sharpe_ratio": round(sharpe, 4),
        "sortino_ratio": round(sortino, 4),
        "max_drawdown": round(max_drawdown, 4),
        "calmar_ratio": round(calmar, 4),
    }


def format_metrics_summary(metrics: dict[str, Any]) -> str:
    """Format metrics dictionary into a readable summary string."""
    return (
        f"Lợi suất tổng: {metrics.get('total_return', 0):+.2%} | "
        f"Lợi suất năm (CAGR): {metrics.get('annualized_return', 0):+.2%} | "
        f"Biến động năm: {metrics.get('annualized_volatility', 0):.2%} | "
        f"Sharpe: {metrics.get('sharpe_ratio', 0):.2f} | "
        f"Sortino: {metrics.get('sortino_ratio', 0):.2f} | "
        f"Max Drawdown: {metrics.get('max_drawdown', 0):.2%}"
    )
