"""Unit tests for PointInTimeGuard and temporal boundary enforcement."""

import zoneinfo
from datetime import datetime, timezone

import pandas as pd
import pytest

from pit_haf.data.pit_guard import (
    PointInTimeGuard,
    PointInTimeViolationError,
    attach_bar_availability,
    filter_point_in_time,
    parse_as_of_time,
)

VIETNAM_TZ = zoneinfo.ZoneInfo("Asia/Ho_Chi_Minh")


@pytest.fixture
def sample_bars():
    """3 consecutive trading days of normalized bars."""
    frame = pd.DataFrame({
        "session_date": pd.to_datetime(["2024-01-02", "2024-01-03", "2024-01-04"]),
        "open": [98_000.0, 100_000.0, 102_000.0],
        "high": [101_000.0, 103_000.0, 105_000.0],
        "low": [97_000.0, 99_000.0, 101_000.0],
        "close": [100_000.0, 102_000.0, 104_000.0],
        "volume": [1_000_000, 1_200_000, 1_500_000],
    })
    frame.attrs = {"symbol": "FPT", "source": "KBS", "price_unit": "VND"}
    return frame


def test_attach_bar_availability(sample_bars):
    df_with_avail = attach_bar_availability(sample_bars)
    assert "available_at" in df_with_avail.columns
    # Check 15:00:00 ICT time assignment
    first_avail = df_with_avail["available_at"].iloc[0]
    assert first_avail.hour == 15
    assert first_avail.minute == 0
    assert first_avail.tzinfo == VIETNAM_TZ
    assert str(first_avail.date()) == "2024-01-02"


def test_morning_decision_blocks_same_day_close(sample_bars):
    """At 09:30 on Jan 03, the Jan 03 bar has NOT closed yet; only Jan 02 is available."""
    as_of = "2024-01-03 09:30:00"
    filtered, audit = filter_point_in_time(sample_bars, as_of)

    assert len(filtered) == 1
    assert filtered["session_date"].iloc[0] == pd.Timestamp("2024-01-02")
    assert audit.allowed_bars == 1
    assert audit.blocked_bars == 2
    assert audit.has_leakage_attempt is True


def test_after_close_decision_includes_same_day_close(sample_bars):
    """At 15:30 on Jan 03, the Jan 03 bar has closed; both Jan 02 and Jan 03 are available."""
    as_of = "2024-01-03 15:30:00"
    filtered, audit = filter_point_in_time(sample_bars, as_of)

    assert len(filtered) == 2
    assert filtered["session_date"].iloc[-1] == pd.Timestamp("2024-01-03")
    assert audit.allowed_bars == 2
    assert audit.blocked_bars == 1
    assert audit.has_leakage_attempt is True


def test_strict_mode_raises_on_future_bars(sample_bars):
    """Strict mode raises exception when input contains bars past as_of_time."""
    as_of = "2024-01-03 09:00:00"
    with pytest.raises(PointInTimeViolationError, match="Leakage detected"):
        filter_point_in_time(sample_bars, as_of, strict=True)


def test_utc_timezone_conversion(sample_bars):
    """14:59 ICT is 07:59 UTC (blocked); 15:00 ICT is 08:00 UTC (allowed)."""
    # 07:59 UTC = 14:59 ICT -> Jan 03 not yet closed
    as_of_before = datetime(2024, 1, 3, 7, 59, 0, tzinfo=timezone.utc)
    res_before, _ = filter_point_in_time(sample_bars, as_of_before)
    assert res_before["session_date"].iloc[-1] == pd.Timestamp("2024-01-02")

    # 08:00 UTC = 15:00 ICT -> Jan 03 closed and available
    as_of_at_close = datetime(2024, 1, 3, 8, 0, 0, tzinfo=timezone.utc)
    res_at_close, _ = filter_point_in_time(sample_bars, as_of_at_close)
    assert res_at_close["session_date"].iloc[-1] == pd.Timestamp("2024-01-03")


def test_point_in_time_guard_ledger(sample_bars):
    guard = PointInTimeGuard()
    assert len(guard.ledger) == 0

    # First query at Jan 02 evening
    df1 = guard.enforce_ohlcv(sample_bars, "2024-01-02 18:00:00")
    assert len(df1) == 1

    # Second query at Jan 04 evening
    df2 = guard.enforce_ohlcv(sample_bars, "2024-01-04 18:00:00")
    assert len(df2) == 3

    assert len(guard.ledger) == 2
    ledger_df = guard.get_ledger_frame()
    assert len(ledger_df) == 2
    assert "as_of_time" in ledger_df.columns
    assert "has_leakage_attempt" in ledger_df.columns
    assert guard.count_total_violations() == 2 + 0  # Query 1 blocked 2 bars; Query 2 blocked 0


def test_empty_dataframe():
    empty_df = pd.DataFrame(columns=["session_date", "open", "high", "low", "close", "volume"])
    empty_df.attrs["symbol"] = "HPG"
    filtered, audit = filter_point_in_time(empty_df, "2024-01-01")
    assert filtered.empty
    assert audit.symbol == "HPG"
    assert audit.allowed_bars == 0
    assert audit.blocked_bars == 0


def test_parse_as_of_time_formats():
    # Pure date string defaults to midnight ICT
    t1 = parse_as_of_time("2024-01-05")
    assert t1.hour == 0 and t1.minute == 0
    assert t1.tzinfo == VIETNAM_TZ

    # ISO string with offset
    t2 = parse_as_of_time("2024-01-05T15:00:00+07:00")
    assert t2.hour == 15 and t2.day == 5

    # Naive datetime localized to ICT
    t3 = parse_as_of_time(datetime(2024, 1, 5, 10, 30))
    assert t3.hour == 10 and t3.minute == 30 and t3.tzinfo == VIETNAM_TZ
