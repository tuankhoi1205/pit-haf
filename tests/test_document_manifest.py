import json
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

from pit_haf.ingestion.document_manifest import DocumentManifestError, load_document_manifest
from pit_haf.retrieval.temporal_store import TemporalDocumentStore

VN_TZ = ZoneInfo("Asia/Ho_Chi_Minh")
FPT_MANIFEST = Path(__file__).parents[1] / "data" / "documents" / "fpt_official_2024.jsonl"


def valid_record() -> dict:
    return {
        "document_id": "fpt-test",
        "version": 1,
        "ticker": "FPT",
        "title": "Tài liệu kiểm thử",
        "text": "Nội dung kiểm thử",
        "source": "FPT_CORPORATION_OFFICIAL",
        "event_time": "2024-01-01T00:00:00+07:00",
        "available_at": "2024-01-02T00:00:00+07:00",
        "retrieved_at": "2026-09-10T13:10:00+07:00",
        "source_url": "https://fpt.com/vi/nha-dau-tu",
        "availability_evidence": "publisher_date_plus_one_day",
        "is_synthetic": False,
    }


def write_manifest(path: Path, records: list[dict]) -> None:
    path.write_text(
        "\n".join(json.dumps(record, ensure_ascii=False) for record in records),
        encoding="utf-8",
    )


def test_checked_in_fpt_manifest_contains_only_official_real_records():
    documents = load_document_manifest(
        FPT_MANIFEST,
        allowed_hosts={"fpt.com"},
        expected_ticker="FPT",
    )

    assert len(documents) == 3
    assert all(document.source == "FPT_CORPORATION_OFFICIAL" for document in documents)
    assert all(document.source_url.startswith("https://fpt.com/") for document in documents)
    assert not any(document.is_synthetic for document in documents)


def test_real_fpt_corpus_excludes_q1_financial_report_before_publication():
    documents = load_document_manifest(FPT_MANIFEST, allowed_hosts={"fpt.com"})
    with TemporalDocumentStore() as store:
        for document in documents:
            store.add(document)
        audit = store.retrieve(
            "doanh thu lợi nhuận tăng trưởng AI",
            "FPT",
            datetime(2024, 4, 15, 16, 0, tzinfo=VN_TZ),
        )

    assert audit.total_candidates == 3
    assert audit.eligible_candidates == 2
    assert audit.excluded_future_candidates == 1
    assert "fpt-consolidated-fs-q1-2024" not in {
        result.document.document_id for result in audit.results
    }
    assert audit.passed


def test_loader_rejects_source_outside_allowlist(tmp_path: Path):
    record = valid_record()
    record["source_url"] = "https://example.com/unverified"
    manifest = tmp_path / "documents.jsonl"
    write_manifest(manifest, [record])

    with pytest.raises(DocumentManifestError, match="not allowed"):
        load_document_manifest(manifest, allowed_hosts={"fpt.com"})


def test_loader_rejects_duplicate_document_version(tmp_path: Path):
    record = valid_record()
    manifest = tmp_path / "documents.jsonl"
    write_manifest(manifest, [record, record])

    with pytest.raises(DocumentManifestError, match="duplicate document version"):
        load_document_manifest(manifest)


def test_loader_reports_invalid_json_line(tmp_path: Path):
    manifest = tmp_path / "documents.jsonl"
    manifest.write_text('{"broken":', encoding="utf-8")

    with pytest.raises(DocumentManifestError, match="Line 1: invalid JSON"):
        load_document_manifest(manifest)
