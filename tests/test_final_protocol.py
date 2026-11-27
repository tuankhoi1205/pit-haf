"""Locked final protocol v1.0: registered design checks and deterministic sample skeletons."""

import json
from datetime import date, timedelta
from pathlib import Path

import pytest

from pit_haf.research import final_protocol as fp

ROOT = Path(__file__).resolve().parents[1]


def weekdays(start, end, holidays=()):
    day, result = start, []
    while day <= end:
        if day.weekday() < 5 and day not in holidays:
            result.append(day)
        day += timedelta(days=1)
    return result


def test_registered_protocol_matches_the_confirmed_design():
    protocol, digest = fp.load(ROOT)
    assert len(digest) == 64 and protocol.status == "locked_before_test_runs"
    assert len(protocol.universe["tickers"]) == 13
    assert [(s.name, s.first_month, s.last_month) for s in protocol.splits] == [
        ("development", "2023-07", "2024-06"),
        ("validation", "2024-07", "2024-12"),
        ("test", "2025-01", "2025-12"),
    ]
    assert protocol.label.horizon_sessions == 5 and protocol.model["name"] == "qwen3:4b"
    assert {e.rq for e in protocol.primary_endpoints} == {"RQ1", "RQ2", "RQ3"}
    assert protocol.diagnostics[0].valid_forecast is False


@pytest.mark.parametrize(
    "change",
    ["duplicate_ticker", "sector_gap", "split_gap", "unknown_endpoint_arm", "label_reason"],
)
def test_inconsistent_designs_are_refused(change):
    value = json.loads((ROOT / fp.PROFILE).read_bytes())
    if change == "duplicate_ticker":
        value["universe"]["tickers"][1] = value["universe"]["tickers"][0]
    elif change == "sector_gap":
        value["universe"]["sectors"]["steel"] = []
    elif change == "split_gap":
        value["splits"][1]["first_month"] = "2024-08"
    elif change == "unknown_endpoint_arm":
        value["primary_endpoints"][1]["contrast"] = "HAF_pit_hierarchical vs Z9_missing"
    else:
        value["label"]["unavailable_when"].pop()
    with pytest.raises(ValueError):
        fp.validate(fp.Protocol.model_validate_json(json.dumps(value)))


def test_monthly_last_sessions_splits_and_windows_are_deterministic():
    protocol, _ = fp.load(ROOT)
    tet = {date(2025, 1, 28) + timedelta(days=i) for i in range(6)}
    sessions = weekdays(date(2023, 7, 1), date(2026, 1, 15), tet)
    rows, missing = fp.samples(protocol, sessions)
    assert missing == [] and len(rows) == 13 * 30
    assert {r["split"] for r in rows} == {"development", "validation", "test"}
    assert sum(r["split"] == "test" for r in rows) == 13 * 12
    jan = next(r for r in rows if r["ticker"] == "FPT" and r["month"] == "2025-01")
    assert (
        jan["decision_session"] == "2025-01-27"
        and jan["decision_at"] == "2025-01-27T16:00:00+07:00"
    )
    assert jan["label_window"] == [
        "2025-02-03",
        "2025-02-04",
        "2025-02-05",
        "2025-02-06",
        "2025-02-07",
    ]
    assert all(r["status"] == "scheduled" for r in rows)
    assert rows == fp.samples(protocol, list(reversed(sessions)))[0]


def test_purge_and_missing_months_are_recorded_not_dropped():
    protocol, _ = fp.load(ROOT)
    sessions = [
        d
        for d in weekdays(date(2023, 7, 1), date(2025, 12, 31))
        if d.strftime("%Y-%m") != "2024-03"
    ]
    rows, missing = fp.samples(protocol, sessions)
    assert missing == ["2024-03"]
    last = [r for r in rows if r["month"] == "2025-12"]
    assert {r["status"] for r in last} == {"label_window_unavailable"}
    packed = weekdays(date(2023, 7, 1), date(2024, 6, 28)) + weekdays(
        date(2024, 7, 1), date(2024, 7, 3)
    )
    packed += weekdays(date(2024, 8, 1), date(2025, 12, 31))
    rows, _ = fp.samples(protocol, packed)
    june = {r["status"] for r in rows if r["month"] == "2024-06"}
    assert june == {"purged_label_crosses_split"}


def test_labels_use_literal_bars_and_keep_unavailable_reasons():
    window = [date(2025, 2, d) for d in range(3, 8)]
    bars = {d: {"open": "100", "close": "100"} for d in window}
    bars[window[-1]] = {"open": "101", "close": "103.5"}
    assert fp.label(bars, window) == {"status": "available", "label": "UP", "return": "0.035"}
    flat = {**bars, window[-1]: {"open": "1", "close": "100"}}
    assert fp.label(flat, window)["label"] == "DOWN"
    assert (
        fp.label(bars, window, quarantined=[window[2]])["status"]
        == "missing_or_quarantined_bar_in_window"
    )
    assert (
        fp.label(bars, window, ex_dates=[window[1]])["status"]
        == "corporate_action_ex_date_in_window"
    )
    assert fp.label(bars, window[:4])["status"] == "fewer_than_five_sessions_after_decision"
    zero = {**bars, window[0]: {"open": "0", "close": "1"}}
    assert fp.label(zero, window)["status"] == "non_positive_entry_price"
