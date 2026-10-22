"""Unit tests for FastAPI REST API endpoints."""

from unittest.mock import patch

from pit_haf.api.server import (
    AblationRequest,
    BacktestRequest,
    DecisionRequest,
    generate_fallback_ohlcv,
    get_agent_decision,
    get_market_prices,
    health,
    run_ablation,
    run_backtests,
)


def test_api_health():
    res = health()
    assert res["status"] == "healthy"
    assert "version" in res
    assert res["service"] == "PiT-HAF Backend API"


@patch("pit_haf.api.server.fetch_stock_data")
def test_api_market_prices(mock_fetch):
    mock_fetch.return_value = generate_fallback_ohlcv("FPT", "2024-01-01", "2024-01-15")
    res = get_market_prices(symbol="FPT", start_date="2024-01-01", end_date="2024-01-15")
    assert res["symbol"] == "FPT"
    assert "data" in res
    assert len(res["data"]) > 0
    assert "sma_20" in res["data"][0]


@patch("pit_haf.api.server.fetch_stock_data")
def test_api_agent_decision(mock_fetch):
    mock_fetch.return_value = generate_fallback_ohlcv("FPT", "2024-01-01", "2024-03-31")
    req = DecisionRequest(
        symbol="FPT",
        as_of_time="2024-03-31T15:00:00+07:00",
        start_date="2024-01-01",
    )
    res = get_agent_decision(req)
    assert res["symbol"] == "FPT"
    assert res["final_action"] in ("BUY", "HOLD", "SELL")
    assert "rationale" in res
    assert len(res["memos"]) == 2


@patch("pit_haf.api.server.fetch_stock_data")
def test_api_backtest_run(mock_fetch):
    mock_fetch.return_value = generate_fallback_ohlcv("FPT", "2024-01-01", "2024-03-31")
    req = BacktestRequest(
        symbol="FPT",
        start_date="2024-01-01",
        end_date="2024-03-31",
        initial_cash=100_000_000,
        fee_rate=0.0015,
        compare_vnindex=False,
    )
    res = run_backtests(req)
    assert "strategies" in res
    assert "buy_and_hold" in res["strategies"]
    assert "equity" in res["strategies"]["buy_and_hold"]


@patch("pit_haf.api.server.fetch_stock_data")
def test_api_ablation_run(mock_fetch):
    mock_fetch.return_value = generate_fallback_ohlcv("FPT", "2024-01-01", "2024-03-31")
    req = AblationRequest(
        symbol="FPT",
        start_date="2024-01-01",
        end_date="2024-03-31",
        initial_cash=100_000_000,
        fee_rate=0.0015,
    )
    res = run_ablation(req)
    assert "results" in res
    assert len(res["results"]) == 3
