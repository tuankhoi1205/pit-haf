import json
from datetime import datetime
from zoneinfo import ZoneInfo

import pytest

from pit_haf.llm.single_agent import LLMServiceError, SingleAgentConfig, run_single_agent
from pit_haf.retrieval.temporal_store import TemporalDocument, TemporalDocumentStore

VN_TZ = ZoneInfo("Asia/Ho_Chi_Minh")


class FakeClient:
    def __init__(self, payload: dict | None = None, error: Exception | None = None):
        self.payload = payload
        self.error = error
        self.calls = []

    def chat(self, **kwargs):
        self.calls.append(kwargs)
        if self.error is not None:
            raise self.error
        return {"message": {"content": json.dumps(self.payload, ensure_ascii=False)}}


def doc(document_id: str, text: str, available_day: int) -> TemporalDocument:
    return TemporalDocument(
        document_id=document_id,
        version=1,
        ticker="FPT",
        title=document_id,
        text=text,
        source="TEST",
        event_time=datetime(2024, 4, 1, tzinfo=VN_TZ),
        available_at=datetime(2024, 4, available_day, tzinfo=VN_TZ),
        retrieved_at=datetime(2024, 5, 1, tzinfo=VN_TZ),
        source_url=f"https://example.test/{document_id}",
        is_synthetic=True,
    )


def retrieval_with_future_document():
    with TemporalDocumentStore() as store:
        store.add(doc("eligible-document", "Doanh thu và lợi nhuận tăng trưởng.", 10))
        store.add(doc("future-secret", "Kết quả tương lai không được phép dùng.", 25))
        return store.retrieve(
            "doanh thu lợi nhuận",
            "FPT",
            datetime(2024, 4, 15, 16, 0, tzinfo=VN_TZ),
        )


def valid_payload(document_id: str = "eligible-document") -> dict:
    return {
        "stance": "positive",
        "confidence": 0.7,
        "summary": "Bằng chứng cho thấy triển vọng tích cực có điều kiện.",
        "key_drivers": ["Doanh thu và lợi nhuận tăng"],
        "risks": ["Corpus còn nhỏ"],
        "citations": [
            {
                "document_id": document_id,
                "claim": "Doanh thu và lợi nhuận tăng trưởng.",
            }
        ],
    }


def test_agent_prompt_contains_only_time_eligible_evidence():
    retrieval = retrieval_with_future_document()
    client = FakeClient(valid_payload())

    run = run_single_agent(retrieval, client=client)

    prompt = client.calls[0]["messages"][1]["content"]
    assert "eligible-document" in prompt
    assert "future-secret" not in prompt
    assert "Kết quả tương lai" not in prompt
    assert run.evidence_ids == ("eligible-document",)
    assert run.pit_passed
    assert run.forecast_horizon_sessions == 5
    assert "5 phiên giao dịch tiếp theo" in prompt
    assert client.calls[0]["think"] is False
    assert client.calls[0]["options"]["temperature"] == 0
    assert client.calls[0]["options"]["num_ctx"] == 4096
    assert client.calls[0]["options"]["num_predict"] == 700


def test_agent_limits_prompt_to_top_ranked_evidence():
    with TemporalDocumentStore() as store:
        for index in range(4):
            store.add(
                doc(
                    f"eligible-{index}",
                    f"Doanh thu lợi nhuận tăng trưởng {index}.",
                    10,
                )
            )
        retrieval = store.retrieve(
            "doanh thu lợi nhuận tăng trưởng",
            "FPT",
            datetime(2024, 4, 15, 16, 0, tzinfo=VN_TZ),
        )
    selected_ids = tuple(result.document.document_id for result in retrieval.results[:2])
    client = FakeClient(valid_payload(selected_ids[0]))

    run = run_single_agent(retrieval, client=client)

    prompt = client.calls[0]["messages"][1]["content"]
    assert run.evidence_ids == selected_ids
    assert all(document_id in prompt for document_id in selected_ids)
    assert all(
        result.document.document_id not in prompt for result in retrieval.results[2:]
    )


def test_agent_config_rejects_invalid_budgets():
    with pytest.raises(ValueError, match="max_evidence_items"):
        SingleAgentConfig(max_evidence_items=0)
    with pytest.raises(ValueError, match="max_output_tokens"):
        SingleAgentConfig(max_output_tokens=0)
    with pytest.raises(ValueError, match="forecast_horizon_sessions"):
        SingleAgentConfig(forecast_horizon_sessions=0)


def test_agent_rejects_citation_outside_eligible_evidence():
    client = FakeClient(valid_payload("future-secret"))

    with pytest.raises(LLMServiceError, match="outside the eligible evidence"):
        run_single_agent(retrieval_with_future_document(), client=client)


def test_agent_rejects_directional_output_without_citations():
    payload = valid_payload()
    payload["citations"] = []

    with pytest.raises(LLMServiceError, match="analysis schema"):
        run_single_agent(retrieval_with_future_document(), client=FakeClient(payload))


def test_agent_rejects_output_that_omits_citations_field():
    payload = valid_payload()
    del payload["citations"]

    with pytest.raises(LLMServiceError, match="analysis schema"):
        run_single_agent(retrieval_with_future_document(), client=FakeClient(payload))


def test_agent_rejects_empty_evidence_without_calling_backend():
    with TemporalDocumentStore() as store:
        store.add(doc("future", "Chưa được công bố", 25))
        retrieval = store.retrieve(
            "lợi nhuận",
            "FPT",
            datetime(2024, 4, 15, tzinfo=VN_TZ),
        )
    client = FakeClient(valid_payload())

    with pytest.raises(LLMServiceError, match="No eligible evidence"):
        run_single_agent(retrieval, client=client)
    assert not client.calls


def test_agent_rejects_naive_time_unsafe_retrieval_without_calling_backend():
    with TemporalDocumentStore() as store:
        store.add(doc("eligible", "Lợi nhuận tăng trưởng.", 10))
        store.add(doc("future", "Kết quả tương lai lợi nhuận tăng trưởng.", 25))
        naive = store.retrieve_without_time_gate(
            "lợi nhuận tăng trưởng",
            "FPT",
            datetime(2024, 4, 15, 16, 0, tzinfo=VN_TZ),
        )
    client = FakeClient(valid_payload("eligible"))

    with pytest.raises(LLMServiceError, match="failed Point-in-Time audit"):
        run_single_agent(naive, client=client)
    assert not client.calls


def test_agent_wraps_backend_connection_error():
    client = FakeClient(error=ConnectionError("server refused connection"))

    with pytest.raises(LLMServiceError, match="Cannot call Ollama"):
        run_single_agent(
            retrieval_with_future_document(),
            SingleAgentConfig(model="test-model"),
            client=client,
        )


def test_prompt_hash_is_reproducible():
    retrieval = retrieval_with_future_document()
    first = run_single_agent(retrieval, client=FakeClient(valid_payload()))
    second = run_single_agent(retrieval, client=FakeClient(valid_payload()))

    assert first.prompt_hash == second.prompt_hash
    assert len(first.prompt_hash) == 64
