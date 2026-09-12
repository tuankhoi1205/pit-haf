from datetime import datetime
from zoneinfo import ZoneInfo

import pytest

from pit_haf.retrieval.temporal_store import TemporalDocument, TemporalDocumentStore

VN_TZ = ZoneInfo("Asia/Ho_Chi_Minh")


def at(value: str) -> datetime:
    return datetime.fromisoformat(value).replace(tzinfo=VN_TZ)


def document(
    document_id: str,
    title: str,
    text: str,
    available_at: str,
    *,
    version: int = 1,
) -> TemporalDocument:
    available = at(available_at)
    return TemporalDocument(
        document_id=document_id,
        version=version,
        ticker="fpt",
        title=title,
        text=text,
        source="TEST_FIXTURE",
        event_time=at("2024-03-31T23:59:00"),
        available_at=available,
        retrieved_at=available,
        is_synthetic=True,
    )


def test_future_document_is_filtered_before_ranking_even_when_highly_relevant():
    past = document(
        "past",
        "Báo cáo quý I",
        "Lợi nhuận tăng trưởng nhờ hoạt động kinh doanh cốt lõi.",
        "2024-04-20T08:00:00",
    )
    future = document(
        "future",
        "AI data center và lợi nhuận tăng trưởng tăng trưởng tăng trưởng",
        "Tin tương lai khớp hoàn hảo với truy vấn AI data center lợi nhuận.",
        "2024-07-20T08:00:00",
    )

    with TemporalDocumentStore() as store:
        store.add(past)
        store.add(future)
        audit = store.retrieve(
            "AI data center lợi nhuận tăng trưởng",
            "FPT",
            at("2024-06-30T16:00:00"),
        )

    assert [result.document.document_id for result in audit.results] == ["past"]
    assert audit.total_candidates == 2
    assert audit.eligible_candidates == 1
    assert audit.excluded_future_candidates == 1
    assert audit.passed
    assert audit.results[0].document.availability_evidence == "unspecified"


def test_naive_control_exposes_future_document_that_pit_retrieval_blocks():
    past = document(
        "past",
        "Kế hoạch lợi nhuận",
        "Lợi nhuận tăng trưởng từ hoạt động cốt lõi.",
        "2024-04-20T08:00:00",
    )
    future = document(
        "future",
        "AI data center lợi nhuận tăng trưởng",
        "Kết quả tương lai khớp AI data center lợi nhuận tăng trưởng.",
        "2024-07-20T08:00:00",
    )

    with TemporalDocumentStore() as store:
        store.add(past)
        store.add(future)
        pit = store.retrieve(
            "AI data center lợi nhuận tăng trưởng",
            "FPT",
            at("2024-06-30T16:00:00"),
        )
        naive = store.retrieve_without_time_gate(
            "AI data center lợi nhuận tăng trưởng",
            "FPT",
            at("2024-06-30T16:00:00"),
        )

    assert all(result.document.document_id != "future" for result in pit.results)
    assert naive.results[0].document.document_id == "future"
    assert naive.total_candidates == 2
    assert naive.historically_available_candidates == 1
    assert naive.future_candidates == 1
    assert naive.leaked_result_count == 1
    assert naive.leakage_detected
    assert not naive.passed
    assert naive.retrieval_policy == "NO available_at filter (ablation control)"


def test_document_available_exactly_at_decision_time_is_eligible():
    item = document("boundary", "Kế hoạch", "Kế hoạch tăng trưởng", "2024-05-10T09:00:00")
    with TemporalDocumentStore() as store:
        store.add(item)
        audit = store.retrieve("kế hoạch", "fpt", at("2024-05-10T09:00:00"))

    assert len(audit.results) == 1
    assert audit.results[0].document.available_at == item.available_at


def test_ranking_uses_only_matching_eligible_documents():
    with TemporalDocumentStore() as store:
        store.add(document("relevant", "Lợi nhuận", "Lợi nhuận tăng", "2024-04-01T08:00:00"))
        store.add(document("irrelevant", "Nhân sự", "Bổ nhiệm nhân sự", "2024-04-02T08:00:00"))
        audit = store.retrieve("lợi nhuận", "FPT", at("2024-06-01T08:00:00"))

    assert [result.document.document_id for result in audit.results] == ["relevant"]
    assert audit.eligible_candidates == 2


def test_same_immutable_version_is_idempotent_but_cannot_be_overwritten():
    original = document("filing", "Bản gốc", "Nội dung gốc", "2024-04-01T08:00:00")
    changed = document("filing", "Bản sửa", "Nội dung sửa", "2024-04-01T08:00:00")
    with TemporalDocumentStore() as store:
        assert store.add(original)
        assert not store.add(original)
        with pytest.raises(ValueError, match="immutable"):
            store.add(changed)


def test_new_version_can_be_appended():
    with TemporalDocumentStore() as store:
        store.add(document("filing", "Bản gốc", "Lợi nhuận", "2024-04-01T08:00:00"))
        store.add(
            document(
                "filing",
                "Bản đính chính",
                "Lợi nhuận đã đính chính",
                "2024-04-03T08:00:00",
                version=2,
            )
        )
        before_correction = store.retrieve("lợi nhuận", "FPT", at("2024-04-02T08:00:00"))
        after_correction = store.retrieve("lợi nhuận", "FPT", at("2024-04-04T08:00:00"))

    assert [result.document.version for result in before_correction.results] == [1]
    assert [result.document.version for result in after_correction.results] == [2]
    assert after_correction.eligible_candidates == 2
    assert after_correction.superseded_candidates == 1


def test_timestamps_must_include_timezone():
    with pytest.raises(ValueError, match="timezone"):
        TemporalDocument(
            document_id="bad-time",
            version=1,
            ticker="FPT",
            title="Tài liệu",
            text="Nội dung",
            source="TEST",
            event_time=datetime(2024, 1, 1),
            available_at=at("2024-01-02T08:00:00"),
            retrieved_at=at("2024-01-02T09:00:00"),
        )


def test_availability_cannot_precede_event_time():
    with pytest.raises(ValueError, match="available_at"):
        TemporalDocument(
            document_id="bad-order",
            version=1,
            ticker="FPT",
            title="Tài liệu",
            text="Nội dung",
            source="TEST",
            event_time=at("2024-02-02T08:00:00"),
            available_at=at("2024-02-01T08:00:00"),
            retrieved_at=at("2024-02-03T08:00:00"),
        )


def test_retrieval_rejects_naive_decision_timestamp():
    with TemporalDocumentStore() as store:
        with pytest.raises(ValueError, match="timezone"):
            store.retrieve("lợi nhuận", "FPT", datetime(2024, 6, 1))
