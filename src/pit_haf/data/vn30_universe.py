"""Validated Point-in-Time membership for the historical VN30 universe."""

from __future__ import annotations

import csv
import re
from collections import defaultdict
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from urllib.parse import urlparse

TICKER_PATTERN = re.compile(r"[A-Z]{3}")
PERIOD_PATTERN = re.compile(r"20\d{2}-(01|07)")
REQUIRED_COLUMNS = {
    "review_period",
    "effective_from",
    "effective_to",
    "ticker",
    "announcement_date",
    "source_url",
    "verification_url",
    "evidence_level",
    "construction_note",
}


class Vn30UniverseError(ValueError):
    """Raised when the historical universe violates its audit contract."""


@dataclass(frozen=True)
class MembershipRecord:
    review_period: str
    effective_from: date
    effective_to: date | None
    ticker: str
    announcement_date: date
    source_url: str
    verification_url: str
    evidence_level: str
    construction_note: str


@dataclass(frozen=True)
class MembershipPeriod:
    review_period: str
    effective_from: date
    effective_to: date | None
    announcement_date: date
    members: tuple[str, ...]
    source_url: str
    verification_url: str
    evidence_level: str
    construction_note: str


def _parse_date(value: str, field: str, line_number: int, *, optional: bool = False) -> date | None:
    value = value.strip()
    if optional and not value:
        return None
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise Vn30UniverseError(
            f"Line {line_number}: {field} must be an ISO date (YYYY-MM-DD)."
        ) from exc


def _validate_url(value: str, field: str, line_number: int) -> str:
    url = value.strip()
    parsed = urlparse(url)
    if parsed.scheme != "https" or not parsed.hostname:
        raise Vn30UniverseError(f"Line {line_number}: {field} must be an HTTPS URL.")
    return url


def load_membership_history(path: str | Path) -> tuple[MembershipRecord, ...]:
    """Load and validate the checked-in VN30 membership history."""
    csv_path = Path(path)
    if not csv_path.is_file():
        raise Vn30UniverseError(f"Membership history does not exist: {csv_path}")

    with csv_path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        columns = set(reader.fieldnames or ())
        missing = REQUIRED_COLUMNS - columns
        unknown = columns - REQUIRED_COLUMNS
        if missing:
            raise Vn30UniverseError(f"Missing columns: {', '.join(sorted(missing))}.")
        if unknown:
            raise Vn30UniverseError(f"Unknown columns: {', '.join(sorted(unknown))}.")

        records: list[MembershipRecord] = []
        for line_number, row in enumerate(reader, start=2):
            review_period = row["review_period"].strip()
            if not PERIOD_PATTERN.fullmatch(review_period):
                raise Vn30UniverseError(
                    f"Line {line_number}: invalid review_period {review_period!r}."
                )
            ticker = row["ticker"].strip().upper()
            if not TICKER_PATTERN.fullmatch(ticker):
                raise Vn30UniverseError(f"Line {line_number}: invalid ticker {ticker!r}.")

            effective_from = _parse_date(row["effective_from"], "effective_from", line_number)
            effective_to = _parse_date(
                row["effective_to"], "effective_to", line_number, optional=True
            )
            announcement_date = _parse_date(
                row["announcement_date"], "announcement_date", line_number
            )
            assert effective_from is not None
            assert announcement_date is not None
            if effective_to is not None and effective_to < effective_from:
                raise Vn30UniverseError(
                    f"Line {line_number}: effective_to precedes effective_from."
                )
            if announcement_date > effective_from:
                raise Vn30UniverseError(
                    f"Line {line_number}: announcement_date is after effective_from."
                )

            evidence_level = row["evidence_level"].strip()
            if evidence_level not in {"full_list_document", "prior_list_plus_announced_delta"}:
                raise Vn30UniverseError(
                    f"Line {line_number}: unsupported evidence_level {evidence_level!r}."
                )
            construction_note = row["construction_note"].strip()
            if not construction_note:
                raise Vn30UniverseError(
                    f"Line {line_number}: construction_note must not be empty."
                )

            records.append(
                MembershipRecord(
                    review_period=review_period,
                    effective_from=effective_from,
                    effective_to=effective_to,
                    ticker=ticker,
                    announcement_date=announcement_date,
                    source_url=_validate_url(row["source_url"], "source_url", line_number),
                    verification_url=_validate_url(
                        row["verification_url"], "verification_url", line_number
                    ),
                    evidence_level=evidence_level,
                    construction_note=construction_note,
                )
            )

    _validate_records(records)
    return tuple(records)


def _validate_records(records: list[MembershipRecord]) -> None:
    if not records:
        raise Vn30UniverseError("Membership history is empty.")

    grouped: dict[str, list[MembershipRecord]] = defaultdict(list)
    for record in records:
        grouped[record.review_period].append(record)

    periods: list[MembershipPeriod] = []
    for review_period, group in grouped.items():
        tickers = [record.ticker for record in group]
        if len(group) != 30:
            raise Vn30UniverseError(
                f"Review period {review_period} must contain exactly 30 members; got {len(group)}."
            )
        if len(set(tickers)) != 30:
            raise Vn30UniverseError(f"Review period {review_period} contains duplicate tickers.")

        invariant_fields = (
            "effective_from",
            "effective_to",
            "announcement_date",
            "source_url",
            "verification_url",
            "evidence_level",
            "construction_note",
        )
        for field in invariant_fields:
            if len({getattr(record, field) for record in group}) != 1:
                raise Vn30UniverseError(
                    f"Review period {review_period} has inconsistent {field}."
                )
        first = group[0]
        periods.append(
            MembershipPeriod(
                review_period=review_period,
                effective_from=first.effective_from,
                effective_to=first.effective_to,
                announcement_date=first.announcement_date,
                members=tuple(sorted(tickers)),
                source_url=first.source_url,
                verification_url=first.verification_url,
                evidence_level=first.evidence_level,
                construction_note=first.construction_note,
            )
        )

    periods.sort(key=lambda period: period.effective_from)
    for previous, current in zip(periods, periods[1:], strict=False):
        if previous.effective_to is None:
            raise Vn30UniverseError(
                f"Review period {previous.review_period} is open-ended before a later period."
            )
        if previous.effective_to >= current.effective_from:
            raise Vn30UniverseError(
                f"Review periods {previous.review_period} and {current.review_period} overlap."
            )


def review_periods(records: tuple[MembershipRecord, ...]) -> tuple[MembershipPeriod, ...]:
    """Collapse member rows into chronological review periods."""
    grouped: dict[str, list[MembershipRecord]] = defaultdict(list)
    for record in records:
        grouped[record.review_period].append(record)

    result: list[MembershipPeriod] = []
    for review_period, group in grouped.items():
        first = group[0]
        result.append(
            MembershipPeriod(
                review_period=review_period,
                effective_from=first.effective_from,
                effective_to=first.effective_to,
                announcement_date=first.announcement_date,
                members=tuple(sorted(record.ticker for record in group)),
                source_url=first.source_url,
                verification_url=first.verification_url,
                evidence_level=first.evidence_level,
                construction_note=first.construction_note,
            )
        )
    return tuple(sorted(result, key=lambda period: period.effective_from))


def active_members(
    records: tuple[MembershipRecord, ...], as_of: date | str
) -> tuple[str, ...]:
    """Return only members effective on the requested calendar date."""
    target = date.fromisoformat(as_of) if isinstance(as_of, str) else as_of
    matches = [
        period
        for period in review_periods(records)
        if period.effective_from <= target
        and (period.effective_to is None or target <= period.effective_to)
    ]
    if len(matches) != 1:
        raise Vn30UniverseError(
            f"Expected one active VN30 period on {target.isoformat()}, found {len(matches)}."
        )
    return matches[0].members


def historical_union(records: tuple[MembershipRecord, ...]) -> tuple[str, ...]:
    """Return every ticker that appeared in any recorded review period."""
    return tuple(sorted({record.ticker for record in records}))


def summarize_history(records: tuple[MembershipRecord, ...]) -> str:
    """Build a compact human-readable audit summary."""
    periods = review_periods(records)
    lines = [
        f"review_periods={len(periods)}",
        f"membership_rows={len(records)}",
        f"historical_union={len(historical_union(records))}",
    ]
    for period in periods:
        end = period.effective_to.isoformat() if period.effective_to else "open"
        lines.append(
            f"{period.review_period}: {period.effective_from.isoformat()}..{end} "
            f"members={len(period.members)} evidence={period.evidence_level}"
        )
    return "\n".join(lines)


if __name__ == "__main__":
    default_path = Path("data/universe/vn30_membership_history.csv")
    print(summarize_history(load_membership_history(default_path)))
