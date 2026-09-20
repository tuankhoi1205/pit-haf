import json
from datetime import date, datetime, timezone
from pathlib import Path

from pit_haf.ingestion.hose_catalog import (
    HoseClient,
    build_catalog,
    html_to_text,
    normalize_snapshot,
)


def unix(value: str) -> int:
    return int(datetime.fromisoformat(value).replace(tzinfo=timezone.utc).timestamp())


def snapshot() -> dict:
    return {
        "schema_version": 1,
        "ticker": "FPT",
        "security": {"id": 2129, "code": "FPT", "name": "FPT Corp"},
        "news": [
            {
                "id": 100,
                "title": "FPT: Công bố kết quả kinh doanh",
                "summary": "<p>Lợi nhuận <strong>tăng</strong>.</p>",
                "postedDate": unix("2024-04-23T10:52:00"),
            },
            {
                "id": 101,
                "title": "VFS: Bản ghi bị gán nhầm ID",
                "summary": "<p>Không thuộc FPT.</p>",
                "postedDate": unix("2024-04-23T10:53:00"),
            },
        ],
        "media": {
            "5": [
                {
                    "fileName": "20240423 - FPT - BCTC hop nhat Quy 1.pdf",
                    "filePath": "~/Uploads/UploadDocuments/100/fpt-q1.pdf",
                    "publishDate": unix("2024-04-22T00:00:00"),
                    "createdDate": unix("2024-04-23T10:52:27"),
                    "time": "01.2024",
                    "type": "Quý",
                },
                {
                    "fileName": "20240419 - VFS - BCTC Quy 1.pdf",
                    "filePath": "~/Uploads/UploadDocuments/101/vfs-q1.pdf",
                    "publishDate": unix("2024-04-19T00:00:00"),
                    "createdDate": unix("2024-04-19T08:31:41"),
                    "time": "01.2024",
                    "type": "Quý",
                },
            ],
            "6": [],
        },
        "source_urls": {},
        "retrieved_at": "2026-09-19T00:00:00+00:00",
    }


def test_normalization_uses_exchange_time_and_rejects_cross_company_records() -> None:
    records, counts = normalize_snapshot(
        snapshot(), start=date(2022, 1, 1), end=date(2025, 12, 31)
    )

    assert html_to_text("<p>Lợi nhuận <strong>tăng</strong>.</p>") == "Lợi nhuận tăng ."
    assert len(records) == 2
    assert {record["document_kind"] for record in records} == {
        "corporate_disclosure",
        "financial_report",
    }
    financial = next(record for record in records if record["document_kind"] == "financial_report")
    assert financial["available_at"] == "2024-04-23T10:52:27+00:00"
    assert financial["file_url"] == (
        "https://staticfile.hsx.vn/Uploads/UploadDocuments/100/fpt-q1.pdf"
    )
    assert counts["excluded_identity_mismatch"] == 2


def test_client_collects_every_page_and_checks_total_count() -> None:
    calls: list[str] = []

    def transport(url: str, _timeout: float) -> dict:
        calls.append(url)
        page = 2 if "pageIndex=2" in url else 1
        return {
            "success": True,
            "data": {
                "list": [{"id": page}],
                "paging": {"totalCount": 2, "totalPages": 2},
            },
        }

    client = HoseClient(transport=transport, delay_seconds=0)
    items, source_urls = client.paged_list("https://api.hsx.vn/example", page_size=1)

    assert items == [{"id": 1}, {"id": 2}]
    assert calls == list(source_urls)


def test_build_catalog_reuses_snapshot_and_writes_auditable_summary(tmp_path: Path) -> None:
    cache_dir = tmp_path / "cache"
    cache_dir.mkdir()
    (cache_dir / "FPT.json").write_text(
        json.dumps(snapshot(), ensure_ascii=False), encoding="utf-8"
    )

    def forbidden_transport(_url: str, _timeout: float) -> dict:
        raise AssertionError("Cached build must not use the network")

    output = tmp_path / "catalog.jsonl"
    summary_path = tmp_path / "summary.json"
    summary = build_catalog(
        tickers=("FPT",),
        start=date(2022, 1, 1),
        end=date(2025, 12, 31),
        cache_dir=cache_dir,
        output_path=output,
        summary_path=summary_path,
        client=HoseClient(transport=forbidden_transport, delay_seconds=0),
    )

    lines = [json.loads(line) for line in output.read_text(encoding="utf-8").splitlines()]
    assert len(lines) == 2
    assert summary["document_count"] == 2
    assert summary["identity_mismatches_excluded"] == 2
    assert summary["ticker_summaries"]["FPT"]["cache_action"] == "reused"
    assert summary_path.is_file()
