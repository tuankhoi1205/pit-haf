"""Quantitative baseline strategies for PiT-HAF.

Implements standard benchmark strategies as recommended by Look-Ahead-Bench & MASTER:
1. Buy & Hold (Stock)
2. Benchmark Buy & Hold (VNINDEX)
3. Moving Average Crossover (MA 20/50)
4. Momentum 3M (60 trading days)
5. Mean Reversion 3M (60 trading days)
"""

from __future__ import annotations

import pandas as pd

from pit_haf.backtest.engine import BacktestResult, run_backtest_with_signals


def strategy_buy_and_hold(
    df: pd.DataFrame,
    *,
    initial_cash: float = 100_000_000.0,
    fee_rate: float = 0.0015,
) -> BacktestResult:
    """Buy on the first available session and hold through the entire period."""
    signals = pd.Series(1.0, index=df.index)
    symbol = str(df.attrs.get("symbol", "ASSET"))
    return run_backtest_with_signals(
        df,
        signals,
        initial_cash=initial_cash,
        fee_rate=fee_rate,
        strategy_name=f"Buy & Hold ({symbol})",
    )


def strategy_ma_crossover(
    df: pd.DataFrame,
    *,
    short_window: int = 20,
    long_window: int = 50,
    initial_cash: float = 100_000_000.0,
    fee_rate: float = 0.0015,
) -> BacktestResult:
    """Moving Average Crossover: Long when short MA > long MA, Cash otherwise."""
    if len(df) < long_window:
        signals = pd.Series(0.0, index=df.index)
    else:
        close = df["close"].astype(float)
        short_ma = close.rolling(window=short_window).mean()
        long_ma = close.rolling(window=long_window).mean()
        signals = (short_ma > long_ma).astype(float)

    return run_backtest_with_signals(
        df,
        signals,
        initial_cash=initial_cash,
        fee_rate=fee_rate,
        strategy_name=f"MA Crossover ({short_window}/{long_window})",
    )


def strategy_momentum(
    df: pd.DataFrame,
    *,
    lookback: int = 60,  # ~3 months of trading sessions
    initial_cash: float = 100_000_000.0,
    fee_rate: float = 0.0015,
) -> BacktestResult:
    """Momentum 3M: Long if asset return over lookback days > 0, Cash otherwise."""
    if len(df) <= lookback:
        signals = pd.Series(0.0, index=df.index)
    else:
        close = df["close"].astype(float)
        momentum = (close / close.shift(lookback)) - 1.0
        signals = (momentum > 0.0).astype(float)

    return run_backtest_with_signals(
        df,
        signals,
        initial_cash=initial_cash,
        fee_rate=fee_rate,
        strategy_name=f"Momentum ({lookback}D)",
    )


def strategy_mean_reversion(
    df: pd.DataFrame,
    *,
    window: int = 60,
    num_std: float = 1.5,
    initial_cash: float = 100_000_000.0,
    fee_rate: float = 0.0015,
) -> BacktestResult:
    """Mean Reversion 3M (Bollinger Bands): Long when price drops below lower band, exit at mean."""
    signals = pd.Series(0.0, index=df.index)
    if len(df) > window:
        close = df["close"].astype(float)
        rolling_mean = close.rolling(window=window).mean()
        rolling_std = close.rolling(window=window).std()
        lower_band = rolling_mean - (num_std * rolling_std)

        in_position = False
        sig_list = []
        for c, lb, rm in zip(close, lower_band, rolling_mean, strict=False):
            if pd.isna(lb) or pd.isna(rm):
                sig_list.append(0.0)
                continue
            if not in_position and c < lb:
                in_position = True
            elif in_position and c >= rm:
                in_position = False
            sig_list.append(1.0 if in_position else 0.0)
        signals = pd.Series(sig_list, index=df.index)

    return run_backtest_with_signals(
        df,
        signals,
        initial_cash=initial_cash,
        fee_rate=fee_rate,
        strategy_name=f"Mean Reversion ({window}D)",
    )


def run_all_baselines(
    stock_df: pd.DataFrame,
    benchmark_df: pd.DataFrame | None = None,
    *,
    initial_cash: float = 100_000_000.0,
    fee_rate: float = 0.0015,
) -> dict[str, BacktestResult]:
    """Execute all quantitative baselines on the provided data."""
    results: dict[str, BacktestResult] = {}

    # 1. Stock Buy & Hold
    results["buy_and_hold"] = strategy_buy_and_hold(
        stock_df, initial_cash=initial_cash, fee_rate=fee_rate
    )

    # 2. Benchmark VNINDEX Buy & Hold (if available)
    if benchmark_df is not None and not benchmark_df.empty:
        results["vnindex_benchmark"] = strategy_buy_and_hold(
            benchmark_df, initial_cash=initial_cash, fee_rate=0.0
        )
        results["vnindex_benchmark"].strategy_name = "VNINDEX Benchmark"

    # 3. MA Crossover
    results["ma_crossover"] = strategy_ma_crossover(
        stock_df, short_window=20, long_window=50, initial_cash=initial_cash, fee_rate=fee_rate
    )

    # 4. Momentum 3M
    results["momentum"] = strategy_momentum(
        stock_df, lookback=60, initial_cash=initial_cash, fee_rate=fee_rate
    )

    # 5. Mean Reversion 3M
    results["mean_reversion"] = strategy_mean_reversion(
        stock_df, window=60, num_std=1.5, initial_cash=initial_cash, fee_rate=fee_rate
    )

    return results
