from datetime import datetime, timezone
from pathlib import Path

from pit_haf.ingestion.attachment_resolver import resolve_attachments
from pit_haf.ingestion.hose_catalog import HoseClient


def _selected(*, direct: bool) -> dict[str, object]:
    return {
        "document_id": "hose-media-1" if direct else "hose-news-1",
        "ticker": "FPT",
        "document_kind": "financial_report" if direct else "corporate_disclosure",
        "title": "FPT official document",
        "summary_text": "Summary",
        "available_at": "2024-04-23T10:52:27+00:00",
        "source_url": "https://www.hsx.vn/news/1",
        "file_url": "https://staticfile.hsx.vn/report.pdf" if direct else None,
        "attachment_catalog_url": (
            None if direct else "https://api.hsx.vn/m/api/v1/1/mediafiles/1/1"
        ),
        "selection_reasons": ["core_financial_report"] if direct else ["pit_top5_retrieval"],
        "decision_reference_count": 0 if direct else 3,
        "download_status": "direct_pdf_ready" if direct else "attachment_resolution_required",
    }


def _payload(items):
    return {
        "success": True,
        "data": {
            "list": items,
            "paging": {"totalCount": len(items), "totalPages": 1},
        },
    }


def test_resolver_keeps_direct_financial_pdf_without_network(tmp_path: Path) -> None:
    def forbidden(_url, _timeout):
        raise AssertionError("Direct PDF must not call attachment API")

    rows, actions = resolve_attachments(
        [_selected(direct=True)],
        cache_dir=tmp_path,
        client=HoseClient(transport=forbidden, delay_seconds=0),
    )

    assert len(rows) == 1
    assert rows[0]["resolution_status"] == "resolved"
    assert rows[0]["file_url"] == "https://staticfile.hsx.vn/report.pdf"
    assert actions["direct"] == 1


def test_resolver_uses_conservative_attachment_time_and_cache(tmp_path: Path) -> None:
    calls = 0
    later = int(datetime(2024, 4, 24, tzinfo=timezone.utc).timestamp())

    def transport(_url, _timeout):
        nonlocal calls
        calls += 1
        return _payload(
            [
                {
                    "fileName": "FPT attachment.pdf",
                    "filePath": "~/Uploads/News/fpt.pdf",
                    "fileType": "application/octetstream",
                    "publishDate": later,
                    "createdDate": later - 60,
                }
            ]
        )

    client = HoseClient(transport=transport, delay_seconds=0)
    first, first_actions = resolve_attachments(
        [_selected(direct=False)], cache_dir=tmp_path, client=client
    )
    second, second_actions = resolve_attachments(
        [_selected(direct=False)], cache_dir=tmp_path, client=client
    )

    assert calls == 1
    assert first == second
    assert first[0]["available_at"] == "2024-04-24T00:00:00+00:00"
    assert first[0]["file_url"] == "https://staticfile.hsx.vn/Uploads/News/fpt.pdf"
    assert first_actions["downloaded"] == 1
    assert second_actions["reused"] == 1


def test_empty_attachment_catalog_is_kept_as_metadata_only(tmp_path: Path) -> None:
    client = HoseClient(transport=lambda *_args: _payload([]), delay_seconds=0)

    rows, _ = resolve_attachments(
        [_selected(direct=False)], cache_dir=tmp_path, client=client
    )

    assert rows[0]["resolution_status"] == "metadata_only"
    assert rows[0]["file_url"] is None
