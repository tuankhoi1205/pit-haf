"""Risk and Uncertainty Specialist Agent for PiT-HAF.

Evaluates historical volatility, recent drawdowns, and market regime uncertainty
to constrain aggressive recommendations from other specialist agents.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from pit_haf.agents.agent_models import ActionType, AgentMemo

TRADING_DAYS_PER_YEAR = 252


def evaluate_risk_memo(df: pd.DataFrame, as_of_time: str) -> AgentMemo:
    """Analyze volatility and drawdown up to as_of_time to evaluate position risk."""
    if len(df) < 5:
        return AgentMemo(
            agent_name="Risk/Uncertainty Agent",
            as_of_time=as_of_time,
            action="HOLD",
            confidence=0.5,
            summary="Dữ liệu lịch sử quá ngắn để đánh giá độ biến động rủi ro.",
            key_metrics={"volatility": 0.0, "drawdown": 0.0},
            evidence_timestamps=[],
        )

    close = df["close"].astype(float)
    daily_returns = close.pct_change().dropna()

    # 20-day rolling annualized volatility
    recent_returns = daily_returns.tail(20)
    ann_vol = float(recent_returns.std() * np.sqrt(TRADING_DAYS_PER_YEAR)) if len(recent_returns) > 1 else 0.0

    # Drawdown from peak over available window
    cum_max = close.cummax()
    drawdown = float(((close - cum_max) / cum_max).iloc[-1])

    action: ActionType = "HOLD"
    confidence = 0.65
    rationales = []

    if ann_vol > 0.40:
        rationales.append(f"Biến động 20 phiên rất cao ({ann_vol:.1%}), khuyến nghị thận trọng/giảm tỷ trọng.")
        action = "SELL" if drawdown < -0.15 else "HOLD"
        confidence = 0.75
    elif ann_vol < 0.20:
        rationales.append(f"Biến động ở mức thấp ({ann_vol:.1%}), điều kiện thị trường tương đối ổn định.")
        action = "BUY"
        confidence = 0.70
    else:
        rationales.append(f"Biến động ở mức trung bình ({ann_vol:.1%}).")
        action = "HOLD"
        confidence = 0.60

    if drawdown < -0.10:
        rationales.append(f"Cổ phiếu đang chịu sụt giảm {drawdown:.1%} từ đỉnh gần nhất.")

    summary = " ".join(rationales)
    latest_date_str = str(df["session_date"].iloc[-1].date()) if hasattr(df["session_date"].iloc[-1], "date") else str(df["session_date"].iloc[-1])

    return AgentMemo(
        agent_name="Risk/Uncertainty Agent",
        as_of_time=as_of_time,
        action=action,
        confidence=confidence,
        summary=summary,
        key_metrics={
            "annualized_volatility_20d": round(ann_vol, 3),
            "current_drawdown": round(drawdown, 3),
        },
        evidence_timestamps=[latest_date_str],
    )
