import json
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

from pit_haf.evaluation.pilot_retrieval import (
    load_catalog_documents,
    run_retrieval_pilot,
)
from pit_haf.retrieval.temporal_store import TemporalDocument


def document(identifier: str, ticker: str, available_at: str) -> TemporalDocument:
    timestamp = datetime.fromisoformat(available_at).replace(tzinfo=timezone.utc)
    return TemporalDocument(
        document_id=identifier,
        version=1,
        ticker=ticker,
        title="Kết quả kinh doanh doanh thu lợi nhuận",
        text="Báo cáo tài chính ghi nhận doanh thu và lợi nhuận.",
        source="HOSE official",
        event_time=timestamp,
        available_at=timestamp,
        retrieved_at=timestamp,
        source_url=f"https://www.hsx.vn/tin-tuc/{identifier}",
        availability_evidence="HOSE postedDate",
        is_synthetic=False,
    )


def test_pilot_time_gate_blocks_future_documents_that_naive_retrieval_uses() -> None:
    decisions = pd.DataFrame(
        [
            {
                "decision_id": "FPT-2023-01",
                "ticker": "FPT",
                "decision_at": "2023-01-31T00:00:00+07:00",
                "outcome_complete": True,
            },
            {
                "decision_id": "HPG-2023-01",
                "ticker": "HPG",
                "decision_at": "2023-01-31T00:00:00+07:00",
                "outcome_complete": True,
            },
        ]
    )
    documents = (
        document("fpt-old", "FPT", "2022-01-01T00:00:00"),
        document("fpt-future", "FPT", "2024-01-01T00:00:00"),
        document("hpg-old", "HPG", "2022-01-01T00:00:00"),
        document("hpg-future", "HPG", "2024-01-01T00:00:00"),
    )

    pilot, audit = run_retrieval_pilot(
        decisions=decisions,
        documents=documents,
        tickers=("FPT", "HPG"),
        query="doanh thu lợi nhuận",
        limit=1,
    )

    assert len(pilot) == 2
    assert audit["pit_passed"].all()
    assert audit["pit_excluded_future_candidates"].tolist() == [1, 1]
    assert audit["naive_topk_leaked_results"].tolist() == [1, 1]


def test_catalog_conversion_preserves_official_provenance(tmp_path: Path) -> None:
    path = tmp_path / "catalog.jsonl"
    record = {
        "document_id": "hose-news-100",
        "ticker": "FPT",
        "document_kind": "corporate_disclosure",
        "title": "FPT: Kết quả kinh doanh",
        "summary_text": "Doanh thu tăng.",
        "available_at": "2024-04-23T10:52:27+00:00",
        "source_url": "https://www.hsx.vn/tin-tuc/100",
    }
    path.write_text(json.dumps(record, ensure_ascii=False) + "\n", encoding="utf-8")

    documents = load_catalog_documents(path, tickers=("FPT",))

    assert len(documents) == 1
    assert documents[0].is_synthetic is False
    assert documents[0].ticker == "FPT"
    assert documents[0].source_url == "https://www.hsx.vn/tin-tuc/100"
    assert "Doanh thu tăng" in documents[0].text
