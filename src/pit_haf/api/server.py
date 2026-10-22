"""FastAPI Backend REST API server for PiT-HAF.

Exposes RESTful endpoints for:
1. Point-in-Time market data
2. Hierarchical Agent Decision generation
3. Look-Ahead-Bench Quantitative backtesting
4. Empirical Ablation Benchmarks
"""

from __future__ import annotations

import zoneinfo
from datetime import date, datetime, timedelta
from typing import Any

import numpy as np
import pandas as pd
from fastapi import FastAPI, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from pit_haf.agents.risk_agent import evaluate_risk_memo
from pit_haf.agents.synthesizer import synthesize_decision
from pit_haf.agents.technical_agent import (
    compute_technical_indicators,
    evaluate_technical_memo,
)
from pit_haf.backtest.strategies import run_all_baselines
from pit_haf.data.pit_guard import filter_point_in_time
from pit_haf.data.vnstock_provider import (
    VietnamMarketDataProvider,
)
from pit_haf.evaluation.leakage_bench import run_ablation_benchmark

VIETNAM_TZ = zoneinfo.ZoneInfo("Asia/Ho_Chi_Minh")

app = FastAPI(
    title="PiT-HAF API",
    description="Point-in-Time Hierarchical Agentic-RAG Financial Platform API",
    version="0.1.0",
)

# Enable CORS for Next.js frontend (supports localhost & 127.0.0.1 on any port)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:3000",
        "http://127.0.0.1:3000",
        "http://localhost:8000",
        "http://127.0.0.1:8000",
    ],
    allow_origin_regex=r"http://(localhost|127\.0\.0\.1)(:\d+)?",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

provider = VietnamMarketDataProvider()


def generate_fallback_ohlcv(symbol: str, start: str, end: str) -> pd.DataFrame:
    """Deterministic fallback data generator if external KBS provider is offline."""
    dates = pd.date_range(start, end, freq="B")
    n = len(dates)
    base_val = 1_200.0 if symbol == "VNINDEX" else 100_000.0
    x = np.linspace(0, 3.5 * np.pi, n)
    trend = np.linspace(0.0, 0.22, n)
    cycle = 0.08 * np.sin(x) + 0.03 * np.cos(2 * x)
    noise = np.sin(np.arange(n) * 7.0) * 0.01
    close_vals = base_val * (1.0 + trend + cycle + noise)

    frame = pd.DataFrame({
        "session_date": dates,
        "open": close_vals * 0.992,
        "high": close_vals * 1.015,
        "low": close_vals * 0.985,
        "close": close_vals,
        "volume": np.full(n, 1_850_000 if symbol != "VNINDEX" else 650_000_000),
    })
    frame.attrs = {
        "symbol": symbol,
        "source": "SIMULATED_DATA",
        "price_unit": "points" if symbol == "VNINDEX" else "VND",
    }
    return frame


_DATA_CACHE: dict[str, pd.DataFrame] = {}


def fetch_stock_data(
    symbol: str,
    start: str,
    end: str,
    asset_type: str = "equity",
    *,
    force_mock: bool = False,
) -> pd.DataFrame:
    cache_key = f"{symbol.upper()}_{start}_{end}_{asset_type}"
    if cache_key in _DATA_CACHE:
        return _DATA_CACHE[cache_key].copy()

    if force_mock:
        df = generate_fallback_ohlcv(symbol, start, end)
        _DATA_CACHE[cache_key] = df
        return df.copy()

    try:
        df = provider.get_prices(symbol, start, end, asset_type=asset_type)
        _DATA_CACHE[cache_key] = df
        return df.copy()
    except BaseException:
        # Trap RateLimitExceeded, SystemExit or offline network failure
        df = generate_fallback_ohlcv(symbol, start, end)
        _DATA_CACHE[cache_key] = df
        return df.copy()


# --- REQUEST & RESPONSE SCHEMAS ---
class DecisionRequest(BaseModel):
    symbol: str = Field(default="FPT")
    as_of_time: str = Field(default="2024-06-30T15:00:00+07:00")
    start_date: str = Field(default="2024-01-01")


class BacktestRequest(BaseModel):
    symbol: str = Field(default="FPT")
    start_date: str = Field(default="2024-01-01")
    end_date: str = Field(default="2024-06-30")
    as_of_date: str | None = Field(default=None)
    initial_cash: float = Field(default=100_000_000.0)
    fee_rate: float = Field(default=0.0015)
    compare_vnindex: bool = Field(default=True)


class AblationRequest(BaseModel):
    symbol: str = Field(default="FPT")
    start_date: str = Field(default="2024-01-01")
    end_date: str = Field(default="2024-06-30")
    initial_cash: float = Field(default=100_000_000.0)
    fee_rate: float = Field(default=0.0015)


# --- API ENDPOINTS ---
@app.get("/api/v1/health")
def health() -> dict[str, Any]:
    return {
        "status": "healthy",
        "service": "PiT-HAF Backend API",
        "version": "0.1.0",
        "timestamp": datetime.now(VIETNAM_TZ).isoformat(),
    }


@app.get("/api/v1/market/prices")
def get_market_prices(
    symbol: str = Query(default="FPT"),
    start_date: str = Query(default="2024-01-01"),
    end_date: str = Query(default="2024-06-30"),
    as_of_date: str | None = Query(default=None),
) -> dict[str, Any]:
    raw_df = fetch_stock_data(symbol, start_date, end_date, asset_type="equity")

    as_date_str = as_of_date if isinstance(as_of_date, str) and as_of_date.strip() else None
    if as_date_str:
        as_of_dt = datetime.combine(date.fromisoformat(as_date_str), datetime.min.time(), tzinfo=VIETNAM_TZ) + timedelta(hours=15)
        df_pit, audit = filter_point_in_time(raw_df, as_of_dt)
        audit_dict = audit.to_dict()
    else:
        df_pit = raw_df
        audit_dict = None

    # Compute technical indicators
    df_ind = compute_technical_indicators(df_pit)

    records = []
    for _, row in df_ind.iterrows():
        s_date = str(row["session_date"].date()) if hasattr(row["session_date"], "date") else str(row["session_date"])
        records.append({
            "session_date": s_date,
            "open": float(row["open"]),
            "high": float(row["high"]),
            "low": float(row["low"]),
            "close": float(row["close"]),
            "volume": int(row["volume"]),
            "sma_20": float(row.get("sma_20", 0.0)),
            "sma_50": float(row.get("sma_50", 0.0)),
            "rsi_14": float(row.get("rsi_14", 50.0)),
            "macd": float(row.get("macd", 0.0)),
        })

    return {
        "symbol": symbol,
        "price_unit": df_pit.attrs.get("price_unit", "VND"),
        "source": df_pit.attrs.get("source", "KBS"),
        "total_bars": len(records),
        "audit": audit_dict,
        "data": records,
    }


@app.post("/api/v1/agent/decision")
def get_agent_decision(req: DecisionRequest) -> dict[str, Any]:
    raw_df = fetch_stock_data(req.symbol, req.start_date, req.as_of_time[:10])
    shielded_df, audit = filter_point_in_time(raw_df, req.as_of_time)

    tech_memo = evaluate_technical_memo(shielded_df, req.as_of_time)
    risk_memo = evaluate_risk_memo(shielded_df, req.as_of_time)
    decision = synthesize_decision(req.symbol, req.as_of_time, tech_memo, risk_memo, audit)

    return {
        "symbol": decision.symbol,
        "as_of_time": decision.as_of_time,
        "final_action": decision.final_action,
        "confidence": decision.confidence,
        "rationale": decision.rationale,
        "audit_passed": decision.audit_passed,
        "audit_notes": decision.audit_notes,
        "memos": [m.to_dict() for m in decision.memos],
        "audit_record": audit.to_dict(),
    }


@app.post("/api/v1/backtest/run")
def run_backtests(req: BacktestRequest) -> dict[str, Any]:
    stock_raw = fetch_stock_data(req.symbol, req.start_date, req.end_date, asset_type="equity")

    bench_raw = None
    if req.compare_vnindex:
        bench_raw = fetch_stock_data("VNINDEX", req.start_date, req.end_date, asset_type="index")

    if req.as_of_date:
        as_of_dt = datetime.combine(date.fromisoformat(req.as_of_date), datetime.min.time(), tzinfo=VIETNAM_TZ) + timedelta(hours=15)
        stock_df, _ = filter_point_in_time(stock_raw, as_of_dt)
        bench_df = filter_point_in_time(bench_raw, as_of_dt)[0] if bench_raw is not None else None
    else:
        stock_df = stock_raw
        bench_df = bench_raw

    baselines = run_all_baselines(
        stock_df,
        benchmark_df=bench_df,
        initial_cash=req.initial_cash,
        fee_rate=req.fee_rate,
    )

    strategies_output = {}
    for key, res in baselines.items():
        dates_list = [str(d.date()) if hasattr(d, "date") else str(d) for d in res.equity_curve.index]
        strategies_output[key] = {
            "strategy_name": res.strategy_name,
            "metrics": res.metrics,
            "dates": dates_list,
            "equity": [round(float(v), 2) for v in res.equity_curve.values],
        }

    return {
        "symbol": req.symbol,
        "initial_cash": req.initial_cash,
        "fee_rate": req.fee_rate,
        "strategies": strategies_output,
    }


@app.post("/api/v1/ablation/run")
def run_ablation(req: AblationRequest) -> dict[str, Any]:
    stock_raw = fetch_stock_data(req.symbol, req.start_date, req.end_date, asset_type="equity")
    bench_df = run_ablation_benchmark(
        stock_raw,
        initial_cash=req.initial_cash,
        fee_rate=req.fee_rate,
        output_dir="outputs",
    )
    return {
        "symbol": req.symbol,
        "results": bench_df.to_dict(orient="records"),
    }
