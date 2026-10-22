"""Unit tests for financial performance metrics."""

import pandas as pd
import pytest

from pit_haf.evaluation.metrics import (
    calculate_performance_metrics,
    format_metrics_summary,
)


def test_monotonic_growing_equity():
    equity = pd.Series([100.0, 105.0, 110.0, 115.0, 120.0])
    metrics = calculate_performance_metrics(equity, risk_free_rate=0.04)

    assert metrics["total_return"] == pytest.approx(0.20, abs=1e-3)
    assert metrics["max_drawdown"] == 0.0
    assert metrics["sharpe_ratio"] > 0


def test_declining_equity():
    equity = pd.Series([100.0, 90.0, 80.0, 70.0])
    metrics = calculate_performance_metrics(equity, risk_free_rate=0.04)

    assert metrics["total_return"] == pytest.approx(-0.30, abs=1e-3)
    assert metrics["max_drawdown"] == pytest.approx(-0.30, abs=1e-3)
    assert metrics["sharpe_ratio"] < 0


def test_flat_or_short_series():
    equity = pd.Series([100.0])
    metrics = calculate_performance_metrics(equity)
    assert metrics["total_return"] == 0.0

    summary = format_metrics_summary(metrics)
    assert "Lợi suất tổng" in summary
