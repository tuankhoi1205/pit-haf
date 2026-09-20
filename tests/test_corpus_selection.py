from collections import Counter
from pathlib import Path

import pandas as pd
import pytest

from pit_haf.ingestion.corpus_selection import (
    CorpusSelectionError,
    is_core_financial_report,
    load_retrieval_references,
    select_corpus,
)


def _record(
    document_id: str,
    *,
    kind: str,
    title: str,
    ticker: str = "FPT",
) -> dict[str, object]:
    financial = kind == "financial_report"
    return {
        "document_id": document_id,
        "ticker": ticker,
        "document_kind": kind,
        "title": title,
        "summary_text": "Official summary",
        "available_at": "2024-04-23T10:52:27+00:00",
        "source_url": "https://staticfile.hsx.vn/report.pdf" if financial else "https://www.hsx.vn/news/1",
        "file_url": "https://staticfile.hsx.vn/report.pdf" if financial else None,
        "attachment_catalog_url": None if financial else "https://api.hsx.vn/media/1",
        "report_type": "Quý" if financial else None,
        "report_period": "01.2024" if financial else None,
        "source_snapshot_sha256": "a" * 64,
    }


@pytest.mark.parametrize(
    ("title", "expected"),
    [
        ("FPT - BCTC hợp nhất quý 1", True),
        ("BCM - BCTC tổng hợp quý 1", True),
        ("LPB - Báo cáo tài chính quý 1", True),
        ("FPT - BCTC riêng quý 1", False),
        ("FPT - BCTC công ty mẹ quý 1", False),
        ("BID - BCTC RL quý 1", False),
    ],
)
def test_core_financial_classifier(title: str, expected: bool) -> None:
    assert (
        is_core_financial_report(_record("report", kind="financial_report", title=title))
        is expected
    )


def test_selection_unions_core_reports_with_pit_references() -> None:
    catalog = {
        "core": _record("core", kind="financial_report", title="BCTC hợp nhất"),
        "parent": _record("parent", kind="financial_report", title="BCTC công ty mẹ"),
        "news": _record("news", kind="corporate_disclosure", title="Kết quả kinh doanh"),
        "unused": _record("unused", kind="corporate_disclosure", title="Thông báo khác"),
    }

    selected = select_corpus(catalog, retrieval_references=Counter({"news": 3}))

    by_id = {record["document_id"]: record for record in selected}
    assert set(by_id) == {"core", "news"}
    assert by_id["core"]["selection_reasons"] == ["core_financial_report"]
    assert by_id["core"]["download_status"] == "direct_pdf_ready"
    assert by_id["news"]["decision_reference_count"] == 3
    assert by_id["news"]["download_status"] == "attachment_resolution_required"


def test_top_retrieval_can_reinclude_parent_report() -> None:
    catalog = {
        "parent": _record("parent", kind="financial_report", title="BCTC riêng")
    }

    selected = select_corpus(catalog, retrieval_references={"parent": 1})

    assert selected[0]["selection_reasons"] == ["pit_top5_retrieval"]


def test_selection_rejects_unknown_retrieval_document() -> None:
    with pytest.raises(CorpusSelectionError, match="unknown document"):
        select_corpus({}, retrieval_references={"missing": 1})


def test_retrieval_reference_loader_requires_pit_pass(tmp_path: Path) -> None:
    path = tmp_path / "audit.csv"
    pd.DataFrame(
        [
            {
                "decision_id": "d1",
                "pit_passed": "True",
                "pit_top_document_ids": "doc-1|doc-2",
            },
            {
                "decision_id": "d2",
                "pit_passed": "True",
                "pit_top_document_ids": "doc-1",
            },
        ]
    ).to_csv(path, index=False)

    references, decision_count, covered = load_retrieval_references(path)

    assert references == Counter({"doc-1": 2, "doc-2": 1})
    assert decision_count == 2
    assert covered == 2
