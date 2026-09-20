from pathlib import Path

import pandas as pd

from pit_haf.data.market_panel import download_price_panel


class FakeProvider:
    def __init__(self) -> None:
        self.calls: list[tuple[str, str]] = []

    def get_prices(self, symbol, start, end, *, asset_type="equity"):
        self.calls.append((symbol, asset_type))
        frame = pd.DataFrame({
            "session_date": pd.bdate_range("2024-01-01", periods=5),
            "open": [10.0] * 5,
            "high": [11.0] * 5,
            "low": [9.0] * 5,
            "close": [10.0] * 5,
            "volume": [100] * 5,
        })
        frame.attrs = {
            "price_unit": "points" if asset_type == "index" else "VND",
            "adjustment_status": "unknown",
            "provider": "fake",
            "retrieved_at": "2025-01-01T00:00:00+00:00",
        }
        return frame


def test_download_panel_is_complete_and_resumable(tmp_path: Path) -> None:
    provider = FakeProvider()
    kwargs = {
        "symbols": ("FPT", "VNINDEX"),
        "start": "2024-01-01",
        "end": "2024-01-05",
        "cache_dir": tmp_path / "cache",
        "inventory_path": tmp_path / "inventory.csv",
        "provider": provider,
        "min_sessions": 5,
        "delay_seconds": 0,
    }

    first = download_price_panel(**kwargs)
    assert provider.calls == [("FPT", "equity"), ("VNINDEX", "index")]
    assert set(first["status"]) == {"ok"}
    assert set(first["cache_action"]) == {"downloaded"}
    assert all(len(value) == 64 for value in first["sha256"])

    provider.calls.clear()
    second = download_price_panel(**kwargs)
    assert provider.calls == []
    assert set(second["cache_action"]) == {"reused"}


def test_download_panel_reports_failure_without_hiding_it(tmp_path: Path) -> None:
    class FailingProvider(FakeProvider):
        def get_prices(self, symbol, start, end, *, asset_type="equity"):
            if symbol == "HPG":
                raise RuntimeError("source unavailable")
            return super().get_prices(symbol, start, end, asset_type=asset_type)

    inventory = download_price_panel(
        symbols=("FPT", "HPG"),
        start="2024-01-01",
        end="2024-01-05",
        cache_dir=tmp_path / "cache",
        inventory_path=tmp_path / "inventory.csv",
        provider=FailingProvider(),
        min_sessions=5,
        delay_seconds=0,
    )

    failed = inventory.loc[inventory["status"] == "error"].iloc[0]
    assert failed["symbol"] == "HPG"
    assert "source unavailable" in failed["error"]
