import json
from datetime import date, datetime, timezone
from pathlib import Path

import pandas as pd

from pit_haf.data.vn30_universe import load_membership_history
from pit_haf.evaluation.decision_points import (
    CatalogIndex,
    generate_decision_points,
    load_catalog_index,
    write_decision_schedule,
)

ROOT = Path(__file__).resolve().parents[1]
UNIVERSE = ROOT / "data" / "universe" / "vn30_membership_history.csv"


def test_schedule_uses_historical_membership_and_marks_future_completeness() -> None:
    sessions = tuple(timestamp.date() for timestamp in pd.bdate_range("2022-07-01", "2022-10-31"))
    document_time = datetime(2022, 7, 15, tzinfo=timezone.utc)
    catalog = CatalogIndex(
        all_times={"FPT": (document_time,)},
        times_by_kind={("FPT", "corporate_disclosure"): (document_time,)},
    )

    frame = generate_decision_points(
        records=load_membership_history(UNIVERSE),
        sessions=sessions,
        catalog_index=catalog,
        start=date(2022, 7, 1),
        end=date(2022, 10, 31),
    )

    assert len(frame) == 120
    assert int(frame["outcome_complete"].sum()) == 90
    july = frame.loc[frame["signal_session"] == "2022-07-29"]
    august = frame.loc[frame["signal_session"] == "2022-08-31"]
    assert "PNJ" in set(july["ticker"])
    assert "VIB" not in set(july["ticker"])
    assert "VIB" in set(august["ticker"])
    assert "PNJ" not in set(august["ticker"])
    fpt = july.loc[july["ticker"] == "FPT"].iloc[0]
    assert fpt["decision_at"] == "2022-07-30T00:00:00+07:00"
    assert fpt["eligible_documents_total"] == 1
    assert fpt["execution_session"] == "2022-08-01"


def test_catalog_loader_rejects_duplicates_and_indexes_aware_times(tmp_path: Path) -> None:
    path = tmp_path / "catalog.jsonl"
    record = {
        "document_id": "doc-1",
        "ticker": "FPT",
        "document_kind": "financial_report",
        "available_at": "2024-04-23T10:52:27+00:00",
    }
    path.write_text(json.dumps(record) + "\n", encoding="utf-8")

    index = load_catalog_index(path)

    assert index.all_times["FPT"] == (
        datetime(2024, 4, 23, 10, 52, 27, tzinfo=timezone.utc),
    )


def test_writer_records_that_price_labels_are_not_materialized(tmp_path: Path) -> None:
    sessions = tuple(timestamp.date() for timestamp in pd.bdate_range("2022-07-01", "2022-08-31"))
    frame = generate_decision_points(
        records=load_membership_history(UNIVERSE),
        sessions=sessions,
        catalog_index=CatalogIndex(all_times={}, times_by_kind={}),
        start=date(2022, 7, 1),
        end=date(2022, 8, 31),
    )
    inputs = []
    for name in ("universe.csv", "market.csv", "catalog.jsonl"):
        path = tmp_path / name
        path.write_text(name, encoding="utf-8")
        inputs.append(path)

    summary = write_decision_schedule(
        frame,
        output_path=tmp_path / "decisions.csv",
        summary_path=tmp_path / "summary.json",
        universe_path=inputs[0],
        market_path=inputs[1],
        catalog_path=inputs[2],
    )

    assert summary["labels_materialized"] is False
    assert summary["decision_point_count"] == 60
    assert summary["incomplete_future_window_count"] == 30
