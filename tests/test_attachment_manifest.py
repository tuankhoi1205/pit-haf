import json
from pathlib import Path

import pytest

from pit_haf.ingestion.attachment_manifest import (
    AttachmentManifestError,
    build_snapshot_manifest,
)
from pit_haf.ingestion.document_manifest import load_document_manifest


def _resolved() -> dict[str, object]:
    return {
        "attachment_id": "hose-news-1__abc",
        "parent_document_id": "hose-news-1",
        "ticker": "FPT",
        "title": "FPT disclosure",
        "summary_text": "Lợi nhuận tăng.",
        "parent_available_at": "2024-04-23T10:00:00+00:00",
        "available_at": "2024-04-23T11:00:00+00:00",
        "file_name": "FPT attachment.pdf",
        "file_url": "https://staticfile.hsx.vn/attachment.pdf",
        "resolution_status": "resolved",
    }


def test_build_output_is_accepted_by_strict_document_loader(tmp_path: Path) -> None:
    resolved_path = tmp_path / "resolved.jsonl"
    resolved_path.write_text(json.dumps(_resolved()) + "\n", encoding="utf-8")

    records = build_snapshot_manifest(
        resolved_path, retrieved_at="2026-09-19T08:59:41+00:00"
    )
    manifest_path = tmp_path / "manifest.jsonl"
    manifest_path.write_text(json.dumps(records[0]) + "\n", encoding="utf-8")
    documents = load_document_manifest(
        manifest_path,
        allowed_hosts={"staticfile.hsx.vn"},
        expected_ticker="FPT",
    )

    assert len(documents) == 1
    assert documents[0].document_id == "hose-news-1__abc"
    assert documents[0].available_at.isoformat() == "2024-04-23T11:00:00+00:00"
    assert documents[0].is_synthetic is False


def test_manifest_rejects_unresolved_attachment(tmp_path: Path) -> None:
    record = _resolved()
    record["resolution_status"] = "metadata_only"
    path = tmp_path / "resolved.jsonl"
    path.write_text(json.dumps(record) + "\n", encoding="utf-8")

    with pytest.raises(AttachmentManifestError, match="not ready"):
        build_snapshot_manifest(path, retrieved_at="2026-09-19T08:59:41+00:00")
