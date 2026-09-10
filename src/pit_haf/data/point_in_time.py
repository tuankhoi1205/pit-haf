"""Point-in-Time controls for daily Vietnamese market bars.

The policy is deliberately conservative: a daily bar for session T becomes
available at 00:00 Asia/Ho_Chi_Minh on the next calendar day. This avoids
depending on an intraday exchange-close timestamp in the first prototype.
"""

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

import pandas as pd

VIETNAM_ZONE = ZoneInfo("Asia/Ho_Chi_Minh")
DAILY_BAR_POLICY = "next_calendar_day_00:00_Asia/Ho_Chi_Minh"


@dataclass(frozen=True)
class DailyBarSnapshot:
    """Eligible daily bars and their audit record at one decision timestamp."""

    data: pd.DataFrame
    decision_at: pd.Timestamp
    latest_available_at: pd.Timestamp
    input_rows: int
    eligible_rows: int
    excluded_future_rows: int
    policy: str = DAILY_BAR_POLICY

    @property
    def passed(self) -> bool:
        """The returned snapshot passes when no retained row is from the future."""
        return bool((self.data["available_at"] <= self.decision_at).all())


def decision_at_next_day(session_date: date | str) -> datetime:
    """Return the conservative decision time after a requested final session."""
    value = date.fromisoformat(session_date) if isinstance(session_date, str) else session_date
    if not isinstance(value, date):
        raise TypeError("session_date must be a date or YYYY-MM-DD string.")
    return datetime.combine(value + timedelta(days=1), time.min, tzinfo=VIETNAM_ZONE)


def _aware_decision_at(value: datetime | pd.Timestamp) -> pd.Timestamp:
    decision_at = pd.Timestamp(value)
    if decision_at.tzinfo is None:
        raise ValueError("decision_at must include a timezone.")
    return decision_at.tz_convert(VIETNAM_ZONE)


def add_daily_bar_availability(prices: pd.DataFrame) -> pd.DataFrame:
    """Copy daily bars and attach their conservative availability timestamps."""
    if not isinstance(prices, pd.DataFrame) or prices.empty:
        raise ValueError("prices must be a non-empty DataFrame.")
    if "session_date" not in prices.columns:
        raise ValueError("prices must contain session_date.")

    frame = prices.copy(deep=True)
    try:
        sessions = pd.to_datetime(frame["session_date"], errors="raise")
    except (ValueError, TypeError) as exc:
        raise ValueError("session_date contains invalid values.") from exc
    if sessions.isna().any():
        raise ValueError("session_date contains missing values.")
    if sessions.dt.tz is None:
        sessions = sessions.dt.tz_localize(VIETNAM_ZONE)
    else:
        sessions = sessions.dt.tz_convert(VIETNAM_ZONE)
    sessions = sessions.dt.normalize()
    if sessions.duplicated().any():
        raise ValueError("prices contain duplicate session dates.")

    frame["session_date"] = sessions.dt.tz_localize(None)
    frame["available_at"] = sessions + pd.Timedelta(days=1)
    frame.attrs = dict(prices.attrs)
    frame.attrs["availability_policy"] = DAILY_BAR_POLICY
    return frame


def daily_bar_snapshot(
    prices: pd.DataFrame,
    decision_at: datetime | pd.Timestamp,
) -> DailyBarSnapshot:
    """Return only bars available by decision_at and record excluded rows."""
    decision = _aware_decision_at(decision_at)
    audited = add_daily_bar_availability(prices)
    eligible = audited.loc[audited["available_at"] <= decision].copy()
    if eligible.empty:
        raise ValueError("No daily bars were available at decision_at.")
    eligible = eligible.sort_values("session_date").reset_index(drop=True)
    eligible.attrs = dict(audited.attrs)
    eligible.attrs.update(
        decision_at=decision.isoformat(),
        excluded_future_rows=len(audited) - len(eligible),
        pit_scope="daily_market_bars_only",
    )

    snapshot = DailyBarSnapshot(
        data=eligible,
        decision_at=decision,
        latest_available_at=eligible["available_at"].max(),
        input_rows=len(audited),
        eligible_rows=len(eligible),
        excluded_future_rows=len(audited) - len(eligible),
    )
    if not snapshot.passed:
        raise RuntimeError("Point-in-Time invariant failed after filtering.")
    return snapshot
