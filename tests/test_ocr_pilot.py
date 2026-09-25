from datetime import datetime, timezone
from types import SimpleNamespace

import numpy as np

from pit_haf.ingestion.ocr_pilot import (
    _edit_distance,
    recognize_page,
    suspicious_character_count,
)
from pit_haf.retrieval.temporal_store import TemporalDocument


def document() -> TemporalDocument:
    return TemporalDocument(
        document_id="hose-scan",
        version=1,
        ticker="FPT",
        title="Công bố FPT",
        text="Metadata",
        source="HOSE_OFFICIAL_ATTACHMENT",
        event_time=datetime(2024, 1, 1, tzinfo=timezone.utc),
        available_at=datetime(2024, 1, 2, tzinfo=timezone.utc),
        retrieved_at=datetime(2026, 9, 1, tzinfo=timezone.utc),
        source_url="https://staticfile.hsx.vn/scan.pdf",
        availability_evidence="HOSE timestamp",
        is_synthetic=False,
    )


def test_edit_distance_handles_characters_and_words() -> None:
    assert _edit_distance("kitten", "sitting") == 3
    assert _edit_distance(["doanh", "thu"], ["doanh", "số"]) == 1


def test_suspicious_characters_exclude_valid_vietnamese() -> None:
    assert suspicious_character_count("Đầu tư và phát triển Việt Nam") == 0
    assert suspicious_character_count("Sō Giao dịch β") == 2


def test_recognize_page_preserves_time_and_blocks_production_admission() -> None:
    output = SimpleNamespace(
        txts=["Doanh thu tăng", "dòng điểm thấp", "Lợi nhuận cải thiện"],
        scores=[0.98, 0.2, 0.93],
    )
    retrieved_at = datetime(2026, 9, 25, tzinfo=timezone.utc)

    page = recognize_page(
        np.zeros((20, 20, 3), dtype=np.uint8),
        document(),
        page_number=2,
        raw_sha256="a" * 64,
        retrieved_at=retrieved_at,
        engine=lambda _image: output,
        min_line_score=0.5,
    )

    assert page.status == "review_required"
    assert "dòng điểm thấp" not in page.accepted_text
    assert page.chunks
    assert all(chunk.available_at == document().available_at for chunk in page.chunks)
    assert all(chunk.retrieved_at == retrieved_at for chunk in page.chunks)
    assert all("review_status=not_approved" in chunk.availability_evidence for chunk in page.chunks)
    assert all(chunk.source == "HOSE_OFFICIAL_PDF_OCR_PILOT" for chunk in page.chunks)


def test_recognize_page_records_engine_failure() -> None:
    page = recognize_page(
        np.zeros((20, 20, 3), dtype=np.uint8),
        document(),
        page_number=1,
        raw_sha256="a" * 64,
        retrieved_at=datetime(2026, 9, 25, tzinfo=timezone.utc),
        engine=lambda _image: (_ for _ in ()).throw(RuntimeError("engine failed")),
    )

    assert page.status == "error"
    assert page.error == "engine failed"
    assert not page.chunks
