from datetime import datetime
from zoneinfo import ZoneInfo

import pytest

from pit_haf.agents.evidence_verifier import (
    EvidenceVerifierConfig,
    verify_single_agent_run,
)
from pit_haf.llm.single_agent import (
    EvidenceCitation,
    GroundedAnalysis,
    SingleAgentRun,
)
from pit_haf.retrieval.temporal_store import TemporalDocument, TemporalDocumentStore

VN_TZ = ZoneInfo("Asia/Ho_Chi_Minh")
DECISION_AT = datetime(2024, 4, 15, 16, 0, tzinfo=VN_TZ)


def document() -> TemporalDocument:
    return TemporalDocument(
        document_id="fpt-guidance__chunk_0001",
        version=1,
        ticker="FPT",
        title="Kế hoạch FPT năm 2024",
        text=(
            "Doanh thu dịch vụ CNTT tại nước ngoài đạt 24.288 tỷ đồng, "
            "tăng 28,4% so với cùng kỳ."
        ),
        source="TEST",
        event_time=datetime(2024, 4, 10, tzinfo=VN_TZ),
        available_at=datetime(2024, 4, 11, tzinfo=VN_TZ),
        retrieved_at=datetime(2026, 9, 11, tzinfo=VN_TZ),
        is_synthetic=True,
    )


def retrieval():
    with TemporalDocumentStore() as store:
        store.add(document())
        return store.retrieve("doanh thu CNTT tăng trưởng", "FPT", DECISION_AT)


def run_for(citation: EvidenceCitation, *, decision_at: str | None = None) -> SingleAgentRun:
    analysis = GroundedAnalysis(
        stance="positive",
        confidence=0.7,
        summary="Triển vọng tích cực có điều kiện.",
        key_drivers=["Doanh thu tăng"],
        risks=["Corpus nhỏ"],
        citations=[citation],
    )
    return SingleAgentRun(
        analysis=analysis,
        model="test-model",
        prompt="test-prompt",
        prompt_hash="0" * 64,
        raw_response="{}",
        latency_seconds=0.1,
        evidence_ids=("fpt-guidance__chunk_0001",),
        decision_at=decision_at or retrieval().decision_at.isoformat(),
        pit_passed=True,
        forecast_horizon_sessions=5,
    )


def test_verifier_passes_supported_claim_with_matching_numbers():
    citation = EvidenceCitation(
        document_id="fpt-guidance__chunk_0001",
        claim="Doanh thu dịch vụ CNTT nước ngoài đạt 24.288 tỷ đồng, tăng 28,4%.",
    )

    report = verify_single_agent_run(run_for(citation), retrieval())

    assert report.overall_verdict == "pass"
    assert report.boundary_passed
    assert report.pass_rate == 1
    assert report.citation_checks[0].numeric_passed
    assert report.citation_checks[0].lexical_support_ratio >= 0.45


def test_verifier_fails_when_claim_invents_a_number():
    citation = EvidenceCitation(
        document_id="fpt-guidance__chunk_0001",
        claim="Doanh thu dịch vụ CNTT nước ngoài tăng 99,9%.",
    )

    report = verify_single_agent_run(run_for(citation), retrieval())

    check = report.citation_checks[0]
    assert report.overall_verdict == "fail"
    assert check.verdict == "fail"
    assert check.missing_numbers == ("99,9%",)


def test_verifier_marks_partial_lexical_support_as_weak():
    citation = EvidenceCitation(
        document_id="fpt-guidance__chunk_0001",
        claim="Doanh thu nước ngoài mở rộng chip y tế năng lượng xanh.",
    )

    report = verify_single_agent_run(run_for(citation), retrieval())

    assert report.overall_verdict == "weak"
    assert report.citation_checks[0].verdict == "weak"


def test_verifier_fails_unknown_citation_id():
    citation = EvidenceCitation(
        document_id="fabricated-document",
        claim="Doanh thu tăng trưởng.",
    )

    report = verify_single_agent_run(run_for(citation), retrieval())

    check = report.citation_checks[0]
    assert report.overall_verdict == "fail"
    assert not check.document_found
    assert not check.in_llm_evidence


def test_verifier_fails_when_run_and_retrieval_times_disagree():
    citation = EvidenceCitation(
        document_id="fpt-guidance__chunk_0001",
        claim="Doanh thu dịch vụ CNTT nước ngoài tăng 28,4%.",
    )

    report = verify_single_agent_run(
        run_for(citation, decision_at="2024-04-16T09:00:00+00:00"),
        retrieval(),
    )

    assert report.overall_verdict == "fail"
    assert not report.boundary_passed
    assert not report.decision_at_consistent


def test_verifier_config_rejects_invalid_threshold_order():
    with pytest.raises(ValueError, match="weak < pass"):
        EvidenceVerifierConfig(pass_support_ratio=0.2, weak_support_ratio=0.3)
