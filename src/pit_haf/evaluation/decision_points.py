"""Generate monthly Point-in-Time decision points for the dynamic VN30 universe."""

from __future__ import annotations

import argparse
import bisect
import hashlib
import json
import os
from collections import defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import pandas as pd

from pit_haf.data.point_in_time import DAILY_BAR_POLICY, decision_at_next_day
from pit_haf.data.vn30_universe import (
    MembershipRecord,
    active_members,
    load_membership_history,
    review_periods,
)

HORIZONS = (1, 5, 20)
DECISION_COLUMNS = [
    "decision_id",
    "ticker",
    "review_period",
    "signal_session",
    "decision_at",
    "execution_session",
    "h1_exit_session",
    "h5_exit_session",
    "h20_exit_session",
    "outcome_complete",
    "eligible_disclosures",
    "eligible_financial_reports",
    "eligible_annual_reports",
    "eligible_documents_total",
    "eligible_documents_365d",
    "latest_document_at",
]


class DecisionPointError(ValueError):
    """Raised when a decision schedule cannot satisfy its audit contract."""


@dataclass(frozen=True)
class CatalogIndex:
    all_times: Mapping[str, tuple[datetime, ...]]
    times_by_kind: Mapping[tuple[str, str], tuple[datetime, ...]]


def _parse_aware_datetime(value: object, label: str) -> datetime:
    if not isinstance(value, str):
        raise DecisionPointError(f"{label} must be an ISO timestamp string.")
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError as exc:
        raise DecisionPointError(f"{label} is not a valid ISO timestamp.") from exc
    if parsed.tzinfo is None:
        raise DecisionPointError(f"{label} must include a timezone.")
    return parsed.astimezone(timezone.utc)


def load_catalog_index(path: str | Path) -> CatalogIndex:
    """Load only the fields needed to count documents eligible at each decision."""
    catalog_path = Path(path)
    if not catalog_path.is_file():
        raise DecisionPointError(f"Document catalog does not exist: {catalog_path}")
    all_times: dict[str, list[datetime]] = defaultdict(list)
    times_by_kind: dict[tuple[str, str], list[datetime]] = defaultdict(list)
    document_ids: set[str] = set()
    with catalog_path.open("r", encoding="utf-8") as handle:
        for line_number, line in enumerate(handle, start=1):
            try:
                record = json.loads(line)
            except json.JSONDecodeError as exc:
                raise DecisionPointError(
                    f"Catalog line {line_number} is invalid JSON."
                ) from exc
            if not isinstance(record, dict):
                raise DecisionPointError(f"Catalog line {line_number} must be an object.")
            document_id = record.get("document_id")
            ticker = record.get("ticker")
            kind = record.get("document_kind")
            if not all(isinstance(value, str) and value for value in (document_id, ticker, kind)):
                raise DecisionPointError(
                    f"Catalog line {line_number} lacks document_id/ticker/document_kind."
                )
            if document_id in document_ids:
                raise DecisionPointError(f"Duplicate catalog document_id: {document_id}.")
            document_ids.add(document_id)
            available_at = _parse_aware_datetime(
                record.get("available_at"), f"Catalog line {line_number} available_at"
            )
            all_times[ticker].append(available_at)
            times_by_kind[(ticker, kind)].append(available_at)
    return CatalogIndex(
        all_times={key: tuple(sorted(values)) for key, values in all_times.items()},
        times_by_kind={
            key: tuple(sorted(values)) for key, values in times_by_kind.items()
        },
    )


def load_market_calendar(path: str | Path) -> tuple[date, ...]:
    """Load and validate exchange sessions from the cached VNINDEX panel."""
    market_path = Path(path)
    if not market_path.is_file():
        raise DecisionPointError(f"Market calendar does not exist: {market_path}")
    try:
        frame = pd.read_csv(market_path, usecols=["session_date"])
        values = pd.to_datetime(frame["session_date"], errors="raise")
    except (OSError, ValueError, KeyError) as exc:
        raise DecisionPointError(f"Invalid market calendar: {market_path}") from exc
    if values.isna().any() or values.duplicated().any():
        raise DecisionPointError("Market calendar contains missing or duplicate sessions.")
    sessions = tuple(sorted(timestamp.date() for timestamp in values))
    if not sessions:
        raise DecisionPointError("Market calendar is empty.")
    return sessions


def _month_end_sessions(sessions: Sequence[date]) -> tuple[date, ...]:
    month_ends: dict[tuple[int, int], date] = {}
    for session in sessions:
        month_ends[(session.year, session.month)] = session
    return tuple(month_ends[key] for key in sorted(month_ends))


def _period_for(records: tuple[MembershipRecord, ...], session: date) -> str:
    matches = [
        period.review_period
        for period in review_periods(records)
        if period.effective_from <= session
        and (period.effective_to is None or session <= period.effective_to)
    ]
    if len(matches) != 1:
        raise DecisionPointError(
            f"Expected one membership period for {session.isoformat()}, found {len(matches)}."
        )
    return matches[0]


def _eligible_counts(
    index: CatalogIndex, ticker: str, decision_at: datetime
) -> tuple[int, int, int, int, int, str]:
    decision_utc = decision_at.astimezone(timezone.utc)
    all_values = index.all_times.get(ticker, ())
    total = bisect.bisect_right(all_values, decision_utc)
    kinds = []
    for kind in ("corporate_disclosure", "financial_report", "annual_report"):
        values = index.times_by_kind.get((ticker, kind), ())
        kinds.append(bisect.bisect_right(values, decision_utc))
    start_365 = decision_utc - timedelta(days=365)
    recent = bisect.bisect_right(all_values, decision_utc) - bisect.bisect_left(
        all_values, start_365
    )
    latest = all_values[total - 1].isoformat() if total else ""
    return kinds[0], kinds[1], kinds[2], total, recent, latest


def generate_decision_points(
    *,
    records: tuple[MembershipRecord, ...],
    sessions: Sequence[date],
    catalog_index: CatalogIndex,
    start: date,
    end: date,
) -> pd.DataFrame:
    """Create one monthly record per member, without materializing price labels."""
    if end < start:
        raise ValueError("end must not precede start.")
    session_list = tuple(sorted(set(sessions)))
    if len(session_list) != len(sessions):
        raise DecisionPointError("sessions must be unique.")
    session_positions = {session: position for position, session in enumerate(session_list)}
    rows: list[dict[str, object]] = []
    for signal in _month_end_sessions(session_list):
        if signal < start or signal > end:
            continue
        members = active_members(records, signal)
        if len(members) != 30:
            raise DecisionPointError(f"{signal.isoformat()} does not have 30 active members.")
        position = session_positions[signal]
        decision_at = decision_at_next_day(signal)
        future_sessions = {
            horizon: session_list[position + horizon]
            if position + horizon < len(session_list)
            else None
            for horizon in HORIZONS
        }
        execution = future_sessions[1]
        complete = all(value is not None for value in future_sessions.values())
        review_period = _period_for(records, signal)
        for ticker in members:
            disclosures, financial, annual, total, recent, latest = _eligible_counts(
                catalog_index, ticker, decision_at
            )
            rows.append(
                {
                    "decision_id": f"VN30-{signal:%Y-%m}-{ticker}",
                    "ticker": ticker,
                    "review_period": review_period,
                    "signal_session": signal.isoformat(),
                    "decision_at": decision_at.isoformat(),
                    "execution_session": execution.isoformat() if execution else "",
                    "h1_exit_session": (
                        future_sessions[1].isoformat() if future_sessions[1] else ""
                    ),
                    "h5_exit_session": (
                        future_sessions[5].isoformat() if future_sessions[5] else ""
                    ),
                    "h20_exit_session": (
                        future_sessions[20].isoformat() if future_sessions[20] else ""
                    ),
                    "outcome_complete": complete,
                    "eligible_disclosures": disclosures,
                    "eligible_financial_reports": financial,
                    "eligible_annual_reports": annual,
                    "eligible_documents_total": total,
                    "eligible_documents_365d": recent,
                    "latest_document_at": latest,
                }
            )
    frame = pd.DataFrame(rows, columns=DECISION_COLUMNS)
    if frame.empty:
        raise DecisionPointError("No decision points were generated.")
    if frame["decision_id"].duplicated().any():
        raise DecisionPointError("Decision schedule contains duplicate IDs.")
    counts = frame.groupby("signal_session")["ticker"].nunique()
    if not (counts == 30).all():
        raise DecisionPointError("Every decision date must contain exactly 30 tickers.")
    return frame


def write_decision_schedule(
    frame: pd.DataFrame,
    *,
    output_path: Path,
    summary_path: Path,
    universe_path: Path,
    market_path: Path,
    catalog_path: Path,
) -> dict[str, Any]:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    temporary = output_path.with_suffix(output_path.suffix + ".tmp")
    frame.to_csv(temporary, index=False, lineterminator="\n")
    os.replace(temporary, output_path)
    complete = frame.loc[frame["outcome_complete"]]
    summary = {
        "schema_version": 1,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "decision_point_count": int(len(frame)),
        "complete_h1_h5_h20_count": int(len(complete)),
        "incomplete_future_window_count": int(len(frame) - len(complete)),
        "decision_month_count": int(frame["signal_session"].nunique()),
        "first_signal_session": str(frame["signal_session"].min()),
        "last_signal_session": str(frame["signal_session"].max()),
        "tickers_per_decision_month": 30,
        "horizons_sessions": list(HORIZONS),
        "daily_bar_availability_policy": DAILY_BAR_POLICY,
        "execution_policy": "next_exchange_session_open",
        "exit_policy": "close_on_signal_session_plus_horizon_exchange_sessions",
        "labels_materialized": False,
        "labels_blocked_reason": (
            "The current market inventory reports adjustment_status=unknown. Schedule dates "
            "are valid, but return labels remain unset until corporate-action adjustment is audited."
        ),
        "documents_at_first_decision": int(
            frame.loc[
                frame["signal_session"] == frame["signal_session"].min(),
                "eligible_documents_total",
            ].sum()
        ),
        "documents_at_last_decision": int(
            frame.loc[
                frame["signal_session"] == frame["signal_session"].max(),
                "eligible_documents_total",
            ].sum()
        ),
        "input_sha256": {
            "universe": hashlib.sha256(universe_path.read_bytes()).hexdigest(),
            "market_calendar": hashlib.sha256(market_path.read_bytes()).hexdigest(),
            "document_catalog": hashlib.sha256(catalog_path.read_bytes()).hexdigest(),
        },
        "output_path": output_path.as_posix(),
        "output_sha256": hashlib.sha256(output_path.read_bytes()).hexdigest(),
    }
    summary_path.parent.mkdir(parents=True, exist_ok=True)
    temporary_summary = summary_path.with_suffix(summary_path.suffix + ".tmp")
    temporary_summary.write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    os.replace(temporary_summary, summary_path)
    return summary


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Generate monthly dynamic-VN30 decisions")
    parser.add_argument(
        "--universe", default="data/universe/vn30_membership_history.csv"
    )
    parser.add_argument(
        "--market", default="data/cache/market_2022_2025/VNINDEX.csv.gz"
    )
    parser.add_argument(
        "--catalog", default="data/documents/hose_vn30_catalog_2022_2025.jsonl"
    )
    parser.add_argument("--start", default="2022-02-07")
    parser.add_argument("--end", default="2025-12-31")
    parser.add_argument(
        "--output", default="data/experiments/vn30_monthly_decision_points_2022_2025.csv"
    )
    parser.add_argument(
        "--summary",
        default="data/experiments/vn30_monthly_decision_points_2022_2025_summary.json",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    universe_path = Path(args.universe)
    market_path = Path(args.market)
    catalog_path = Path(args.catalog)
    frame = generate_decision_points(
        records=load_membership_history(universe_path),
        sessions=load_market_calendar(market_path),
        catalog_index=load_catalog_index(catalog_path),
        start=date.fromisoformat(args.start),
        end=date.fromisoformat(args.end),
    )
    summary = write_decision_schedule(
        frame,
        output_path=Path(args.output),
        summary_path=Path(args.summary),
        universe_path=universe_path,
        market_path=market_path,
        catalog_path=catalog_path,
    )
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
