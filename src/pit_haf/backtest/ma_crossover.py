"""Long/cash moving-average crossover with next-session execution."""

from dataclasses import dataclass
from math import isfinite, sqrt

import numpy as np
import pandas as pd

from pit_haf.data.point_in_time import VIETNAM_ZONE, add_daily_bar_availability


@dataclass(frozen=True)
class MovingAverageConfig:
    """Fixed assumptions for one reproducible MA crossover experiment."""

    fast_window: int = 50
    slow_window: int = 100
    trading_fee_rate: float = 0.0015
    sell_tax_rate: float = 0.001
    lot_size: int = 100

    def __post_init__(self) -> None:
        if self.fast_window < 1 or self.slow_window <= self.fast_window:
            raise ValueError("Require 1 <= fast_window < slow_window.")
        if not 0 <= self.trading_fee_rate < 1:
            raise ValueError("trading_fee_rate must be between 0 and 1.")
        if not 0 <= self.sell_tax_rate < 1:
            raise ValueError("sell_tax_rate must be between 0 and 1.")
        if self.lot_size < 1:
            raise ValueError("lot_size must be a positive integer.")


@dataclass(frozen=True)
class MovingAverageBacktestResult:
    total_return: float
    final_value: float
    sharpe: float
    max_drawdown: float
    trade_count: int
    pit_violations: int
    equity_curve: pd.DataFrame
    trades: pd.DataFrame
    config: MovingAverageConfig


def _prepare_prices(prices: pd.DataFrame, config: MovingAverageConfig) -> pd.DataFrame:
    required = {"session_date", "open", "close"}
    if not isinstance(prices, pd.DataFrame):
        raise ValueError("prices must be a DataFrame.")
    missing = required - set(prices.columns)
    if missing:
        raise ValueError(f"prices are missing: {', '.join(sorted(missing))}.")

    frame = prices.copy(deep=True)
    frame["open"] = pd.to_numeric(frame["open"], errors="raise")
    frame["close"] = pd.to_numeric(frame["close"], errors="raise")
    values = frame[["open", "close"]].to_numpy(dtype=float, na_value=np.nan)
    if not np.isfinite(values).all() or (values <= 0).any():
        raise ValueError("Open and close prices must be positive and complete.")
    frame = add_daily_bar_availability(frame)
    frame = frame.sort_values("session_date").reset_index(drop=True)
    if len(frame) <= config.slow_window:
        raise ValueError(
            f"MA {config.fast_window}/{config.slow_window} needs more than "
            f"{config.slow_window} sessions."
        )

    frame["fast_ma"] = frame["close"].rolling(config.fast_window).mean()
    frame["slow_ma"] = frame["close"].rolling(config.slow_window).mean()
    frame["target_invested"] = frame["slow_ma"].notna() & (frame["fast_ma"] > frame["slow_ma"])
    return frame


def run_ma_crossover(
    prices: pd.DataFrame,
    initial_cash: float,
    config: MovingAverageConfig | None = None,
) -> MovingAverageBacktestResult:
    """Run MA signals from close T and execute changes at the next session open."""
    config = config or MovingAverageConfig()
    if not isfinite(initial_cash) or initial_cash <= 0:
        raise ValueError("initial_cash must be a positive finite number.")
    frame = _prepare_prices(prices, config)

    cash = float(initial_cash)
    shares = 0
    pit_violations = 0
    equity_rows: list[dict] = []
    trade_rows: list[dict] = []

    for index, row in frame.iterrows():
        target_invested = bool(frame.iloc[index - 1]["target_invested"]) if index else False
        signal_row = frame.iloc[index - 1] if index else None

        if signal_row is not None:
            execution_session = pd.Timestamp(row["session_date"]).tz_localize(VIETNAM_ZONE)
            signal_available_at = signal_row["available_at"]
            if signal_available_at > execution_session:
                pit_violations += 1
                raise RuntimeError("Signal was not available before its execution session.")

            open_price = float(row["open"])
            if target_invested and shares == 0:
                cost_per_lot = open_price * config.lot_size * (1 + config.trading_fee_rate)
                lots = int(cash // cost_per_lot)
                quantity = lots * config.lot_size
                if quantity:
                    gross = quantity * open_price
                    fee = gross * config.trading_fee_rate
                    cash -= gross + fee
                    shares = quantity
                    trade_rows.append(
                        {
                            "signal_session": signal_row["session_date"],
                            "signal_available_at": signal_available_at,
                            "execution_session": row["session_date"],
                            "action": "BUY",
                            "quantity": quantity,
                            "price": open_price,
                            "fee": fee,
                            "sell_tax": 0.0,
                        }
                    )
            elif not target_invested and shares > 0:
                quantity = shares
                gross = quantity * open_price
                fee = gross * config.trading_fee_rate
                sell_tax = gross * config.sell_tax_rate
                cash += gross - fee - sell_tax
                shares = 0
                trade_rows.append(
                    {
                        "signal_session": signal_row["session_date"],
                        "signal_available_at": signal_available_at,
                        "execution_session": row["session_date"],
                        "action": "SELL",
                        "quantity": quantity,
                        "price": open_price,
                        "fee": fee,
                        "sell_tax": sell_tax,
                    }
                )

        portfolio_value = cash + shares * float(row["close"])
        equity_rows.append(
            {
                "session_date": row["session_date"],
                "portfolio_value": portfolio_value,
                "cash": cash,
                "shares": shares,
                "fast_ma": row["fast_ma"],
                "slow_ma": row["slow_ma"],
                "target_invested": target_invested,
            }
        )

    equity_curve = pd.DataFrame(equity_rows)
    values = equity_curve["portfolio_value"]
    returns = values.pct_change().dropna()
    volatility = float(returns.std(ddof=1)) if len(returns) > 1 else 0.0
    sharpe = float(sqrt(252) * returns.mean() / volatility) if volatility > 0 else 0.0
    max_drawdown = float((values / values.cummax() - 1).min())
    final_value = float(values.iloc[-1])
    trades = pd.DataFrame(
        trade_rows,
        columns=[
            "signal_session",
            "signal_available_at",
            "execution_session",
            "action",
            "quantity",
            "price",
            "fee",
            "sell_tax",
        ],
    )

    return MovingAverageBacktestResult(
        total_return=final_value / initial_cash - 1,
        final_value=final_value,
        sharpe=sharpe,
        max_drawdown=max_drawdown,
        trade_count=len(trades),
        pit_violations=pit_violations,
        equity_curve=equity_curve,
        trades=trades,
        config=config,
    )
