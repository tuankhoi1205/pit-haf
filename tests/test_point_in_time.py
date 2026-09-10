from datetime import datetime
from zoneinfo import ZoneInfo

import pandas as pd
import pytest

from pit_haf.data.point_in_time import (
    DAILY_BAR_POLICY,
    add_daily_bar_availability,
    daily_bar_snapshot,
    decision_at_next_day,
)

VN_TZ = ZoneInfo("Asia/Ho_Chi_Minh")


def bars():
    frame = pd.DataFrame(
        {
            "session_date": pd.to_datetime(["2024-01-02", "2024-01-03", "2024-01-04"]),
            "close": [100_000, 101_000, 102_000],
        }
    )
    frame.attrs = {"source": "KBS", "symbol": "FPT"}
    return frame


def test_daily_bar_is_available_at_midnight_next_calendar_day():
    result = add_daily_bar_availability(bars())

    assert result["available_at"].iloc[0] == pd.Timestamp("2024-01-03T00:00:00+07:00")
    assert result.attrs["availability_policy"] == DAILY_BAR_POLICY


def test_snapshot_excludes_rows_not_available_at_decision_time():
    result = daily_bar_snapshot(bars(), datetime(2024, 1, 4, tzinfo=VN_TZ))

    assert result.data["session_date"].tolist() == [
        pd.Timestamp("2024-01-02"),
        pd.Timestamp("2024-01-03"),
    ]
    assert result.input_rows == 3
    assert result.eligible_rows == 2
    assert result.excluded_future_rows == 1
    assert result.passed


def test_decision_timestamp_must_be_timezone_aware():
    with pytest.raises(ValueError, match="timezone"):
        daily_bar_snapshot(bars(), datetime(2024, 1, 4))


def test_empty_snapshot_is_rejected():
    with pytest.raises(ValueError, match="No daily bars"):
        daily_bar_snapshot(bars(), datetime(2024, 1, 2, tzinfo=VN_TZ))


def test_input_is_not_mutated():
    source = bars()
    original = source.copy(deep=True)

    add_daily_bar_availability(source)

    pd.testing.assert_frame_equal(source, original)
    assert "available_at" not in source.columns


def test_decision_helper_uses_next_day_in_vietnam_timezone():
    result = decision_at_next_day("2024-01-05")

    assert result.isoformat() == "2024-01-06T00:00:00+07:00"
