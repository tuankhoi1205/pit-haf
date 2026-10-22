"""Backtesting engine and baseline quantitative strategies."""

from pit_haf.backtest.engine import (
    BacktestResult,
    run_backtest_with_signals,
)
from pit_haf.backtest.strategies import (
    run_all_baselines,
    strategy_buy_and_hold,
    strategy_ma_crossover,
    strategy_mean_reversion,
    strategy_momentum,
)

__all__ = [
    "BacktestResult",
    "run_all_baselines",
    "run_backtest_with_signals",
    "strategy_buy_and_hold",
    "strategy_ma_crossover",
    "strategy_mean_reversion",
    "strategy_momentum",
]
