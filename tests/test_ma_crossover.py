import pandas as pd
import pytest

from pit_haf.backtest.ma_crossover import MovingAverageConfig, run_ma_crossover


def prices(opens, closes):
    return pd.DataFrame(
        {
            "session_date": pd.bdate_range("2024-01-01", periods=len(closes)),
            "open": opens,
            "close": closes,
        }
    )


def test_signal_is_executed_at_next_session_open():
    frame = prices(
        [10, 10, 10, 12, 14, 13, 10],
        [10, 10, 12, 14, 13, 11, 10],
    )
    config = MovingAverageConfig(
        fast_window=2,
        slow_window=3,
        trading_fee_rate=0,
        sell_tax_rate=0,
        lot_size=1,
    )

    result = run_ma_crossover(frame, 1_000, config)

    assert result.trades["action"].tolist() == ["BUY", "SELL"]
    assert result.trades["signal_session"].dt.date.astype(str).tolist() == [
        "2024-01-03",
        "2024-01-08",
    ]
    assert result.trades["execution_session"].dt.date.astype(str).tolist() == [
        "2024-01-04",
        "2024-01-09",
    ]
    assert result.total_return == pytest.approx(-0.166)
    assert result.pit_violations == 0


def test_round_lot_and_costs_are_applied_to_buy():
    frame = prices([10, 10, 10, 12], [10, 10, 12, 14])
    config = MovingAverageConfig(
        fast_window=2,
        slow_window=3,
        trading_fee_rate=0.01,
        sell_tax_rate=0,
        lot_size=100,
    )

    result = run_ma_crossover(frame, 10_000, config)

    trade = result.trades.iloc[0]
    assert trade["quantity"] == 800
    assert trade["fee"] == pytest.approx(96)
    assert result.final_value == pytest.approx(11_504)


def test_price_input_is_not_mutated():
    frame = prices([10, 10, 10, 12], [10, 10, 12, 14])
    original = frame.copy(deep=True)
    config = MovingAverageConfig(fast_window=2, slow_window=3, lot_size=1)

    run_ma_crossover(frame, 10_000, config)

    pd.testing.assert_frame_equal(frame, original)


@pytest.mark.parametrize(
    "kwargs",
    [
        {"fast_window": 0, "slow_window": 3},
        {"fast_window": 3, "slow_window": 3},
        {"fast_window": 4, "slow_window": 3},
        {"trading_fee_rate": -0.1},
        {"sell_tax_rate": 1.0},
        {"lot_size": 0},
    ],
)
def test_invalid_configuration_is_rejected(kwargs):
    with pytest.raises(ValueError):
        MovingAverageConfig(**kwargs)


def test_insufficient_history_is_rejected():
    frame = prices([10, 10, 10], [10, 11, 12])
    config = MovingAverageConfig(fast_window=2, slow_window=3, lot_size=1)
    with pytest.raises(ValueError, match="needs more than"):
        run_ma_crossover(frame, 1_000, config)


def test_nonpositive_price_is_rejected():
    frame = prices([10, 10, 10, 0], [10, 10, 12, 14])
    config = MovingAverageConfig(fast_window=2, slow_window=3, lot_size=1)
    with pytest.raises(ValueError, match="positive and complete"):
        run_ma_crossover(frame, 1_000, config)
