import json
from datetime import datetime
from zoneinfo import ZoneInfo

import pytest

from pit_haf.ingestion.raw_corpus import (
    RawCorpusError,
    RawCorpusMissingError,
    build_raw_snapshot_corpus,
    extract_fpt_article_text,
    split_retrieval_chunks,
)
from pit_haf.ingestion.raw_snapshot import DownloadedResource, capture_document_snapshot
from pit_haf.retrieval.temporal_store import TemporalDocument

VN_TZ = ZoneInfo("Asia/Ho_Chi_Minh")


def source_document() -> TemporalDocument:
    return TemporalDocument(
        document_id="fpt-article",
        version=1,
        ticker="FPT",
        title="Kết quả kinh doanh FPT",
        text="Bản tóm tắt cũ.",
        source="FPT_CORPORATION_OFFICIAL",
        event_time=datetime(2024, 3, 31, tzinfo=VN_TZ),
        available_at=datetime(2024, 4, 23, tzinfo=VN_TZ),
        retrieved_at=datetime(2026, 9, 10, tzinfo=VN_TZ),
        source_url="https://fpt.com/vi/tin-tuc/ket-qua-fpt",
        availability_evidence="publisher_date_plus_one_day",
        is_synthetic=False,
    )


def html(body: str, *, latest_news: str = "Tin tương lai năm 2026") -> bytes:
    return (
        "<!DOCTYPE html><html><head>"
        "<title>Kết quả kinh doanh FPT</title>"
        "</head><body>"
        f"<nav>{latest_news}</nav>"
        '<article><div class="article-body">'
        f"{body}"
        "<div>Chia sẻ bài viết Chia sẻ</div>"
        f"<section><h2>Tin Mới Nhất</h2><p>{latest_news}</p></section>"
        "</div></article>"
        f"<aside>{latest_news}</aside>"
        "</body></html>"
    ).encode()


def transport(content: bytes):
    return lambda *_args: DownloadedResource(
        final_url="https://fpt.com/vi/tin-tuc/ket-qua-fpt",
        status_code=200,
        headers={"Content-Type": "text/html; charset=utf-8"},
        content=content,
    )


def capture(raw_root, content: bytes, retrieved_at: datetime):
    return capture_document_snapshot(
        source_document(),
        raw_root,
        allowed_hosts={"fpt.com"},
        retrieved_at=retrieved_at,
        transport=transport(content),
    )


def test_article_extractor_excludes_navigation_scripts_and_related_news():
    raw = html(
        "<h2>Kết quả quý I</h2>"
        "<p>Doanh thu tăng 20%.</p>"
        "<script>Tin tương lai trong script</script>"
        "<p>Lợi nhuận tăng 19%.</p>"
    )

    extracted = extract_fpt_article_text(raw)

    assert "Kết quả quý I" in extracted
    assert "Doanh thu tăng 20%." in extracted
    assert "Lợi nhuận tăng 19%." in extracted
    assert "Chia sẻ bài viết" not in extracted
    assert "Tin Mới Nhất" not in extracted
    assert "2026" not in extracted
    assert "trong script" not in extracted


def test_build_uses_latest_verified_snapshot_and_preserves_available_at(tmp_path):
    capture(
        tmp_path,
        html("<p>Nội dung snapshot cũ.</p>"),
        datetime(2026, 9, 10, 8, tzinfo=VN_TZ),
    )
    latest = capture(
        tmp_path,
        html("<p>Doanh thu tăng.</p><p>Lợi nhuận cải thiện.</p>"),
        datetime(2026, 9, 11, 8, tzinfo=VN_TZ),
    )

    corpus = build_raw_snapshot_corpus([source_document()], tmp_path)

    assert len(corpus.sources) == 1
    assert corpus.sources[0].raw_sha256 == latest.raw_sha256
    assert corpus.sources[0].chunk_count == len(corpus.documents)
    assert all(document.available_at == source_document().available_at for document in corpus.documents)
    assert all(document.retrieved_at == latest.retrieved_at for document in corpus.documents)
    combined = " ".join(document.text for document in corpus.documents)
    assert "Doanh thu tăng" in combined
    assert "snapshot cũ" not in combined


def test_build_rejects_tampered_snapshot_blob(tmp_path):
    snapshot = capture(
        tmp_path,
        html("<p>Doanh thu tăng.</p>"),
        datetime(2026, 9, 11, 8, tzinfo=VN_TZ),
    )
    snapshot.blob_path.write_bytes(b"tampered")

    with pytest.raises(RawCorpusError, match="byte length mismatch|SHA-256 mismatch"):
        build_raw_snapshot_corpus([source_document()], tmp_path)


def test_build_rejects_metadata_for_a_different_manifest_version(tmp_path):
    snapshot = capture(
        tmp_path,
        html("<p>Doanh thu tăng.</p>"),
        datetime(2026, 9, 11, 8, tzinfo=VN_TZ),
    )
    metadata = json.loads(snapshot.metadata_path.read_text(encoding="utf-8"))
    metadata["manifest_content_hash"] = "0" * 64
    snapshot.metadata_path.write_text(json.dumps(metadata), encoding="utf-8")

    with pytest.raises(RawCorpusError, match="manifest hash mismatch"):
        build_raw_snapshot_corpus([source_document()], tmp_path)


def test_build_reports_missing_snapshot(tmp_path):
    with pytest.raises(RawCorpusMissingError, match="No raw snapshot record"):
        build_raw_snapshot_corpus([source_document()], tmp_path)


def test_chunker_is_deterministic_and_respects_size_limit():
    text = "\n\n".join(
        [
            "Đoạn thứ nhất có dữ liệu doanh thu.",
            " ".join(["lợi_nhuận"] * 80),
            "Đoạn cuối cùng trình bày rủi ro.",
        ]
    )

    first = split_retrieval_chunks(text, max_chars=120)
    second = split_retrieval_chunks(text, max_chars=120)

    assert first == second
    assert all(0 < len(chunk) <= 120 for chunk in first)
    assert "Đoạn thứ nhất" in first[0]
