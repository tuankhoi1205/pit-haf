import json

import pytest

from pit_haf.ingestion.download_plan import (
    DownloadPlanError,
    build_download_plan,
    load_resolved_attachments,
)


def attachment(
    document_id: str,
    *,
    reasons: list[str],
    references: int,
    ticker: str = "FPT",
    available_at: str = "2024-01-01T00:00:00+00:00",
) -> dict[str, object]:
    return {
        "attachment_id": document_id,
        "parent_document_id": f"parent-{document_id}",
        "ticker": ticker,
        "resolution_status": "resolved",
        "selection_reasons": reasons,
        "decision_reference_count": references,
        "document_kind": "financial_report",
        "available_at": available_at,
    }


def test_plan_prioritizes_decision_evidence_and_reference_count() -> None:
    plan = build_download_plan(
        [
            attachment("core", reasons=["core_financial_report"], references=0),
            attachment("pit-low", reasons=["pit_top5_retrieval"], references=2),
            attachment("pit-high", reasons=["pit_top5_retrieval"], references=9),
        ]
    )

    assert [row["document_id"] for row in plan] == ["pit-high", "pit-low", "core"]
    assert [row["download_order"] for row in plan] == [1, 2, 3]
    assert [row["priority_tier"] for row in plan] == [1, 1, 2]


def test_plan_tie_break_is_stable() -> None:
    later = attachment(
        "later",
        reasons=["pit_top5_retrieval"],
        references=3,
        available_at="2024-02-01T00:00:00+00:00",
    )
    earlier = attachment(
        "earlier",
        reasons=["pit_top5_retrieval"],
        references=3,
        available_at="2024-01-01T00:00:00+00:00",
    )

    first = build_download_plan([later, earlier])
    second = build_download_plan([earlier, later])

    assert first == second
    assert [row["document_id"] for row in first] == ["earlier", "later"]


def test_plan_rejects_duplicate_or_unresolved_attachment() -> None:
    row = attachment("duplicate", reasons=["core_financial_report"], references=0)
    with pytest.raises(DownloadPlanError, match="Duplicate attachment_id"):
        build_download_plan([row, row])

    unresolved = {**row, "attachment_id": "unresolved", "resolution_status": "error"}
    with pytest.raises(DownloadPlanError, match="is not resolved"):
        build_download_plan([unresolved])


def test_load_resolved_attachments_rejects_duplicate_jsonl(tmp_path) -> None:
    row = attachment("duplicate", reasons=["core_financial_report"], references=0)
    path = tmp_path / "resolved.jsonl"
    path.write_text(
        "\n".join(json.dumps(row) for _ in range(2)) + "\n", encoding="utf-8"
    )

    with pytest.raises(DownloadPlanError, match="Duplicate attachment_id"):
        load_resolved_attachments(path)
