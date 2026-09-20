import hashlib
import json
from datetime import datetime, timezone

from pit_haf.ingestion.raw_snapshot import DownloadedResource, capture_document_snapshot
from pit_haf.ingestion.snapshot_inventory import build_snapshot_inventory
from pit_haf.retrieval.temporal_store import TemporalDocument


def _document(document_id: str) -> TemporalDocument:
    return TemporalDocument(
        document_id=document_id,
        version=1,
        ticker="FPT",
        title="FPT report",
        text="Official report",
        source="HOSE_OFFICIAL_ATTACHMENT",
        event_time=datetime(2024, 1, 1, tzinfo=timezone.utc),
        available_at=datetime(2024, 1, 2, tzinfo=timezone.utc),
        retrieved_at=datetime(2025, 1, 1, tzinfo=timezone.utc),
        source_url="https://staticfile.hsx.vn/report.pdf",
        availability_evidence="HOSE timestamp",
        is_synthetic=False,
    )


def test_inventory_distinguishes_captured_and_pending(tmp_path) -> None:
    raw = b"%PDF-1.7\nreport"
    document = _document("captured")
    capture_document_snapshot(
        document,
        tmp_path,
        allowed_hosts={"staticfile.hsx.vn"},
        retrieved_at=datetime(2026, 1, 1, tzinfo=timezone.utc),
        transport=lambda *_args: DownloadedResource(
            final_url=document.source_url or "",
            status_code=200,
            headers={"Content-Type": "application/pdf"},
            content=raw,
        ),
    )

    inventory = build_snapshot_inventory(
        [document, _document("pending")], tmp_path
    ).set_index("document_id")

    assert inventory.loc["captured", "status"] == "captured"
    assert inventory.loc["captured", "raw_sha256"] == hashlib.sha256(raw).hexdigest()
    assert inventory.loc["pending", "status"] == "pending"


def test_inventory_reports_tampered_metadata(tmp_path) -> None:
    document = _document("captured")
    snapshot = capture_document_snapshot(
        document,
        tmp_path,
        allowed_hosts={"staticfile.hsx.vn"},
        transport=lambda *_args: DownloadedResource(
            final_url=document.source_url or "",
            status_code=200,
            headers={"Content-Type": "application/pdf"},
            content=b"%PDF-1.7\nreport",
        ),
    )
    metadata = json.loads(snapshot.metadata_path.read_text(encoding="utf-8"))
    metadata["manifest_content_hash"] = "0" * 64
    snapshot.metadata_path.write_text(json.dumps(metadata), encoding="utf-8")

    row = build_snapshot_inventory([document], tmp_path).iloc[0]

    assert row["status"] == "error"
    assert "manifest content hash mismatch" in row["error"]
