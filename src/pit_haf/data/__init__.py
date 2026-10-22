"""Vietnamese market data adapters and Point-in-Time temporal guard."""

from pit_haf.data.pit_guard import (
    AuditRecord,
    PointInTimeGuard,
    PointInTimeViolationError,
    attach_bar_availability,
    filter_point_in_time,
    parse_as_of_time,
)
from pit_haf.data.vnstock_provider import (
    MarketDataError,
    VietnamMarketDataProvider,
    normalize_ohlcv,
)

__all__ = [
    "AuditRecord",
    "MarketDataError",
    "PointInTimeGuard",
    "PointInTimeViolationError",
    "VietnamMarketDataProvider",
    "attach_bar_availability",
    "filter_point_in_time",
    "normalize_ohlcv",
    "parse_as_of_time",
]
