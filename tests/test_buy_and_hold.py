import pandas as pd
import pytest

from pit_haf.evaluation.buy_and_hold import compare_buy_and_hold


def prices(dates, closes):
    return pd.DataFrame({"session_date": pd.to_datetime(dates), "close": closes})


def test_comparison_aligns_common_sessions_and_calculates_alpha():
    stock = prices(["2024-01-02", "2024-01-03", "2024-01-04"], [100, 110, 120])
    benchmark = prices(["2024-01-01", "2024-01-02", "2024-01-04"], [90, 200, 220])

    result = compare_buy_and_hold(stock, benchmark, 100_000_000)

    assert result.sessions == 2
    assert result.stock_return == pytest.approx(0.20)
    assert result.benchmark_return == pytest.approx(0.10)
    assert result.alpha == pytest.approx(0.10)
    assert result.final_value == pytest.approx(120_000_000)
    assert result.performance.iloc[0].to_dict() == {"Cổ phiếu": 100.0, "VNINDEX": 100.0}


@pytest.mark.parametrize("initial_cash", [0, -1, float("inf"), float("nan")])
def test_initial_cash_must_be_positive_and_finite(initial_cash):
    frame = prices(["2024-01-02", "2024-01-03"], [100, 101])
    with pytest.raises(ValueError, match="initial_cash"):
        compare_buy_and_hold(frame, frame, initial_cash)


def test_at_least_two_common_sessions_are_required():
    stock = prices(["2024-01-02", "2024-01-03"], [100, 101])
    benchmark = prices(["2024-01-03", "2024-01-04"], [200, 201])
    with pytest.raises(ValueError, match="two common sessions"):
        compare_buy_and_hold(stock, benchmark, 100_000_000)


def test_duplicate_sessions_are_rejected():
    stock = prices(["2024-01-02", "2024-01-02"], [100, 101])
    benchmark = prices(["2024-01-02", "2024-01-03"], [200, 201])
    with pytest.raises(ValueError, match="duplicate sessions"):
        compare_buy_and_hold(stock, benchmark, 100_000_000)


def test_nonpositive_close_is_rejected():
    stock = prices(["2024-01-02", "2024-01-03"], [100, 0])
    benchmark = prices(["2024-01-02", "2024-01-03"], [200, 201])
    with pytest.raises(ValueError, match="positive and complete"):
        compare_buy_and_hold(stock, benchmark, 100_000_000)
