"""Locked final experiment protocol v1.0: schedule, splits, purge and 5-session labels.

The JSON profile is the registered protocol. This module only validates it and turns
it into deterministic sample skeletons from an observed session calendar; it never
reads model output, labels a sample by its outcome or selects samples by return.
"""

import json
import re
from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Literal

from pydantic import Field

from pit_haf.backtest.contracts import Contract
from pit_haf.data.hub import file_sha

PROFILE = "configs/final_protocol_v1_0.json"
MONTH = r"^20[0-9]{2}-(0[1-9]|1[0-2])$"
LABEL_REASONS = {
    "missing_or_quarantined_bar_in_window",
    "fewer_than_five_sessions_after_decision",
    "corporate_action_ex_date_in_window",
    "non_positive_entry_price",
}


class Split(Contract):
    name: Literal["development", "validation", "test"]
    first_month: str = Field(pattern=MONTH)
    last_month: str = Field(pattern=MONTH)
    use: str


class Schedule(Contract):
    frequency: Literal["monthly"]
    session_rule: str
    local_time: Literal["16:00"]
    utc_offset: Literal["+07:00"]
    first_month: str = Field(pattern=MONTH)
    last_month: str = Field(pattern=MONTH)


class Label(Contract):
    horizon_sessions: Literal[5]
    entry: str
    exit: str
    formula: Literal["close(s4) / open(s0) - 1"]
    up_if_greater_than: Literal[0]
    zero_or_negative: Literal["DOWN"]
    price_basis: str
    unavailable_when: list[str]
    robustness_horizons_sessions: list[int]


class Arm(Contract):
    id: str = Field(pattern=r"^[A-Z][A-Z0-9]*_[a-z0-9_]+$")
    kind: Literal["portfolio", "benchmark", "rule", "classifier", "llm"]
    prediction: bool
    max_calls: int | None = Field(default=None, ge=1, le=8)
    rule: str | None = None
    features: list[str] | None = None
    fit: str | None = None
    threshold: str | None = None
    evidence: str | None = None


class Variant(Contract):
    id: str = Field(pattern=r"^[A-Z][A-Z0-9]*_[a-z0-9_]+$")
    base: str | None = None
    same_as: str | None = None
    changes: str
    max_calls: int | None = Field(default=None, ge=1, le=8)
    valid_forecast: bool | None = None
    measures: list[str] | None = None


class Endpoint(Contract):
    rq: Literal["RQ1", "RQ2", "RQ3"]
    contrast: str
    metric: str
    split: Literal["test"]


class Protocol(Contract):
    protocol: Literal["pit_haf_final_protocol_v1.0"]
    status: Literal["locked_before_test_runs"]
    supersedes_development_drafts: list[str]
    task: str
    universe: dict
    decision_schedule: Schedule
    splits: list[Split]
    purge_rule: str
    label: Label
    availability: dict
    model: dict
    arms: list[Arm]
    ablations: list[Variant]
    diagnostics: list[Variant]
    deferred_with_reason: dict
    abstention: dict
    primary_endpoints: list[Endpoint]
    secondary_metrics: list[str]
    statistics: dict
    human_labels: dict
    portfolio_policy: str
    test_lock: dict


def months(first, last):
    year, month = map(int, first.split("-"))
    end = tuple(map(int, last.split("-")))
    result = []
    while (year, month) <= end:
        result.append(f"{year:04d}-{month:02d}")
        year, month = (year + 1, 1) if month == 12 else (year, month + 1)
    return result


def validate(protocol):
    """Structural checks that keep the registered design internally consistent."""
    tickers = protocol.universe["tickers"]
    if len(tickers) != len(set(tickers)) or not all(re.fullmatch(r"[A-Z]{3}", t) for t in tickers):
        raise ValueError("Universe tickers must be unique three-letter symbols")
    grouped = [t for members in protocol.universe["sectors"].values() for t in members]
    if sorted(grouped) != sorted(tickers) or len(protocol.universe["sectors"]) < 3:
        raise ValueError("Sectors must partition the universe into at least three groups")
    schedule = months(protocol.decision_schedule.first_month, protocol.decision_schedule.last_month)
    covered = [m for s in protocol.splits for m in months(s.first_month, s.last_month)]
    if covered != schedule or [s.name for s in protocol.splits] != [
        "development",
        "validation",
        "test",
    ]:
        raise ValueError("Splits must be ordered, contiguous and cover the decision schedule")
    ids = [a.id for a in protocol.arms]
    variants = [v.id for v in [*protocol.ablations, *protocol.diagnostics]]
    if len(set(ids + variants)) != len(ids + variants):
        raise ValueError("Arm and variant IDs must be unique")
    for variant in [*protocol.ablations, *protocol.diagnostics]:
        if (variant.base or variant.same_as) not in ids:
            raise ValueError("Variant refers to an unknown arm: " + variant.id)
    for endpoint in protocol.primary_endpoints:
        left, right = [x.strip() for x in endpoint.contrast.split(" vs ")]
        if left not in ids + variants or right not in ids + variants:
            raise ValueError("Primary endpoint refers to an unknown arm")
    if set(protocol.label.unavailable_when) != LABEL_REASONS:
        raise ValueError("Label unavailability reasons differ from the registered set")
    return protocol


def load(root):
    protocol = Protocol.model_validate_json((root / PROFILE).read_bytes())
    return validate(protocol), file_sha(root / PROFILE)


def split_of(protocol, month):
    for split in protocol.splits:
        if split.first_month <= month <= split.last_month:
            return split.name
    return None


def decision_sessions(protocol, sessions):
    """Last observed session per scheduled month; a month without sessions is reported."""
    days = sorted(set(sessions))
    if any(not isinstance(d, date) for d in days):
        raise ValueError("Sessions must be dates")
    chosen, missing = {}, []
    for month in months(
        protocol.decision_schedule.first_month, protocol.decision_schedule.last_month
    ):
        inside = [d for d in days if d.strftime("%Y-%m") == month]
        if inside:
            chosen[month] = inside[-1]
        else:
            missing.append(month)
    return chosen, missing


def label_window(sessions, decision, horizon=5):
    days = sorted(set(sessions))
    after = [d for d in days if d > decision]
    return after[:horizon] if len(after) >= horizon else None


def decision_at(protocol, session):
    schedule = protocol.decision_schedule
    return f"{session.isoformat()}T{schedule.local_time}:00{schedule.utc_offset}"


def samples(protocol, sessions):
    """Sample skeletons (ticker x scheduled month); outcomes are attached later by the evaluator."""
    chosen, missing = decision_sessions(protocol, sessions)
    first_of_split = {}
    for month, session in sorted(chosen.items()):
        first_of_split.setdefault(split_of(protocol, month), session)
    order = [s.name for s in protocol.splits]
    rows = []
    for ticker in sorted(protocol.universe["tickers"]):
        for month, session in sorted(chosen.items()):
            split = split_of(protocol, month)
            window = label_window(sessions, session, protocol.label.horizon_sessions)
            later = [
                first_of_split[s] for s in order[order.index(split) + 1 :] if s in first_of_split
            ]
            status = (
                "label_window_unavailable"
                if window is None
                else "purged_label_crosses_split"
                if any(window[-1] >= start for start in later)
                else "scheduled"
            )
            rows.append(
                {
                    "sample_id": f"{ticker}:{session.isoformat()}:{protocol.protocol}",
                    "ticker": ticker,
                    "month": month,
                    "split": split,
                    "decision_session": session.isoformat(),
                    "decision_at": decision_at(protocol, session),
                    "label_window": [d.isoformat() for d in window] if window else None,
                    "status": status,
                }
            )
    return rows, missing


def label(bars, window, *, quarantined=(), ex_dates=()):
    """Price-return label from literal bars; every unavailable case keeps its reason."""
    if window is None or len(window) != 5:
        return {"status": "fewer_than_five_sessions_after_decision", "label": None, "return": None}
    if any(d not in bars or d in set(quarantined) for d in window):
        return {"status": "missing_or_quarantined_bar_in_window", "label": None, "return": None}
    if any(window[0] <= d <= window[-1] for d in ex_dates):
        return {"status": "corporate_action_ex_date_in_window", "label": None, "return": None}
    try:
        entry, close = (
            Decimal(str(bars[window[0]]["open"])),
            Decimal(str(bars[window[-1]]["close"])),
        )
    except (InvalidOperation, KeyError) as exc:
        raise ValueError("Bars need literal open/close values") from exc
    if entry <= 0:
        return {"status": "non_positive_entry_price", "label": None, "return": None}
    value = close / entry - 1
    return {"status": "available", "label": "UP" if value > 0 else "DOWN", "return": str(value)}


def describe(root, sessions):
    protocol, digest = load(root)
    rows, missing = samples(protocol, sessions)
    counts = {}
    for row in rows:
        key = (row["split"], row["status"])
        counts[key] = counts.get(key, 0) + 1
    return {
        "protocol": protocol.protocol,
        "protocol_sha256": digest,
        "samples": len(rows),
        "months_without_sessions": missing,
        "counts": {f"{s}:{t}": n for (s, t), n in sorted(counts.items())},
    }


if __name__ == "__main__":
    import sys
    from pathlib import Path

    sessions = [date.fromisoformat(d) for d in json.loads(Path(sys.argv[1]).read_text())]
    print(json.dumps(describe(Path("."), sessions), indent=2))
