"""Buy-and-hold comparison on aligned Vietnamese market sessions."""

from dataclasses import dataclass
from math import isfinite

import pandas as pd


@dataclass(frozen=True)
class BuyAndHoldComparison:
    """Result of comparing one stock with a benchmark on common sessions."""

    stock_return: float
    benchmark_return: float
    alpha: float
    final_value: float
    sessions: int
    performance: pd.DataFrame


def _validated_close(prices: pd.DataFrame, label: str) -> pd.DataFrame:
    if not isinstance(prices, pd.DataFrame):
        raise ValueError(f"{label} prices must be a DataFrame.")
    missing = {"session_date", "close"} - set(prices.columns)
    if missing:
        raise ValueError(f"{label} prices are missing: {', '.join(sorted(missing))}.")

    frame = prices[["session_date", "close"]].copy()
    frame["session_date"] = pd.to_datetime(frame["session_date"], errors="raise").dt.normalize()
    frame["close"] = pd.to_numeric(frame["close"], errors="raise")
    if frame["session_date"].duplicated().any():
        raise ValueError(f"{label} prices contain duplicate sessions.")
    if frame["close"].isna().any() or (frame["close"] <= 0).any():
        raise ValueError(f"{label} close prices must be positive and complete.")
    return frame.sort_values("session_date").reset_index(drop=True)


def compare_buy_and_hold(
    stock_prices: pd.DataFrame,
    benchmark_prices: pd.DataFrame,
    initial_cash: float,
) -> BuyAndHoldComparison:
    """Compare total returns using only sessions shared by both price series."""
    if not isfinite(initial_cash) or initial_cash <= 0:
        raise ValueError("initial_cash must be a positive finite number.")

    stock = _validated_close(stock_prices, "Stock").rename(columns={"close": "stock"})
    benchmark = _validated_close(benchmark_prices, "Benchmark").rename(
        columns={"close": "VNINDEX"}
    )
    aligned = stock.merge(benchmark, on="session_date", how="inner", validate="one_to_one")
    if len(aligned) < 2:
        raise ValueError("Stock and benchmark need at least two common sessions.")

    stock_return = float(aligned["stock"].iloc[-1] / aligned["stock"].iloc[0] - 1)
    benchmark_return = float(
        aligned["VNINDEX"].iloc[-1] / aligned["VNINDEX"].iloc[0] - 1
    )
    performance = aligned.set_index("session_date")
    performance = performance / performance.iloc[0] * 100
    performance = performance.rename(columns={"stock": "Cổ phiếu"})

    return BuyAndHoldComparison(
        stock_return=stock_return,
        benchmark_return=benchmark_return,
        alpha=stock_return - benchmark_return,
        final_value=initial_cash * (1 + stock_return),
        sessions=len(aligned),
        performance=performance,
    )
