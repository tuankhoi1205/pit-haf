import hashlib
import json
from dataclasses import replace
from datetime import datetime
from zoneinfo import ZoneInfo

import pytest

from pit_haf.ingestion.raw_snapshot import (
    DownloadedResource,
    RawSnapshotError,
    capture_document_snapshot,
    capture_document_snapshots,
    capture_snapshot_batch,
    load_existing_snapshot,
)
from pit_haf.retrieval.temporal_store import TemporalDocument

VN_TZ = ZoneInfo("Asia/Ho_Chi_Minh")


def document(source_url: str = "https://fpt.com/report.pdf") -> TemporalDocument:
    return TemporalDocument(
        document_id="fpt-report-2024",
        version=1,
        ticker="FPT",
        title="Báo cáo FPT",
        text="Bản tóm tắt đã kiểm chứng.",
        source="FPT_OFFICIAL",
        event_time=datetime(2024, 3, 31, tzinfo=VN_TZ),
        available_at=datetime(2024, 4, 23, tzinfo=VN_TZ),
        retrieved_at=datetime(2026, 9, 10, tzinfo=VN_TZ),
        source_url=source_url,
        availability_evidence="publisher date plus conservative one-day policy",
        is_synthetic=False,
    )


def fake_transport(
    content: bytes = b"%PDF-1.7\nraw source bytes",
    *,
    final_url: str = "https://fpt.com/report.pdf",
    content_type: str = "application/pdf",
    status_code: int = 200,
):
    def fetch(url, allowed_hosts, timeout_seconds, max_bytes):
        assert url == "https://fpt.com/report.pdf"
        assert allowed_hosts == frozenset({"fpt.com"})
        assert timeout_seconds == 30.0
        assert max_bytes == 30 * 1024 * 1024
        return DownloadedResource(
            final_url=final_url,
            status_code=status_code,
            headers={"Content-Type": content_type, "ETag": '"version-1"'},
            content=content,
        )

    return fetch


def test_capture_writes_exact_bytes_and_auditable_metadata(tmp_path):
    raw = b"%PDF-1.7\nraw source bytes"
    retrieved_at = datetime(2026, 9, 11, 8, 30, tzinfo=VN_TZ)

    snapshot = capture_document_snapshot(
        document(),
        tmp_path,
        allowed_hosts={"fpt.com"},
        retrieved_at=retrieved_at,
        transport=fake_transport(raw),
    )

    expected_hash = hashlib.sha256(raw).hexdigest()
    assert snapshot.raw_sha256 == expected_hash
    assert snapshot.content_validation == "pdf_signature_present"
    assert snapshot.blob_path.read_bytes() == raw
    metadata = json.loads(snapshot.metadata_path.read_text(encoding="utf-8"))
    assert metadata["raw_sha256"] == expected_hash
    assert metadata["content_validation"] == "pdf_signature_present"
    assert metadata["manifest_content_hash"] == document().content_hash
    assert metadata["retrieved_at"] == "2026-09-11T01:30:00+00:00"
    assert metadata["available_at"] == document().available_at.isoformat()
    assert metadata["blob_path"].endswith(f"{expected_hash}.pdf")
    assert metadata["etag"] == '"version-1"'


def test_capture_rejects_source_outside_allowlist_before_network(tmp_path):
    called = False

    def transport(*_args):
        nonlocal called
        called = True
        raise AssertionError("transport must not be called")

    with pytest.raises(RawSnapshotError, match="is not allowed"):
        capture_document_snapshot(
            document("https://attacker.example/report.pdf"),
            tmp_path,
            allowed_hosts={"fpt.com"},
            transport=transport,
        )
    assert not called


def test_capture_rejects_redirect_outside_allowlist(tmp_path):
    with pytest.raises(RawSnapshotError, match="is not allowed"):
        capture_document_snapshot(
            document(),
            tmp_path,
            allowed_hosts={"fpt.com"},
            transport=fake_transport(final_url="https://cdn.example/report.pdf"),
        )


@pytest.mark.parametrize(
    ("content_type", "content", "message"),
    [
        ("application/json", b"{}", "Unsupported snapshot Content-Type"),
        ("application/pdf", b"", "empty body"),
    ],
)
def test_capture_rejects_unsupported_or_empty_body(tmp_path, content_type, content, message):
    with pytest.raises(RawSnapshotError, match=message):
        capture_document_snapshot(
            document(),
            tmp_path,
            allowed_hosts={"fpt.com"},
            transport=fake_transport(content, content_type=content_type),
        )


def test_capture_rejects_html_without_manifest_title(tmp_path):
    with pytest.raises(RawSnapshotError, match="does not contain the expected title"):
        capture_document_snapshot(
            document(),
            tmp_path,
            allowed_hosts={"fpt.com"},
            transport=fake_transport(
                b"<!DOCTYPE html><html><title>Wrong document</title></html>",
                content_type="text/html; charset=utf-8",
            ),
        )


def test_capture_accepts_html_with_manifest_title(tmp_path):
    snapshot = capture_document_snapshot(
        document(),
        tmp_path,
        allowed_hosts={"fpt.com"},
        transport=fake_transport(
            "<!DOCTYPE html><title>Báo cáo FPT</title>".encode(),
            content_type="text/html; charset=utf-8",
        ),
    )

    assert snapshot.content_type == "text/html"
    assert snapshot.content_validation == "manifest_title_present"
    assert snapshot.blob_path.suffix == ".html"


def test_capture_rejects_body_over_size_limit(tmp_path):
    with pytest.raises(RawSnapshotError, match="limit is 4"):
        capture_document_snapshot(
            document(),
            tmp_path,
            allowed_hosts={"fpt.com"},
            max_bytes=4,
            transport=lambda *_args: DownloadedResource(
                final_url="https://fpt.com/report.pdf",
                status_code=200,
                headers={"Content-Type": "application/pdf"},
                content=b"12345",
            ),
        )


def test_changed_source_creates_new_blob_without_overwriting_old_one(tmp_path):
    first_raw = b"%PDF-1.7\nfirst"
    second_raw = b"%PDF-1.7\nsecond"
    first = capture_document_snapshot(
        document(),
        tmp_path,
        allowed_hosts={"fpt.com"},
        retrieved_at=datetime(2026, 9, 11, 1, tzinfo=VN_TZ),
        transport=fake_transport(first_raw),
    )
    second = capture_document_snapshot(
        document(),
        tmp_path,
        allowed_hosts={"fpt.com"},
        retrieved_at=datetime(2026, 9, 11, 2, tzinfo=VN_TZ),
        transport=fake_transport(second_raw),
    )

    assert first.blob_path != second.blob_path
    assert first.blob_path.read_bytes() == first_raw
    assert second.blob_path.read_bytes() == second_raw
    assert first.metadata_path.exists()
    assert second.metadata_path.exists()


def test_batch_uses_one_retrieval_timestamp(tmp_path):
    source = document()
    second = replace(source, document_id="fpt-report-2024-part-2")
    retrieved_at = datetime(2026, 9, 11, 9, tzinfo=VN_TZ)

    snapshots = capture_document_snapshots(
        [source, second],
        tmp_path,
        allowed_hosts={"fpt.com"},
        retrieved_at=retrieved_at,
        transport=fake_transport(),
    )

    assert len(snapshots) == 2
    assert {snapshot.retrieved_at for snapshot in snapshots} == {
        datetime(2026, 9, 11, 2, tzinfo=ZoneInfo("UTC"))
    }


def test_existing_snapshot_is_verified_and_reused_without_network(tmp_path):
    source = document()
    captured = capture_document_snapshot(
        source,
        tmp_path,
        allowed_hosts={"fpt.com"},
        transport=fake_transport(),
    )

    existing = load_existing_snapshot(
        source,
        tmp_path,
        allowed_hosts={"fpt.com"},
    )
    batch = capture_snapshot_batch(
        [source],
        tmp_path,
        allowed_hosts={"fpt.com"},
        transport=lambda *_args: pytest.fail("verified snapshot must not be downloaded"),
    )

    assert existing is not None
    assert existing.raw_sha256 == captured.raw_sha256
    assert [snapshot.document_id for snapshot in batch.reused] == [source.document_id]
    assert not batch.captured
    assert batch.new_bytes == 0


def test_tampered_existing_snapshot_is_failure_instead_of_redownload(tmp_path):
    source = document()
    snapshot = capture_document_snapshot(
        source,
        tmp_path,
        allowed_hosts={"fpt.com"},
        transport=fake_transport(),
    )
    tampered = bytearray(snapshot.blob_path.read_bytes())
    tampered[-1] ^= 1
    snapshot.blob_path.write_bytes(tampered)

    batch = capture_snapshot_batch(
        [source],
        tmp_path,
        allowed_hosts={"fpt.com"},
        transport=lambda *_args: pytest.fail("tampered snapshot must be reported"),
    )

    assert not batch.captured
    assert not batch.reused
    assert len(batch.failures) == 1
    assert "SHA-256 mismatch" in batch.failures[0].error


def test_soft_quota_defers_documents_after_one_new_file(tmp_path):
    first = document()
    second = replace(first, document_id="second")

    batch = capture_snapshot_batch(
        [first, second],
        tmp_path,
        allowed_hosts={"fpt.com"},
        max_total_bytes=6,
        transport=lambda *_args: DownloadedResource(
            final_url="https://fpt.com/report.pdf",
            status_code=200,
            headers={"Content-Type": "application/pdf"},
            content=b"%PDF-x",
        ),
    )

    assert [snapshot.document_id for snapshot in batch.captured] == [first.document_id]
    assert batch.new_bytes == 6
    assert batch.deferred_document_ids == (second.document_id,)


def test_reused_file_does_not_consume_batch_quota(tmp_path):
    first = document()
    second = replace(first, document_id="second")
    capture_document_snapshot(
        first,
        tmp_path,
        allowed_hosts={"fpt.com"},
        transport=fake_transport(),
    )

    batch = capture_snapshot_batch(
        [first, second],
        tmp_path,
        allowed_hosts={"fpt.com"},
        max_total_bytes=6,
        transport=lambda *_args: DownloadedResource(
            final_url="https://fpt.com/report.pdf",
            status_code=200,
            headers={"Content-Type": "application/pdf"},
            content=b"%PDF-x",
        ),
    )

    assert [snapshot.document_id for snapshot in batch.reused] == [first.document_id]
    assert [snapshot.document_id for snapshot in batch.captured] == [second.document_id]
    assert batch.new_bytes == 6
    assert not batch.deferred_document_ids
