"""Unit tests for EvidenceVerifier, LLMClient, and Leakage Ablation Benchmark."""

from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

from pit_haf.agents.llm_client import LLMClient, LLMDecisionSchema
from pit_haf.agents.verifier import EvidenceVerifier
from pit_haf.evaluation.leakage_bench import run_ablation_benchmark


def test_verifier_catches_temporal_leakage():
    verifier = EvidenceVerifier()
    as_of = date(2024, 3, 1)

    # Decision cites a future date 2024-03-15
    leaked_decision = LLMDecisionSchema(
        action="BUY",
        confidence=0.8,
        rationale=["Giá tương lai tăng"],
        cited_dates=["2024-03-15"],
        perceived_risks=[],
    )
    report = verifier.verify_decision(leaked_decision, as_of, pd.DataFrame())
    assert report.is_valid is False
    assert len(report.timestamp_violations) == 1
    assert "RÒ RỈ THỜI GIAN" in report.timestamp_violations[0]
    assert report.violation_rate == 1.0


def test_verifier_approves_valid_dates():
    verifier = EvidenceVerifier()
    as_of = date(2024, 3, 1)

    valid_decision = LLMDecisionSchema(
        action="HOLD",
        confidence=0.7,
        rationale=["Căn cứ dữ liệu tháng 2"],
        cited_dates=["2024-02-28"],
        perceived_risks=["Biến động ngắn hạn"],
    )
    report = verifier.verify_decision(valid_decision, as_of, pd.DataFrame())
    assert report.is_valid is True
    assert len(report.timestamp_violations) == 0
    assert report.faithfulness_score == 1.0


def test_llm_client_fallback_mode():
    client = LLMClient()
    res = client.query("Phân tích mã FPT", as_of_date_str="2024-06-30")
    assert isinstance(res, LLMDecisionSchema)
    assert res.action in ("BUY", "HOLD", "SELL")
    assert 0.0 <= res.confidence <= 1.0
    assert len(res.rationale) > 0


def test_ablation_benchmark(tmp_path: Path):
    dates = pd.date_range("2024-01-01", periods=35, freq="B")
    prices = 100.0 + np.arange(35) * 1.0
    df = pd.DataFrame({
        "session_date": dates,
        "open": prices * 0.99,
        "high": prices * 1.01,
        "low": prices * 0.98,
        "close": prices,
        "volume": np.full(35, 1_000_000),
    })
    df.attrs = {"symbol": "TEST"}

    bench_df = run_ablation_benchmark(df, output_dir=tmp_path)
    assert len(bench_df) == 3
    assert "Mô hình / Biến thể" in bench_df.columns
    assert "Tỷ lệ vi phạm thời gian" in bench_df.columns
    assert (tmp_path / "ablation_benchmark_results.csv").exists()
    assert (tmp_path / "ablation_benchmark_results.json").exists()
