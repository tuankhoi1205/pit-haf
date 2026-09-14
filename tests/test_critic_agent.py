import json
from datetime import datetime
from zoneinfo import ZoneInfo

import pytest

from pit_haf.agents.critic_agent import (
    CriticAgentError,
    CriticAssessment,
    run_critic_agent,
)
from pit_haf.agents.evidence_verifier import verify_single_agent_run
from pit_haf.llm.single_agent import (
    EvidenceCitation,
    GroundedAnalysis,
    SingleAgentRun,
)
from pit_haf.retrieval.temporal_store import TemporalDocument, TemporalDocumentStore

VN_TZ = ZoneInfo("Asia/Ho_Chi_Minh")
DECISION_AT = datetime(2024, 4, 15, 16, 0, tzinfo=VN_TZ)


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


def document(document_id: str, text: str, available_day: int) -> TemporalDocument:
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
        store.add(
            document(
                "eligible-document",
                "Doanh thu dịch vụ CNTT nước ngoài tăng 28,4%, nhưng corpus còn nhỏ.",
                10,
            )
        )
        store.add(document("future-secret", "Lợi nhuận tương lai tăng mạnh.", 25))
        return store.retrieve(
            "doanh thu dịch vụ CNTT tăng trưởng",
            "FPT",
            DECISION_AT,
        )


def original_run(*, invented_number: bool = False) -> SingleAgentRun:
    claim = (
        "Doanh thu dịch vụ CNTT nước ngoài tăng 99,9%."
        if invented_number
        else "Doanh thu dịch vụ CNTT nước ngoài tăng 28,4%."
    )
    analysis = GroundedAnalysis(
        stance="positive",
        confidence=0.7,
        summary="Triển vọng tích cực có điều kiện.",
        key_drivers=["Doanh thu dịch vụ CNTT nước ngoài tăng"],
        risks=["Corpus còn nhỏ"],
        citations=[EvidenceCitation(document_id="eligible-document", claim=claim)],
    )
    return SingleAgentRun(
        analysis=analysis,
        model="test-model",
        prompt="original-prompt",
        prompt_hash="a" * 64,
        raw_response="{}",
        latency_seconds=0.1,
        evidence_ids=("eligible-document",),
        decision_at=DECISION_AT.isoformat(),
        pit_passed=True,
        forecast_horizon_sessions=5,
    )


def accepted_payload() -> dict:
    return {
        "verdict": "accept",
        "review_confidence": 0.9,
        "summary": "Nhận định có điều kiện phù hợp với bằng chứng.",
        "recommended_stance": "positive",
        "recommended_confidence": 0.7,
        "findings": [],
    }


def revised_payload(document_id: str = "eligible-document") -> dict:
    return {
        "verdict": "revise",
        "review_confidence": 0.85,
        "summary": "Cần hạ độ tin cậy vì corpus nhỏ.",
        "recommended_stance": "neutral",
        "recommended_confidence": 0.4,
        "findings": [
            {
                "category": "overconfidence",
                "severity": "warning",
                "claim_under_review": "Triển vọng tích cực.",
                "critique": "Một chunk chưa đủ để khái quát toàn bộ triển vọng.",
                "evidence_ids": [document_id],
            }
        ],
    }


def prepared_inputs(*, invented_number: bool = False):
    retrieval = retrieval_with_future_document()
    run = original_run(invented_number=invented_number)
    verification = verify_single_agent_run(run, retrieval)
    return retrieval, run, verification


def test_critic_prompt_contains_only_original_time_eligible_evidence():
    retrieval, run, verification = prepared_inputs()
    client = FakeClient(accepted_payload())

    critic_run = run_critic_agent(run, verification, retrieval, client=client)

    prompt = client.calls[0]["messages"][1]["content"]
    assert "eligible-document" in prompt
    assert "future-secret" not in prompt
    assert "Lợi nhuận tương lai" not in prompt
    assert critic_run.evidence_ids == ("eligible-document",)
    assert critic_run.pit_passed
    assert critic_run.source_prompt_hash == run.prompt_hash
    assert critic_run.forecast_horizon_sessions == 5
    assert client.calls[0]["think"] is False
    assert client.calls[0]["options"]["temperature"] == 0
    assert client.calls[0]["options"]["num_predict"] == 1000


def test_critic_accepts_structured_grounded_review():
    retrieval, run, verification = prepared_inputs()

    result = run_critic_agent(
        run,
        verification,
        retrieval,
        client=FakeClient(accepted_payload()),
    )

    assert result.assessment.verdict == "accept"
    assert result.assessment.recommended_stance == "positive"
    assert result.verifier_verdict == "pass"


def test_critic_returns_evidence_linked_revision():
    retrieval, run, verification = prepared_inputs()

    result = run_critic_agent(
        run,
        verification,
        retrieval,
        client=FakeClient(revised_payload()),
    )

    assert result.assessment.verdict == "revise"
    assert result.assessment.findings[0].evidence_ids == ["eligible-document"]
    assert result.assessment.recommended_confidence < run.analysis.confidence


def test_revision_can_preserve_stance_and_confidence_when_text_needs_changes():
    retrieval, run, verification = prepared_inputs()
    payload = revised_payload()
    payload["recommended_stance"] = "positive"
    payload["recommended_confidence"] = 0.7

    result = run_critic_agent(
        run,
        verification,
        retrieval,
        client=FakeClient(payload),
    )

    assert result.assessment.verdict == "revise"
    assert result.assessment.findings


def test_critic_refuses_failed_verifier_before_backend_call():
    retrieval, run, verification = prepared_inputs(invented_number=True)
    client = FakeClient(accepted_payload())

    with pytest.raises(CriticAgentError, match="failed evidence verification"):
        run_critic_agent(run, verification, retrieval, client=client)

    assert not client.calls


def test_critic_refuses_mismatched_verifier_report():
    retrieval, run, verification = prepared_inputs()
    other_run = original_run(invented_number=True)

    with pytest.raises(CriticAgentError, match="does not match"):
        run_critic_agent(
            other_run,
            verification,
            retrieval,
            client=FakeClient(accepted_payload()),
        )


def test_critic_rejects_citation_outside_original_evidence():
    retrieval, run, verification = prepared_inputs()

    with pytest.raises(CriticAgentError, match="outside the original evidence"):
        run_critic_agent(
            run,
            verification,
            retrieval,
            client=FakeClient(revised_payload("future-secret")),
        )


def test_critic_cannot_increase_original_confidence():
    retrieval, run, verification = prepared_inputs()
    payload = accepted_payload()
    payload["recommended_confidence"] = 0.8

    with pytest.raises(CriticAgentError, match="above the original"):
        run_critic_agent(run, verification, retrieval, client=FakeClient(payload))


def test_accept_verdict_must_preserve_original_recommendation():
    retrieval, run, verification = prepared_inputs()
    payload = accepted_payload()
    payload["recommended_stance"] = "neutral"

    with pytest.raises(CriticAgentError, match="accept verdict must preserve"):
        run_critic_agent(run, verification, retrieval, client=FakeClient(payload))


def test_accept_schema_rejects_even_warning_findings():
    payload = revised_payload()
    payload["verdict"] = "accept"
    payload["recommended_stance"] = "positive"
    payload["recommended_confidence"] = 0.7

    with pytest.raises(ValueError, match="accept verdict cannot contain findings"):
        CriticAssessment.model_validate(payload)


def test_critic_schema_requires_finding_for_revision():
    payload = revised_payload()
    payload["findings"] = []

    with pytest.raises(ValueError, match="requires at least one finding"):
        CriticAssessment.model_validate(payload)


def test_critic_schema_supports_horizon_mismatch_finding():
    payload = revised_payload()
    payload["findings"][0]["category"] = "horizon_mismatch"

    assessment = CriticAssessment.model_validate(payload)

    assert assessment.findings[0].category == "horizon_mismatch"


def test_critic_wraps_backend_connection_error():
    retrieval, run, verification = prepared_inputs()

    with pytest.raises(CriticAgentError, match="Cannot call critic"):
        run_critic_agent(
            run,
            verification,
            retrieval,
            client=FakeClient(error=ConnectionError("server refused connection")),
        )


def test_critic_prompt_hash_is_reproducible():
    retrieval, run, verification = prepared_inputs()
    first = run_critic_agent(
        run,
        verification,
        retrieval,
        client=FakeClient(accepted_payload()),
    )
    second = run_critic_agent(
        run,
        verification,
        retrieval,
        client=FakeClient(accepted_payload()),
    )

    assert first.prompt_hash == second.prompt_hash
    assert len(first.prompt_hash) == 64
