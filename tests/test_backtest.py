"""Unit tests for backtest engine and quantitative strategies."""

import numpy as np
import pandas as pd
import pytest

from pit_haf.backtest.engine import run_backtest_with_signals
from pit_haf.backtest.strategies import (
    run_all_baselines,
    strategy_buy_and_hold,
    strategy_ma_crossover,
    strategy_mean_reversion,
    strategy_momentum,
)


@pytest.fixture
def price_history():
    """Simulated 100-day price history."""
    dates = pd.date_range("2024-01-01", periods=100, freq="B")
    # Sine wave price movement with drift
    x = np.linspace(0, 4 * np.pi, 100)
    prices = 100_000.0 + (np.sin(x) * 10_000.0) + (np.arange(100) * 100.0)

    frame = pd.DataFrame({
        "session_date": dates,
        "open": prices * 0.99,
        "high": prices * 1.01,
        "low": prices * 0.98,
        "close": prices,
        "volume": np.full(100, 1_000_000),
    })
    frame.attrs = {"symbol": "FPT", "price_unit": "VND"}
    return frame


def test_signal_shift_prevents_lookahead(price_history):
    """Signal on day t must only apply position to return on day t+1."""
    signals = pd.Series(0.0, index=price_history.index)
    # Signal triggers on day 5
    signals.iloc[5] = 1.0
    signals.iloc[6:] = 0.0

    res = run_backtest_with_signals(price_history, signals, initial_cash=100_000)
    # Position on day 5 must be 0 (since signal was formed at day 5 close)
    assert res.positions.iloc[5] == 0.0
    # Position on day 6 must be 1 (takes effect next day)
    assert res.positions.iloc[6] == 1.0
    # Position on day 7 must be 0
    assert res.positions.iloc[7] == 0.0


def test_buy_and_hold_execution(price_history):
    res = strategy_buy_and_hold(price_history, initial_cash=100_000_000)
    assert res.strategy_name == "Buy & Hold (FPT)"
    assert res.metrics["trades_count"] == 1
    assert "total_return" in res.metrics
    assert "max_drawdown" in res.metrics


def test_individual_strategies(price_history):
    ma_res = strategy_ma_crossover(price_history, short_window=5, long_window=10)
    assert "MA Crossover" in ma_res.strategy_name

    mom_res = strategy_momentum(price_history, lookback=20)
    assert "Momentum" in mom_res.strategy_name

    mr_res = strategy_mean_reversion(price_history, window=20)
    assert "Mean Reversion" in mr_res.strategy_name


def test_all_baselines_run(price_history):
    benchmark = price_history.copy()
    benchmark.attrs["symbol"] = "VNINDEX"

    results = run_all_baselines(price_history, benchmark, initial_cash=100_000_000)

    expected_keys = {"buy_and_hold", "vnindex_benchmark", "ma_crossover", "momentum", "mean_reversion"}
    assert expected_keys.issubset(results.keys())

    for key, res in results.items():
        assert len(res.equity_curve) == len(price_history)
        assert res.metrics["final_equity"] > 0
