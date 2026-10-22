"""Technical Analysis Specialist Agent for PiT-HAF.

Calculates technical indicators (SMA, RSI, Bollinger Bands, MACD)
and generates a structured analysis memo strictly respecting Point-in-Time.
"""

from __future__ import annotations

import pandas as pd

from pit_haf.agents.agent_models import ActionType, AgentMemo


def compute_technical_indicators(df: pd.DataFrame) -> pd.DataFrame:
    """Compute standard technical indicators on OHLCV data.

    All computations rely purely on past/current rows in the given DataFrame.
    """
    if "close" not in df.columns:
        raise ValueError("DataFrame must contain 'close' column.")

    frame = df.copy()
    close = frame["close"].astype(float)

    # 1. Simple Moving Averages
    frame["sma_20"] = close.rolling(window=20, min_periods=1).mean()
    frame["sma_50"] = close.rolling(window=50, min_periods=1).mean()

    # 2. Bollinger Bands (20, 2)
    rolling_std = close.rolling(window=20, min_periods=1).std().fillna(0.0)
    frame["bb_upper"] = frame["sma_20"] + (2.0 * rolling_std)
    frame["bb_lower"] = frame["sma_20"] - (2.0 * rolling_std)

    # 3. Relative Strength Index (RSI 14)
    delta = close.diff()
    gain = delta.clip(lower=0.0)
    loss = -delta.clip(upper=0.0)
    avg_gain = gain.rolling(window=14, min_periods=1).mean()
    avg_loss = loss.rolling(window=14, min_periods=1).mean()
    rs = avg_gain / avg_loss.replace(0.0, 1e-9)
    frame["rsi_14"] = 100.0 - (100.0 / (1.0 + rs))
    frame["rsi_14"] = frame["rsi_14"].fillna(50.0)

    # 4. MACD (12, 26, 9)
    ema_12 = close.ewm(span=12, adjust=False).mean()
    ema_26 = close.ewm(span=26, adjust=False).mean()
    frame["macd"] = ema_12 - ema_26
    frame["macd_signal"] = frame["macd"].ewm(span=9, adjust=False).mean()
    frame["macd_hist"] = frame["macd"] - frame["macd_signal"]

    return frame


def evaluate_technical_memo(df: pd.DataFrame, as_of_time: str) -> AgentMemo:
    """Analyze the latest available bar and produce a Technical Agent Memo."""
    if df.empty:
        return AgentMemo(
            agent_name="Market/Technical Agent",
            as_of_time=as_of_time,
            action="HOLD",
            confidence=0.0,
            summary="Không có dữ liệu giá hợp lệ tại thời điểm yêu cầu.",
            key_metrics={},
            evidence_timestamps=[],
        )

    df_ind = compute_technical_indicators(df)
    latest = df_ind.iloc[-1]
    close_price = float(latest["close"])
    sma_20 = float(latest["sma_20"])
    sma_50 = float(latest["sma_50"])
    rsi = float(latest["rsi_14"])
    macd = float(latest["macd"])
    macd_sig = float(latest["macd_signal"])

    bullish_signals = 0
    bearish_signals = 0
    rationales = []

    # Trend: SMA 20 vs SMA 50
    if sma_20 > sma_50:
        bullish_signals += 1
        rationales.append("Xu hướng ngắn hạn tích cực (SMA20 > SMA50).")
    elif sma_20 < sma_50:
        bearish_signals += 1
        rationales.append("Xu hướng ngắn hạn suy yếu (SMA20 < SMA50).")

    # Momentum: RSI 14
    if rsi < 35:
        bullish_signals += 1.5
        rationales.append(f"RSI({rsi:.1f}) tiệm cận vùng quá bán, tiềm năng hồi phục.")
    elif rsi > 70:
        bearish_signals += 1.5
        rationales.append(f"RSI({rsi:.1f}) trong vùng quá mua, cảnh báo áp lực chốt lời.")
    else:
        rationales.append(f"RSI({rsi:.1f}) ở mức cân bằng trung tính.")

    # Momentum: MACD
    if macd > macd_sig:
        bullish_signals += 1
        rationales.append("MACD cắt lên trên đường tín hiệu (Histogram dương).")
    else:
        bearish_signals += 1
        rationales.append("MACD nằm dưới đường tín hiệu (Histogram âm).")

    action: ActionType
    if bullish_signals >= bearish_signals + 1.0:
        action = "BUY"
        confidence = min(0.55 + (bullish_signals * 0.1), 0.90)
    elif bearish_signals >= bullish_signals + 1.0:
        action = "SELL"
        confidence = min(0.55 + (bearish_signals * 0.1), 0.90)
    else:
        action = "HOLD"
        confidence = 0.50

    latest_date_str = str(latest["session_date"].date()) if hasattr(latest["session_date"], "date") else str(latest["session_date"])
    summary = f"Tại phiên {latest_date_str}: Giá {close_price:,.0f} VND. " + " ".join(rationales)

    return AgentMemo(
        agent_name="Market/Technical Agent",
        as_of_time=as_of_time,
        action=action,
        confidence=round(confidence, 2),
        summary=summary,
        key_metrics={
            "close": close_price,
            "sma_20": round(sma_20, 1),
            "sma_50": round(sma_50, 1),
            "rsi_14": round(rsi, 1),
            "macd": round(macd, 2),
        },
        evidence_timestamps=[latest_date_str],
    )
