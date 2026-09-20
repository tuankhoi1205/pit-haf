from datetime import datetime, timezone

from pit_haf.ingestion.pdf_extraction import extract_pdf_snapshot, normalize_pdf_text
from pit_haf.ingestion.raw_snapshot import RawSnapshot
from pit_haf.retrieval.temporal_store import TemporalDocument


class FakePage:
    def __init__(self, text: str | None = None, error: Exception | None = None) -> None:
        self.text = text
        self.error = error

    def extract_text(self):
        if self.error:
            raise self.error
        return self.text


class FakeReader:
    is_encrypted = False

    def __init__(self, pages):
        self.pages = pages


def source_document() -> TemporalDocument:
    return TemporalDocument(
        document_id="hose-report",
        version=1,
        ticker="FPT",
        title="Báo cáo tài chính FPT",
        text="Metadata summary",
        source="HOSE_OFFICIAL_ATTACHMENT",
        event_time=datetime(2024, 4, 1, tzinfo=timezone.utc),
        available_at=datetime(2024, 4, 30, tzinfo=timezone.utc),
        retrieved_at=datetime(2026, 9, 1, tzinfo=timezone.utc),
        source_url="https://staticfile.hsx.vn/report.pdf",
        availability_evidence="HOSE timestamp",
        is_synthetic=False,
    )


def snapshot(tmp_path) -> RawSnapshot:
    blob = tmp_path / "report.pdf"
    blob.write_bytes(b"%PDF-fake")
    return RawSnapshot(
        document_id="hose-report",
        version=1,
        retrieved_at=datetime(2026, 9, 20, tzinfo=timezone.utc),
        content_type="application/pdf",
        content_validation="pdf_signature_present",
        byte_length=9,
        raw_sha256="a" * 64,
        source_url="https://staticfile.hsx.vn/report.pdf",
        final_url="https://staticfile.hsx.vn/report.pdf",
        blob_path=blob,
        metadata_path=tmp_path / "record.json",
    )


def test_normalize_pdf_text_collapses_layout_whitespace() -> None:
    assert normalize_pdf_text("  Doanh   thu \n\n lợi nhuận  ") == "Doanh thu\nlợi nhuận"


def test_extraction_preserves_page_and_point_in_time_provenance(tmp_path) -> None:
    first_page = " ".join(["Doanh thu tăng trưởng và lợi nhuận cải thiện."] * 12)
    reader = FakeReader([FakePage(first_page), FakePage("")])

    result = extract_pdf_snapshot(
        source_document(),
        snapshot(tmp_path),
        max_chunk_chars=200,
        reader_factory=lambda _path: reader,
    )

    assert result.status == "text_ready"
    assert result.page_count == 2
    assert result.text_page_count == 1
    assert result.text_page_ratio == 0.5
    assert result.chunks
    assert all(chunk.available_at == source_document().available_at for chunk in result.chunks)
    assert all(chunk.retrieved_at == snapshot(tmp_path).retrieved_at for chunk in result.chunks)
    assert all("page=1" in chunk.availability_evidence for chunk in result.chunks)
    assert all("trang 1" in chunk.title for chunk in result.chunks)
    assert all(not chunk.is_synthetic for chunk in result.chunks)


def test_extraction_marks_image_only_pdf_for_ocr(tmp_path) -> None:
    result = extract_pdf_snapshot(
        source_document(),
        snapshot(tmp_path),
        reader_factory=lambda _path: FakeReader([FakePage(""), FakePage(None)]),
    )

    assert result.status == "ocr_required"
    assert result.text_page_count == 0
    assert not result.chunks


def test_extraction_records_page_failure_without_losing_other_pages(tmp_path) -> None:
    text = "Nội dung có thể trích xuất " * 10
    result = extract_pdf_snapshot(
        source_document(),
        snapshot(tmp_path),
        reader_factory=lambda _path: FakeReader(
            [FakePage(text), FakePage(error=ValueError("broken stream"))]
        ),
    )

    assert result.status == "partial_text"
    assert result.page_error_count == 1
    assert "page 2: broken stream" in result.error
    assert result.chunks
