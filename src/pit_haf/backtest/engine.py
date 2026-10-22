"""Point-in-Time Backtesting Engine for Vietnamese equity strategies.

Strictly enforces signal shifting (position_t = signal_{t-1}) and transaction fees
to prevent intra-bar look-ahead bias and realistic return modeling.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import pandas as pd

from pit_haf.evaluation.metrics import calculate_performance_metrics


@dataclass
class BacktestResult:
    """Container holding backtest time-series and summary metrics."""

    strategy_name: str
    symbol: str
    equity_curve: pd.Series
    daily_returns: pd.Series
    positions: pd.Series
    trades_count: int
    metrics: dict[str, Any]

    def to_dataframe(self) -> pd.DataFrame:
        """Export backtest time-series to a single DataFrame."""
        return pd.DataFrame({
            "session_date": self.equity_curve.index,
            "equity": self.equity_curve.values,
            "daily_return": self.daily_returns.values,
            "position": self.positions.values,
        })


def run_backtest_with_signals(
    df: pd.DataFrame,
    signals: pd.Series,
    *,
    initial_cash: float = 100_000_000.0,
    fee_rate: float = 0.0015,
    risk_free_rate: float = 0.04,
    strategy_name: str = "Custom",
) -> BacktestResult:
    """Execute a backtest given price data and binary target signals (1 = Long, 0 = Cash).

    Temporal Invariant:
    A signal decided using data up to session t is executed on session t+1.
    Therefore: position[t] = signal[t-1].
    """
    if "close" not in df.columns or "session_date" not in df.columns:
        raise ValueError("DataFrame must contain 'session_date' and 'close' columns.")

    if len(df) != len(signals):
        raise ValueError("Length of signals series must match DataFrame length.")

    symbol = str(df.attrs.get("symbol", "ASSET"))
    dates = pd.to_datetime(df["session_date"])
    close = df["close"].astype(float)

    # Asset raw daily returns: r_t = (close_t / close_{t-1}) - 1
    asset_returns = close.pct_change().fillna(0.0)

    # Shift signals: signal generated at close t takes effect on session t+1
    # This prevents intra-day look-ahead bias.
    positions = signals.shift(1).fillna(0.0).astype(float)

    # Transaction fees: deducted whenever position changes
    # |pos_t - pos_{t-1}| * fee_rate
    position_changes = positions.diff().abs().fillna(positions.iloc[0])
    fees = position_changes * fee_rate

    # Strategy net daily returns = (position * asset_return) - transaction_fees
    net_daily_returns = (positions * asset_returns) - fees

    # Compute compound equity curve
    equity_curve = initial_cash * (1.0 + net_daily_returns).cumprod()
    equity_curve.index = dates

    trades_count = int((position_changes > 0).sum())

    metrics = calculate_performance_metrics(equity_curve, risk_free_rate=risk_free_rate)
    metrics["trades_count"] = trades_count
    metrics["initial_cash"] = initial_cash
    metrics["final_equity"] = float(equity_curve.iloc[-1]) if not equity_curve.empty else initial_cash

    return BacktestResult(
        strategy_name=strategy_name,
        symbol=symbol,
        equity_curve=equity_curve,
        daily_returns=net_daily_returns,
        positions=positions,
        trades_count=trades_count,
        metrics=metrics,
    )
