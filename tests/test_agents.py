"""Unit tests for PiT-HAF hierarchical agents."""

from datetime import datetime, timezone

import numpy as np
import pandas as pd

from pit_haf.agents.risk_agent import evaluate_risk_memo
from pit_haf.agents.synthesizer import synthesize_decision
from pit_haf.agents.technical_agent import (
    compute_technical_indicators,
    evaluate_technical_memo,
)
from pit_haf.data.pit_guard import AuditRecord


def test_technical_indicators_calculation():
    dates = pd.date_range("2024-01-01", periods=60, freq="B")
    prices = 100.0 + np.arange(60) * 1.5
    df = pd.DataFrame({
        "session_date": dates,
        "close": prices,
    })

    ind_df = compute_technical_indicators(df)
    assert "sma_20" in ind_df.columns
    assert "sma_50" in ind_df.columns
    assert "rsi_14" in ind_df.columns
    assert "macd" in ind_df.columns

    # Strongly rising price should have high RSI and SMA20 > SMA50
    assert ind_df["sma_20"].iloc[-1] > ind_df["sma_50"].iloc[-1]
    assert ind_df["rsi_14"].iloc[-1] > 50


def test_technical_memo_generation():
    dates = pd.date_range("2024-01-01", periods=60, freq="B")
    prices = 100.0 + np.arange(60) * 1.0
    df = pd.DataFrame({"session_date": dates, "close": prices})

    memo = evaluate_technical_memo(df, "2024-03-25T15:00:00+07:00")
    assert memo.agent_name == "Market/Technical Agent"
    assert memo.action in ("BUY", "HOLD", "SELL")
    assert 0.0 <= memo.confidence <= 1.0
    assert "close" in memo.key_metrics


def test_risk_memo_generation():
    dates = pd.date_range("2024-01-01", periods=30, freq="B")
    # Low volatility price
    prices = 100.0 + np.random.normal(0, 0.2, 30)
    df = pd.DataFrame({"session_date": dates, "close": prices})

    memo = evaluate_risk_memo(df, "2024-02-15T15:00:00+07:00")
    assert memo.agent_name == "Risk/Uncertainty Agent"
    assert "annualized_volatility_20d" in memo.key_metrics


def test_synthesizer_decision_flow():
    dates = pd.date_range("2024-01-01", periods=50, freq="B")
    df = pd.DataFrame({"session_date": dates, "close": 100.0 + np.arange(50) * 1.0})

    as_of = "2024-03-10T15:00:00+07:00"
    tech_memo = evaluate_technical_memo(df, as_of)
    risk_memo = evaluate_risk_memo(df, as_of)

    # Valid audit record
    valid_audit = AuditRecord(
        as_of_time=as_of,
        symbol="FPT",
        total_input_bars=50,
        allowed_bars=50,
        blocked_bars=0,
        latest_available_bar=str(dates[-1]),
        has_leakage_attempt=False,
        created_at=datetime.now(timezone.utc).isoformat(),
    )

    decision = synthesize_decision("FPT", as_of, tech_memo, risk_memo, valid_audit)
    assert decision.symbol == "FPT"
    assert decision.final_action in ("BUY", "HOLD", "SELL")
    assert decision.audit_passed is True
    assert len(decision.memos) == 2
