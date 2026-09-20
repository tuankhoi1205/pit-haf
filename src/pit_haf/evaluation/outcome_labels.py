"""Materialize ex-post 1/5/20-session returns for locked decision points."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from collections.abc import Mapping, Sequence
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

HORIZONS = (1, 5, 20)
REQUIRED_DECISION_COLUMNS = {
    "decision_id",
    "ticker",
    "signal_session",
    "decision_at",
    "execution_session",
    "h1_exit_session",
    "h5_exit_session",
    "h20_exit_session",
    "outcome_complete",
}
LABEL_COLUMNS = [
    "label_status",
    "label_error",
    "price_basis",
    "entry_open",
    "h1_exit_close",
    "h1_gross_return",
    "h5_exit_close",
    "h5_gross_return",
    "h20_exit_close",
    "h20_gross_return",
]


class OutcomeLabelError(ValueError):
    """Raised when outcome labels would violate the evaluation contract."""


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _boolean(value: object) -> bool:
    if isinstance(value, (bool, np.bool_)):
        return bool(value)
    normalized = str(value).strip().lower()
    if normalized in {"true", "1"}:
        return True
    if normalized in {"false", "0", ""}:
        return False
    raise OutcomeLabelError(f"Invalid outcome_complete value: {value!r}.")


def load_adjustment_audit(path: str | Path) -> dict[str, Any]:
    """Require an explicit, reproducible adjustment audit before labeling."""
    audit_path = Path(path)
    try:
        payload = json.loads(audit_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise OutcomeLabelError(f"Cannot read price adjustment audit: {audit_path}") from exc
    if not isinstance(payload, dict):
        raise OutcomeLabelError("Price adjustment audit must be a JSON object.")
    if payload.get("conclusion") != "provider_adjusted_technical_confirmed":
        raise OutcomeLabelError("Price adjustment audit has not confirmed adjusted prices.")
    if payload.get("approved_for_outcome_labels") is not True:
        raise OutcomeLabelError("Price adjustment audit does not approve outcome labels.")
    case_count = payload.get("case_count")
    passed_count = payload.get("passed_case_count")
    if not isinstance(case_count, int) or case_count < 1 or passed_count != case_count:
        raise OutcomeLabelError("Price adjustment audit cases are incomplete.")
    return payload


def _validate_price_frame(frame: pd.DataFrame, ticker: str) -> pd.DataFrame:
    if "session_date" not in frame.columns and frame.index.name == "session_date":
        frame = frame.reset_index()
    required = {"session_date", "open", "close"}
    if missing := required - set(frame.columns):
        raise OutcomeLabelError(f"{ticker}: price frame lacks {sorted(missing)}.")
    result = frame[["session_date", "open", "close"]].copy()
    try:
        result["session_date"] = pd.to_datetime(result["session_date"], errors="raise")
        result[["open", "close"]] = result[["open", "close"]].apply(pd.to_numeric)
    except (TypeError, ValueError) as exc:
        raise OutcomeLabelError(f"{ticker}: invalid price values.") from exc
    values = result[["open", "close"]].to_numpy(dtype=float, na_value=np.nan)
    if not np.isfinite(values).all() or (values <= 0).any():
        raise OutcomeLabelError(f"{ticker}: prices must be finite and positive.")
    if result["session_date"].isna().any() or result["session_date"].duplicated().any():
        raise OutcomeLabelError(f"{ticker}: session dates must be present and unique.")
    return result.sort_values("session_date").set_index("session_date")


def load_price_frames(
    inventory_path: str | Path,
    *,
    tickers: Sequence[str],
    project_root: str | Path = ".",
) -> dict[str, pd.DataFrame]:
    """Load checked caches and reject inventory/hash mismatches."""
    path = Path(inventory_path)
    try:
        inventory = pd.read_csv(path, dtype=str, keep_default_na=False)
    except (OSError, ValueError) as exc:
        raise OutcomeLabelError(f"Cannot read price inventory: {path}") from exc
    required = {"symbol", "status", "cache_path", "sha256"}
    if missing := required - set(inventory.columns):
        raise OutcomeLabelError(f"Price inventory lacks {sorted(missing)}.")
    if inventory["symbol"].duplicated().any():
        raise OutcomeLabelError("Price inventory contains duplicate symbols.")
    indexed = inventory.set_index("symbol")
    root = Path(project_root)
    frames: dict[str, pd.DataFrame] = {}
    for ticker in sorted({str(value).strip().upper() for value in tickers}):
        if ticker not in indexed.index:
            raise OutcomeLabelError(f"Price inventory has no row for {ticker}.")
        row = indexed.loc[ticker]
        if row["status"] != "ok":
            raise OutcomeLabelError(f"Price inventory marks {ticker} as {row['status']}.")
        cache_path = Path(row["cache_path"])
        if not cache_path.is_absolute():
            cache_path = root / cache_path
        if not cache_path.is_file():
            raise OutcomeLabelError(f"Price cache does not exist: {cache_path}")
        if _sha256(cache_path) != row["sha256"]:
            raise OutcomeLabelError(f"Price cache hash mismatch for {ticker}.")
        try:
            frame = pd.read_csv(cache_path)
        except (OSError, ValueError) as exc:
            raise OutcomeLabelError(f"Cannot read price cache for {ticker}.") from exc
        frames[ticker] = _validate_price_frame(frame, ticker)
    return frames


def materialize_outcomes(
    decisions: pd.DataFrame,
    *,
    prices: Mapping[str, pd.DataFrame],
    adjustment_audit: Mapping[str, Any],
) -> pd.DataFrame:
    """Attach gross returns without filling missing observations with zero."""
    if missing := REQUIRED_DECISION_COLUMNS - set(decisions.columns):
        raise OutcomeLabelError(f"Decision schedule lacks {sorted(missing)}.")
    if decisions.empty:
        raise OutcomeLabelError("Decision schedule is empty.")
    if decisions["decision_id"].duplicated().any():
        raise OutcomeLabelError("Decision schedule contains duplicate IDs.")
    if adjustment_audit.get("approved_for_outcome_labels") is not True:
        raise OutcomeLabelError("Adjusted-price audit is required before labeling.")

    normalized_prices = {
        str(ticker).strip().upper(): _validate_price_frame(frame, str(ticker))
        for ticker, frame in prices.items()
    }
    rows: list[dict[str, object]] = []
    for decision in decisions.to_dict(orient="records"):
        row = dict(decision)
        row.update({column: np.nan for column in LABEL_COLUMNS})
        row["label_error"] = ""
        row["price_basis"] = "provider_adjusted_technical"
        if not _boolean(decision["outcome_complete"]):
            row["label_status"] = "INCOMPLETE_FUTURE_WINDOW"
            rows.append(row)
            continue

        ticker = str(decision["ticker"]).strip().upper()
        if ticker not in normalized_prices:
            row["label_status"] = "MISSING_PRICE_CACHE"
            row["label_error"] = f"No validated price cache for {ticker}."
            rows.append(row)
            continue
        try:
            execution = pd.Timestamp(decision["execution_session"])
            exit_dates = {
                horizon: pd.Timestamp(decision[f"h{horizon}_exit_session"])
                for horizon in HORIZONS
            }
        except (TypeError, ValueError) as exc:
            raise OutcomeLabelError(
                f"{decision['decision_id']}: invalid execution/exit date."
            ) from exc
        if execution != exit_dates[1]:
            raise OutcomeLabelError(
                f"{decision['decision_id']}: h1 exit must equal the execution session."
            )

        frame = normalized_prices[ticker]
        missing_sessions = [
            value.date().isoformat()
            for value in (execution, *exit_dates.values())
            if value not in frame.index
        ]
        if missing_sessions:
            row["label_status"] = "MISSING_PRICE_SESSION"
            row["label_error"] = "Missing session(s): " + ", ".join(
                sorted(set(missing_sessions))
            )
            rows.append(row)
            continue

        entry_open = float(frame.at[execution, "open"])
        row["entry_open"] = entry_open
        for horizon, exit_date in exit_dates.items():
            exit_close = float(frame.at[exit_date, "close"])
            row[f"h{horizon}_exit_close"] = exit_close
            row[f"h{horizon}_gross_return"] = exit_close / entry_open - 1
        row["label_status"] = "LABELED"
        rows.append(row)

    return pd.DataFrame(rows, columns=[*decisions.columns, *LABEL_COLUMNS])


def write_outcomes(
    frame: pd.DataFrame,
    *,
    output_path: Path,
    summary_path: Path,
    decisions_path: Path,
    inventory_path: Path,
    adjustment_audit_path: Path,
) -> dict[str, Any]:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    temporary = output_path.with_suffix(output_path.suffix + ".tmp")
    frame.to_csv(temporary, index=False, lineterminator="\n")
    os.replace(temporary, output_path)
    labeled = frame.loc[frame["label_status"] == "LABELED"]
    if labeled.empty:
        raise OutcomeLabelError("No complete outcome labels were materialized.")
    status_counts = {
        str(key): int(value)
        for key, value in frame["label_status"].value_counts().sort_index().items()
    }
    return_summary = {
        f"h{horizon}": {
            "count": int(labeled[f"h{horizon}_gross_return"].count()),
            "mean": float(labeled[f"h{horizon}_gross_return"].mean()),
            "median": float(labeled[f"h{horizon}_gross_return"].median()),
        }
        for horizon in HORIZONS
    }
    payload = {
        "schema_version": 1,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "decision_point_count": int(len(frame)),
        "labeled_count": int(len(labeled)),
        "status_counts": status_counts,
        "horizons_sessions": list(HORIZONS),
        "execution_policy": "next_exchange_session_open",
        "exit_policy": "close_on_signal_session_plus_horizon_exchange_sessions",
        "return_formula": "adjusted_exit_close / adjusted_next_session_open - 1",
        "price_basis": "provider_adjusted_technical",
        "transaction_costs_included": False,
        "missing_values_zero_filled": False,
        "return_summary": return_summary,
        "input_sha256": {
            "decisions": _sha256(decisions_path),
            "price_inventory": _sha256(inventory_path),
            "price_adjustment_audit": _sha256(adjustment_audit_path),
        },
        "output_path": output_path.as_posix(),
        "output_sha256": _sha256(output_path),
    }
    summary_path.parent.mkdir(parents=True, exist_ok=True)
    temporary_summary = summary_path.with_suffix(summary_path.suffix + ".tmp")
    temporary_summary.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    os.replace(temporary_summary, summary_path)
    return payload


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Materialize VN30 outcome labels")
    parser.add_argument(
        "--decisions", default="data/experiments/vn30_monthly_decision_points_2022_2025.csv"
    )
    parser.add_argument(
        "--inventory", default="data/market/vn30_price_inventory_2022_2025.csv"
    )
    parser.add_argument(
        "--adjustment-audit",
        default="data/market/price_adjustment_audit_2022_2025.json",
    )
    parser.add_argument(
        "--output", default="data/experiments/vn30_monthly_outcomes_2022_2025.csv"
    )
    parser.add_argument(
        "--summary",
        default="data/experiments/vn30_monthly_outcomes_2022_2025_summary.json",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    decisions_path = Path(args.decisions)
    inventory_path = Path(args.inventory)
    audit_path = Path(args.adjustment_audit)
    decisions = pd.read_csv(decisions_path)
    audit = load_adjustment_audit(audit_path)
    prices = load_price_frames(
        inventory_path,
        tickers=decisions["ticker"].astype(str).tolist(),
    )
    frame = materialize_outcomes(
        decisions,
        prices=prices,
        adjustment_audit=audit,
    )
    payload = write_outcomes(
        frame,
        output_path=Path(args.output),
        summary_path=Path(args.summary),
        decisions_path=decisions_path,
        inventory_path=inventory_path,
        adjustment_audit_path=audit_path,
    )
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
