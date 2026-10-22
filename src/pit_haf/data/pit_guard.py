"""Point-in-Time Data Guard and Audit Ledger for Vietnamese market data.

Enforces the core temporal invariant: available_at <= as_of_time.
Prevents look-ahead leakage across backtests, feature calculations, and agent retrieval.
"""

from __future__ import annotations

import zoneinfo
from dataclasses import asdict, dataclass
from datetime import date, datetime, time, timedelta, timezone
from typing import Any

import pandas as pd

# Vietnam Standard Time (ICT, UTC+7)
VIETNAM_TZ = zoneinfo.ZoneInfo("Asia/Ho_Chi_Minh")

# Official daily session close time on HOSE/HNX: ATC closes at 14:45, finalized by 15:00
DEFAULT_MARKET_CLOSE_TIME = time(15, 0, 0)


class PointInTimeViolationError(ValueError):
    """Raised when data strictly violates Point-in-Time constraints."""


@dataclass(frozen=True)
class AuditRecord:
    """Audit log entry capturing point-in-time enforcement details."""

    as_of_time: str
    symbol: str
    total_input_bars: int
    allowed_bars: int
    blocked_bars: int
    latest_available_bar: str | None
    has_leakage_attempt: bool
    created_at: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def parse_as_of_time(as_of: datetime | date | str | pd.Timestamp) -> pd.Timestamp:
    """Normalize as_of_time into an aware pd.Timestamp in Asia/Ho_Chi_Minh timezone."""
    if isinstance(as_of, str):
        # Allow pure date strings "YYYY-MM-DD"
        if len(as_of.strip()) == 10:
            parsed = pd.Timestamp(as_of.strip()).tz_localize(VIETNAM_TZ)
            # A pure date "YYYY-MM-DD" defaults to start of that day (00:00:00)
            return parsed
        parsed = pd.Timestamp(as_of)
    elif isinstance(as_of, date) and not isinstance(as_of, datetime):
        return pd.Timestamp(as_of).tz_localize(VIETNAM_TZ)
    elif isinstance(as_of, (datetime, pd.Timestamp)):
        parsed = pd.Timestamp(as_of)
    else:
        raise ValueError(f"Unsupported as_of type: {type(as_of)}")

    if parsed.tzinfo is None:
        parsed = parsed.tz_localize(VIETNAM_TZ)
    else:
        parsed = parsed.tz_convert(VIETNAM_TZ)
    return parsed


def attach_bar_availability(
    df: pd.DataFrame,
    close_time: time = DEFAULT_MARKET_CLOSE_TIME,
) -> pd.DataFrame:
    """Attach 'available_at' column to normalized OHLCV bars.

    In Vietnam equities, a daily session bar on date D is NOT observable
    during the morning session or intra-day; it becomes fully available
    only after the afternoon close and ATC match (15:00 ICT).
    """
    if "session_date" not in df.columns:
        raise ValueError("DataFrame must contain 'session_date' column.")

    frame = df.copy()
    session_dates = pd.to_datetime(frame["session_date"])
    if session_dates.dt.tz is not None:
        session_dates = session_dates.dt.tz_convert(VIETNAM_TZ).dt.tz_localize(None)

    # available_at = session_date + 15:00:00 (Asia/Ho_Chi_Minh)
    delta = timedelta(hours=close_time.hour, minutes=close_time.minute, seconds=close_time.second)
    available_series = session_dates + delta
    frame["available_at"] = available_series.dt.tz_localize(VIETNAM_TZ)
    return frame


def filter_point_in_time(
    df: pd.DataFrame,
    as_of: datetime | date | str | pd.Timestamp,
    *,
    close_time: time = DEFAULT_MARKET_CLOSE_TIME,
    strict: bool = False,
) -> tuple[pd.DataFrame, AuditRecord]:
    """Filter market data to strictly observe only data available at or before as_of_time.

    Returns:
        (filtered_df, audit_record)
    """
    as_of_ts = parse_as_of_time(as_of)

    if df.empty:
        symbol = str(df.attrs.get("symbol", "UNKNOWN"))
        audit = AuditRecord(
            as_of_time=as_of_ts.isoformat(),
            symbol=symbol,
            total_input_bars=0,
            allowed_bars=0,
            blocked_bars=0,
            latest_available_bar=None,
            has_leakage_attempt=False,
            created_at=datetime.now(timezone.utc).isoformat(),
        )
        return df.copy(), audit

    frame = df if "available_at" in df.columns else attach_bar_availability(df, close_time=close_time)

    # Verify available_at has timezone
    if frame["available_at"].dt.tz is None:
        frame["available_at"] = frame["available_at"].dt.tz_localize(VIETNAM_TZ)
    else:
        frame["available_at"] = frame["available_at"].dt.tz_convert(VIETNAM_TZ)

    mask = frame["available_at"] <= as_of_ts
    total_bars = len(frame)
    allowed_bars = int(mask.sum())
    blocked_bars = total_bars - allowed_bars
    has_leakage = blocked_bars > 0

    symbol = str(frame.attrs.get("symbol", df.attrs.get("symbol", "UNKNOWN")))

    filtered = frame.loc[mask].copy()
    latest_bar = None
    if not filtered.empty:
        latest_bar = str(filtered["session_date"].iloc[-1])

    audit = AuditRecord(
        as_of_time=as_of_ts.isoformat(),
        symbol=symbol,
        total_input_bars=total_bars,
        allowed_bars=allowed_bars,
        blocked_bars=blocked_bars,
        latest_available_bar=latest_bar,
        has_leakage_attempt=has_leakage,
        created_at=datetime.now(timezone.utc).isoformat(),
    )

    if strict and has_leakage:
        raise PointInTimeViolationError(
            f"Leakage detected: {blocked_bars} bars exist after as_of_time ({as_of_ts.isoformat()})."
        )

    # Preserve metadata
    filtered.attrs = dict(df.attrs)
    filtered.attrs.update({
        "point_in_time_applied": True,
        "as_of_time": as_of_ts.isoformat(),
        "blocked_future_bars": blocked_bars,
    })

    return filtered.reset_index(drop=True), audit


class PointInTimeGuard:
    """Stateful guard holding the Point-in-Time Audit Ledger across system components."""

    def __init__(self, close_time: time = DEFAULT_MARKET_CLOSE_TIME):
        self.close_time = close_time
        self._ledger: list[AuditRecord] = []

    @property
    def ledger(self) -> list[AuditRecord]:
        """Read-only view of the audit ledger."""
        return list(self._ledger)

    def clear_ledger(self) -> None:
        """Clear the audit ledger records."""
        self._ledger.clear()

    def enforce_ohlcv(
        self,
        df: pd.DataFrame,
        as_of: datetime | date | str | pd.Timestamp,
        *,
        strict: bool = False,
    ) -> pd.DataFrame:
        """Enforce point-in-time boundary on OHLCV data and append to audit ledger."""
        filtered, audit = filter_point_in_time(
            df, as_of=as_of, close_time=self.close_time, strict=strict
        )
        self._ledger.append(audit)
        return filtered

    def get_ledger_frame(self) -> pd.DataFrame:
        """Convert accumulated audit records to a pandas DataFrame."""
        if not self._ledger:
            return pd.DataFrame(columns=[
                "as_of_time",
                "symbol",
                "total_input_bars",
                "allowed_bars",
                "blocked_bars",
                "latest_available_bar",
                "has_leakage_attempt",
                "created_at",
            ])
        return pd.DataFrame([rec.to_dict() for rec in self._ledger])

    def count_total_violations(self) -> int:
        """Sum of all blocked future records detected by the guard."""
        return sum(rec.blocked_bars for rec in self._ledger)
