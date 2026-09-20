"""Resumable downloader for the dynamic VN30 historical price panel."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Protocol

import pandas as pd

from pit_haf.data.vn30_universe import historical_union, load_membership_history
from pit_haf.data.vnstock_provider import MarketDataError, VietnamMarketDataProvider

INVENTORY_COLUMNS = [
    "symbol",
    "asset_type",
    "status",
    "rows",
    "first_session",
    "last_session",
    "price_unit",
    "adjustment_status",
    "provider",
    "retrieved_at",
    "cache_path",
    "sha256",
    "cache_action",
    "error",
]


class PriceProvider(Protocol):
    def get_prices(
        self, symbol: str, start: str, end: str, *, asset_type: str = "equity"
    ) -> pd.DataFrame: ...


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _validate_panel_frame(
    frame: pd.DataFrame,
    *,
    symbol: str,
    start: str,
    end: str,
    min_sessions: int,
) -> pd.DataFrame:
    required = {"session_date", "open", "high", "low", "close", "volume"}
    missing = required - set(frame.columns)
    if missing:
        raise MarketDataError(f"{symbol}: cached panel is missing {sorted(missing)}.")
    result = frame[list(required)].copy()
    result = result[["session_date", "open", "high", "low", "close", "volume"]]
    result["session_date"] = pd.to_datetime(result["session_date"], errors="raise")
    if result["session_date"].isna().any() or result["session_date"].duplicated().any():
        raise MarketDataError(f"{symbol}: invalid or duplicate session dates.")
    result = result.sort_values("session_date").reset_index(drop=True)
    if len(result) < min_sessions:
        raise MarketDataError(
            f"{symbol}: only {len(result)} sessions; expected at least {min_sessions}."
        )
    requested_start = pd.Timestamp(start)
    requested_end = pd.Timestamp(end)
    if result["session_date"].min() > requested_start + pd.Timedelta(days=14):
        raise MarketDataError(f"{symbol}: price history starts too late.")
    if result["session_date"].max() < requested_end - pd.Timedelta(days=14):
        raise MarketDataError(f"{symbol}: price history ends too early.")
    return result


def _write_frame_atomic(frame: pd.DataFrame, destination: Path) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = destination.with_suffix(destination.suffix + ".tmp")
    frame.to_csv(
        temporary,
        index=False,
        date_format="%Y-%m-%d",
        compression={"method": "gzip", "mtime": 0},
    )
    os.replace(temporary, destination)


def _load_existing_inventory(path: Path) -> dict[str, dict[str, str]]:
    if not path.is_file():
        return {}
    frame = pd.read_csv(path, dtype=str, keep_default_na=False)
    if set(frame.columns) != set(INVENTORY_COLUMNS):
        return {}
    return {row["symbol"]: row for row in frame.to_dict(orient="records")}


def _write_inventory_atomic(rows: list[dict[str, object]], path: Path) -> pd.DataFrame:
    inventory = pd.DataFrame(rows, columns=INVENTORY_COLUMNS).sort_values("symbol")
    temporary = path.with_suffix(path.suffix + ".tmp")
    inventory.to_csv(temporary, index=False, lineterminator="\n")
    os.replace(temporary, path)
    return inventory.reset_index(drop=True)


def _inventory_row(
    *,
    symbol: str,
    asset_type: str,
    status: str,
    cache_path: Path,
    cache_action: str,
    frame: pd.DataFrame | None = None,
    metadata: dict[str, str] | None = None,
    error: str = "",
) -> dict[str, object]:
    metadata = metadata or {}
    row: dict[str, object] = {
        "symbol": symbol,
        "asset_type": asset_type,
        "status": status,
        "rows": "",
        "first_session": "",
        "last_session": "",
        "price_unit": metadata.get("price_unit", ""),
        "adjustment_status": metadata.get("adjustment_status", ""),
        "provider": metadata.get("provider", ""),
        "retrieved_at": metadata.get("retrieved_at", ""),
        "cache_path": cache_path.as_posix(),
        "sha256": _sha256(cache_path) if cache_path.is_file() else "",
        "cache_action": cache_action,
        "error": error,
    }
    if frame is not None:
        row.update(
            rows=len(frame),
            first_session=frame["session_date"].min().date().isoformat(),
            last_session=frame["session_date"].max().date().isoformat(),
        )
    return row


def download_price_panel(
    *,
    symbols: tuple[str, ...],
    start: str,
    end: str,
    cache_dir: Path,
    inventory_path: Path,
    provider: PriceProvider,
    min_sessions: int = 900,
    delay_seconds: float = 6.5,
    refresh: bool = False,
) -> pd.DataFrame:
    """Download every symbol, preserving failures and allowing safe resume."""
    if min_sessions < 1:
        raise ValueError("min_sessions must be positive.")
    if delay_seconds < 0:
        raise ValueError("delay_seconds must be non-negative.")
    normalized = tuple(sorted({symbol.strip().upper() for symbol in symbols}))
    if not normalized:
        raise ValueError("symbols must not be empty.")

    cache_dir.mkdir(parents=True, exist_ok=True)
    inventory_path.parent.mkdir(parents=True, exist_ok=True)
    previous = _load_existing_inventory(inventory_path)
    rows: list[dict[str, object]] = []

    for position, symbol in enumerate(normalized, start=1):
        asset_type = "index" if symbol == "VNINDEX" else "equity"
        cache_path = cache_dir / f"{symbol}.csv.gz"
        previous_row = previous.get(symbol, {})
        if not refresh and cache_path.is_file():
            try:
                if previous_row and previous_row.get("status") != "ok":
                    raise MarketDataError(f"{symbol}: previous inventory marks this cache as failed.")
                if previous_row and previous_row.get("sha256") != _sha256(cache_path):
                    raise MarketDataError(f"{symbol}: cached SHA-256 no longer matches inventory.")
                cached = pd.read_csv(cache_path)
                cached = _validate_panel_frame(
                    cached,
                    symbol=symbol,
                    start=start,
                    end=end,
                    min_sessions=min_sessions,
                )
                if previous_row:
                    metadata = {
                        key: previous_row.get(key, "")
                        for key in (
                            "price_unit",
                            "adjustment_status",
                            "provider",
                            "retrieved_at",
                        )
                    }
                    cache_action = "reused"
                else:
                    metadata = {
                        "price_unit": "points" if asset_type == "index" else "VND",
                        "adjustment_status": "unknown",
                        "provider": "vnstock",
                        "retrieved_at": datetime.fromtimestamp(
                            cache_path.stat().st_mtime, tz=timezone.utc
                        ).isoformat(),
                    }
                    cache_action = "recovered"
                rows.append(
                    _inventory_row(
                        symbol=symbol,
                        asset_type=asset_type,
                        status="ok",
                        cache_path=cache_path,
                        cache_action=cache_action,
                        frame=cached,
                        metadata=metadata,
                    )
                )
                _write_inventory_atomic(rows, inventory_path)
                print(
                    f"[{position}/{len(normalized)}] {symbol}: "
                    f"{cache_action} {len(cached)} sessions"
                )
                continue
            except (OSError, ValueError, MarketDataError) as exc:
                print(f"[{position}/{len(normalized)}] {symbol}: cache invalid ({exc}); refetching")

        try:
            frame = provider.get_prices(symbol, start, end, asset_type=asset_type)
            frame = _validate_panel_frame(
                frame,
                symbol=symbol,
                start=start,
                end=end,
                min_sessions=min_sessions,
            )
            metadata = {
                "price_unit": str(frame.attrs.get("price_unit", "")),
                "adjustment_status": str(frame.attrs.get("adjustment_status", "")),
                "provider": str(frame.attrs.get("provider", "")),
                "retrieved_at": str(
                    frame.attrs.get("retrieved_at", datetime.now(timezone.utc).isoformat())
                ),
            }
            _write_frame_atomic(frame, cache_path)
            rows.append(
                _inventory_row(
                    symbol=symbol,
                    asset_type=asset_type,
                    status="ok",
                    cache_path=cache_path,
                    cache_action="downloaded",
                    frame=frame,
                    metadata=metadata,
                )
            )
            print(f"[{position}/{len(normalized)}] {symbol}: downloaded {len(frame)} sessions")
        except SystemExit as exc:
            rows.append(
                _inventory_row(
                    symbol=symbol,
                    asset_type=asset_type,
                    status="error",
                    cache_path=cache_path,
                    cache_action="rate_limited",
                    error=f"SystemExit: provider stopped with code {exc.code}",
                )
            )
            print(f"[{position}/{len(normalized)}] {symbol}: ERROR provider rate limit")
        except Exception as exc:
            rows.append(
                _inventory_row(
                    symbol=symbol,
                    asset_type=asset_type,
                    status="error",
                    cache_path=cache_path,
                    cache_action="failed",
                    error=f"{type(exc).__name__}: {exc}",
                )
            )
            print(f"[{position}/{len(normalized)}] {symbol}: ERROR {exc}")
        finally:
            _write_inventory_atomic(rows, inventory_path)
            if delay_seconds and position < len(normalized):
                time.sleep(delay_seconds)

    return _write_inventory_atomic(rows, inventory_path)


def write_panel_summary(inventory: pd.DataFrame, path: Path, inventory_path: Path) -> None:
    """Write a small checked-in JSON summary without copying cached price bars."""
    successful = inventory.loc[inventory["status"] == "ok"]
    failed = inventory.loc[inventory["status"] != "ok"]
    payload = {
        "schema_version": 1,
        "symbols_requested": int(len(inventory)),
        "symbols_ok": int(len(successful)),
        "symbols_failed": int(len(failed)),
        "total_rows": int(pd.to_numeric(successful["rows"], errors="coerce").fillna(0).sum()),
        "first_session": successful["first_session"].min() if not successful.empty else None,
        "last_session": successful["last_session"].max() if not successful.empty else None,
        "adjustment_statuses": sorted(
            value for value in successful["adjustment_status"].dropna().unique() if value
        ),
        "failed_symbols": failed["symbol"].tolist(),
        "inventory_path": inventory_path.as_posix(),
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description="Download the dynamic VN30 price panel")
    parser.add_argument(
        "--universe", default="data/universe/vn30_membership_history.csv"
    )
    parser.add_argument("--start", default="2022-01-01")
    parser.add_argument("--end", default="2025-12-31")
    parser.add_argument("--cache-dir", default="data/cache/market_2022_2025")
    parser.add_argument(
        "--inventory", default="data/market/vn30_price_inventory_2022_2025.csv"
    )
    parser.add_argument(
        "--summary", default="data/market/vn30_price_summary_2022_2025.json"
    )
    parser.add_argument("--min-sessions", type=int, default=900)
    parser.add_argument("--delay-seconds", type=float, default=6.5)
    parser.add_argument("--refresh", action="store_true")
    args = parser.parse_args()

    records = load_membership_history(args.universe)
    symbols = tuple(sorted((*historical_union(records), "VNINDEX")))
    inventory_path = Path(args.inventory)
    inventory = download_price_panel(
        symbols=symbols,
        start=args.start,
        end=args.end,
        cache_dir=Path(args.cache_dir),
        inventory_path=inventory_path,
        provider=VietnamMarketDataProvider(),
        min_sessions=args.min_sessions,
        delay_seconds=args.delay_seconds,
        refresh=args.refresh,
    )
    summary_path = Path(args.summary)
    write_panel_summary(inventory, summary_path, inventory_path)
    failed = inventory.loc[inventory["status"] != "ok", "symbol"].tolist()
    print(f"Inventory: {inventory_path}")
    print(f"Summary: {summary_path}")
    if failed:
        parser.exit(1, f"Failed symbols: {', '.join(failed)}\n")


if __name__ == "__main__":
    main()
