"""Audit whether cached Vnstock OHLCV is technically adjusted for share issues."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from collections.abc import Sequence
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

PROVIDER_DOCUMENTATION_URL = (
    "https://www.vnstocks.com/docs/vnstock-data/du-lieu-giao-dich"
)
REQUIRED_CASE_COLUMNS = {
    "ticker",
    "event_label",
    "ex_date",
    "record_date",
    "share_ratio",
    "official_source_url",
}


class PriceAdjustmentAuditError(ValueError):
    """Raised when adjustment evidence cannot support a reproducible conclusion."""


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _load_prices(path: Path) -> pd.DataFrame:
    try:
        frame = pd.read_csv(path)
    except (OSError, ValueError) as exc:
        raise PriceAdjustmentAuditError(f"Cannot read price cache: {path}") from exc
    required = {"session_date", "open", "close"}
    if missing := required - set(frame.columns):
        raise PriceAdjustmentAuditError(f"Price cache lacks columns: {sorted(missing)}.")
    result = frame[["session_date", "open", "close"]].copy()
    try:
        result["session_date"] = pd.to_datetime(result["session_date"], errors="raise")
        result[["open", "close"]] = result[["open", "close"]].apply(pd.to_numeric)
    except (TypeError, ValueError) as exc:
        raise PriceAdjustmentAuditError(f"Invalid price cache: {path}") from exc
    values = result[["open", "close"]].to_numpy(dtype=float, na_value=np.nan)
    if not np.isfinite(values).all() or (values <= 0).any():
        raise PriceAdjustmentAuditError(f"Price cache contains invalid prices: {path}")
    if result["session_date"].duplicated().any():
        raise PriceAdjustmentAuditError(f"Price cache has duplicate sessions: {path}")
    return result.sort_values("session_date").reset_index(drop=True)


def audit_adjustment_cases(
    cases: pd.DataFrame,
    *,
    cache_dir: Path,
    max_continuous_gap_pct: float = 7.5,
) -> dict[str, Any]:
    """Compare documented share issues with observed price continuity.

    A large stock issue should mechanically lower an unadjusted ex-right price.
    When the cached series remains continuous instead, it corroborates the
    provider documentation that historical OHLCV is technically adjusted.
    """
    if missing := REQUIRED_CASE_COLUMNS - set(cases.columns):
        raise PriceAdjustmentAuditError(f"Audit cases lack columns: {sorted(missing)}.")
    if cases.empty:
        raise PriceAdjustmentAuditError("At least one audit case is required.")
    if max_continuous_gap_pct <= 0:
        raise ValueError("max_continuous_gap_pct must be positive.")

    price_frames: dict[str, pd.DataFrame] = {}
    price_cache_sha256: dict[str, str] = {}
    results: list[dict[str, Any]] = []
    for source_row in cases.to_dict(orient="records"):
        ticker = str(source_row["ticker"]).strip().upper()
        if not ticker:
            raise PriceAdjustmentAuditError("Audit ticker must not be empty.")
        try:
            ex_date = pd.Timestamp(source_row["ex_date"])
            record_date = pd.Timestamp(source_row["record_date"])
            share_ratio = float(source_row["share_ratio"])
        except (TypeError, ValueError) as exc:
            raise PriceAdjustmentAuditError(f"Invalid audit case for {ticker}.") from exc
        if share_ratio <= 0:
            raise PriceAdjustmentAuditError("share_ratio must be positive.")
        if record_date <= ex_date:
            raise PriceAdjustmentAuditError("record_date must follow ex_date.")
        official_url = str(source_row["official_source_url"]).strip()
        if not official_url.startswith("https://"):
            raise PriceAdjustmentAuditError("official_source_url must be HTTPS.")

        if ticker not in price_frames:
            cache_path = cache_dir / f"{ticker}.csv.gz"
            price_frames[ticker] = _load_prices(cache_path)
            price_cache_sha256[ticker] = _sha256(cache_path)
        prices = price_frames[ticker]
        position_matches = prices.index[prices["session_date"] == ex_date].tolist()
        if len(position_matches) != 1 or position_matches[0] == 0:
            raise PriceAdjustmentAuditError(
                f"{ticker}: ex-date {ex_date.date()} or preceding session is unavailable."
            )
        position = position_matches[0]
        previous = prices.iloc[position - 1]
        event = prices.iloc[position]
        observed_open_gap_pct = (float(event["open"]) / float(previous["close"]) - 1) * 100
        observed_close_return_pct = (
            float(event["close"]) / float(previous["close"]) - 1
        ) * 100
        theoretical_share_drop_pct = (1 / (1 + share_ratio) - 1) * 100
        passed = (
            theoretical_share_drop_pct <= -10
            and abs(observed_open_gap_pct) <= max_continuous_gap_pct
            and observed_open_gap_pct - theoretical_share_drop_pct >= 5
        )
        results.append(
            {
                "ticker": ticker,
                "event_label": str(source_row["event_label"]),
                "ex_date": ex_date.date().isoformat(),
                "record_date": record_date.date().isoformat(),
                "share_ratio": share_ratio,
                "official_source_url": official_url,
                "previous_session": previous["session_date"].date().isoformat(),
                "previous_close": float(previous["close"]),
                "ex_date_open": float(event["open"]),
                "ex_date_close": float(event["close"]),
                "observed_open_gap_pct": observed_open_gap_pct,
                "observed_close_return_pct": observed_close_return_pct,
                "theoretical_unadjusted_share_drop_pct": theoretical_share_drop_pct,
                "continuous_adjusted_series_check": passed,
            }
        )

    passed_count = sum(bool(case["continuous_adjusted_series_check"]) for case in results)
    confirmed = passed_count == len(results)
    return {
        "schema_version": 1,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "provider": "vnstock/KBS",
        "provider_documentation_url": PROVIDER_DOCUMENTATION_URL,
        "provider_documentation_claim": "historical OHLCV is technically adjusted",
        "method": "documented_share_issue_vs_cached_ex_right_price_continuity",
        "case_count": len(results),
        "passed_case_count": passed_count,
        "cases": results,
        "conclusion": (
            "provider_adjusted_technical_confirmed"
            if confirmed
            else "adjustment_not_confirmed"
        ),
        "approved_for_outcome_labels": confirmed,
        "price_cache_sha256": price_cache_sha256,
        "limitation": (
            "This verifies the downloaded series for ex-post return labels. It does not "
            "prove that historical adjusted values were available in the same form at each "
            "past decision time, so raw price features still require revision-aware handling."
        ),
    }


def write_audit(
    payload: dict[str, Any], *, output_path: Path, cases_path: Path
) -> dict[str, Any]:
    payload = {
        **payload,
        "input_sha256": {
            "cases": _sha256(cases_path),
            "price_caches": payload["price_cache_sha256"],
        },
    }
    output_path.parent.mkdir(parents=True, exist_ok=True)
    temporary = output_path.with_suffix(output_path.suffix + ".tmp")
    temporary.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    os.replace(temporary, output_path)
    return payload


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Audit Vnstock price adjustment semantics")
    parser.add_argument(
        "--cases", default="data/market/price_adjustment_audit_cases.csv"
    )
    parser.add_argument("--cache-dir", default="data/cache/market_2022_2025")
    parser.add_argument(
        "--output", default="data/market/price_adjustment_audit_2022_2025.json"
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    cases_path = Path(args.cases)
    cases = pd.read_csv(cases_path)
    payload = audit_adjustment_cases(cases, cache_dir=Path(args.cache_dir))
    payload = write_audit(
        payload, output_path=Path(args.output), cases_path=cases_path
    )
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    return 0 if payload["approved_for_outcome_labels"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
