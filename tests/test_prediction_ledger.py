import hashlib
import json
import sqlite3
from dataclasses import replace
from datetime import datetime
from zoneinfo import ZoneInfo

import pytest

from pit_haf.agents.critic_agent import (
    CriticAgentRun,
    CriticAssessment,
    CriticFinding,
)
from pit_haf.agents.evidence_verifier import verify_single_agent_run
from pit_haf.audit.prediction_ledger import (
    GENESIS_HASH,
    LedgerIntegrityError,
    PredictionLedger,
    PredictionLedgerError,
)
from pit_haf.llm.single_agent import (
    EvidenceCitation,
    GroundedAnalysis,
    SingleAgentRun,
)
from pit_haf.retrieval.temporal_store import TemporalDocument, TemporalDocumentStore

VN_TZ = ZoneInfo("Asia/Ho_Chi_Minh")
DECISION_AT = datetime(2024, 4, 15, 16, 0, tzinfo=VN_TZ)


def sha256_text(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def retrieval_bundle():
    eligible = TemporalDocument(
        document_id="eligible-document",
        version=1,
        ticker="FPT",
        title="Kết quả FPT",
        text="Doanh thu dịch vụ CNTT nước ngoài tăng 28,4%.",
        source="TEST",
        event_time=datetime(2024, 4, 1, tzinfo=VN_TZ),
        available_at=datetime(2024, 4, 10, tzinfo=VN_TZ),
        retrieved_at=datetime(2024, 5, 1, tzinfo=VN_TZ),
        source_url="https://example.test/eligible-document",
        is_synthetic=True,
    )
    future = TemporalDocument(
        document_id="future-secret",
        version=1,
        ticker="FPT",
        title="Tương lai",
        text="Lợi nhuận tương lai tăng mạnh.",
        source="TEST",
        event_time=datetime(2024, 4, 20, tzinfo=VN_TZ),
        available_at=datetime(2024, 4, 25, tzinfo=VN_TZ),
        retrieved_at=datetime(2024, 5, 1, tzinfo=VN_TZ),
        source_url="https://example.test/future-secret",
        is_synthetic=True,
    )
    with TemporalDocumentStore() as store:
        store.add(eligible)
        store.add(future)
        return store.retrieve("doanh thu CNTT tăng trưởng", "FPT", DECISION_AT)


def completed_bundle(*, critic_verdict: str = "accept"):
    retrieval = retrieval_bundle()
    analysis_output = GroundedAnalysis(
        stance="positive",
        confidence=0.7,
        summary="Triển vọng năm phiên tích cực có điều kiện.",
        key_drivers=["Doanh thu CNTT nước ngoài tăng"],
        risks=["Corpus còn nhỏ"],
        citations=[
            EvidenceCitation(
                document_id="eligible-document",
                claim="Doanh thu dịch vụ CNTT nước ngoài tăng 28,4%.",
            )
        ],
    )
    analysis_prompt = "analysis-prompt-with-five-session-horizon"
    analysis = SingleAgentRun(
        analysis=analysis_output,
        model="test-model",
        prompt=analysis_prompt,
        prompt_hash=sha256_text(analysis_prompt),
        raw_response=json.dumps(analysis_output.model_dump(mode="json"), ensure_ascii=False),
        latency_seconds=0.1,
        evidence_ids=("eligible-document",),
        decision_at=retrieval.decision_at.isoformat(),
        pit_passed=True,
        forecast_horizon_sessions=5,
    )
    verification = verify_single_agent_run(analysis, retrieval)

    if critic_verdict == "accept":
        critic_output = CriticAssessment(
            verdict="accept",
            review_confidence=0.9,
            summary="Phân tích phù hợp với bằng chứng.",
            recommended_stance="positive",
            recommended_confidence=0.7,
            findings=[],
        )
    else:
        critic_output = CriticAssessment(
            verdict="revise",
            review_confidence=0.8,
            summary="Cần giảm độ tin cậy do corpus nhỏ.",
            recommended_stance="positive",
            recommended_confidence=0.5,
            findings=[
                CriticFinding(
                    category="overconfidence",
                    severity="warning",
                    claim_under_review="Triển vọng tích cực.",
                    critique="Một tài liệu chưa đủ để kết luận mạnh.",
                    evidence_ids=["eligible-document"],
                )
            ],
        )
    critic_prompt = "critic-prompt-grounded-in-original-evidence"
    critic = CriticAgentRun(
        assessment=critic_output,
        model="test-model",
        prompt=critic_prompt,
        prompt_hash=sha256_text(critic_prompt),
        raw_response=json.dumps(critic_output.model_dump(mode="json"), ensure_ascii=False),
        latency_seconds=0.2,
        evidence_ids=analysis.evidence_ids,
        decision_at=analysis.decision_at,
        pit_passed=True,
        source_prompt_hash=analysis.prompt_hash,
        verifier_verdict=verification.overall_verdict,
        forecast_horizon_sessions=5,
    )
    return retrieval, analysis, verification, critic


def test_ledger_appends_complete_prediction_bundle(tmp_path):
    ledger = PredictionLedger(tmp_path / "predictions.sqlite3")
    retrieval, analysis, verification, critic = completed_bundle()

    receipt = ledger.append(
        retrieval,
        analysis,
        verification,
        critic,
        recorded_at=datetime(2026, 9, 14, 9, 0, tzinfo=VN_TZ),
    )
    audit = ledger.verify()
    record = ledger.read_verified()[0]

    assert receipt.sequence == 1
    assert receipt.previous_record_hash == GENESIS_HASH
    assert receipt.signal_eligible
    assert len(receipt.record_hash) == 64
    assert audit.record_count == 1
    assert audit.last_record_hash == receipt.record_hash
    assert audit.chain_valid and audit.append_only_triggers
    assert audit.signal_eligible_count == 1
    assert record["decision"]["forecast_horizon_sessions"] == 5
    assert record["decision"]["label_status"] == "pending"
    assert record["analysis"]["prompt"] == analysis.prompt
    assert record["analysis"]["raw_response"] == analysis.raw_response
    assert record["critic"]["prompt"] == critic.prompt
    assert record["critic"]["raw_response"] == critic.raw_response
    assert record["retrieval"]["results"][0]["document"]["text"]


def test_ledger_chains_multiple_records(tmp_path):
    ledger = PredictionLedger(tmp_path / "predictions.sqlite3")
    bundle = completed_bundle()

    first = ledger.append(
        *bundle,
        recorded_at=datetime(2026, 9, 14, 9, 0, tzinfo=VN_TZ),
    )
    second = ledger.append(
        *bundle,
        recorded_at=datetime(2026, 9, 14, 9, 1, tzinfo=VN_TZ),
    )

    assert second.sequence == 2
    assert second.previous_record_hash == first.record_hash
    assert second.record_hash != first.record_hash
    assert ledger.verify().record_count == 2


def test_revised_run_is_recorded_but_not_signal_eligible(tmp_path):
    ledger = PredictionLedger(tmp_path / "predictions.sqlite3")

    receipt = ledger.append(*completed_bundle(critic_verdict="revise"))
    record = ledger.read_verified()[0]

    assert not receipt.signal_eligible
    assert record["outcome"]["critic_verdict"] == "revise"
    assert not record["outcome"]["signal_eligible"]


def test_ledger_rejects_changed_analysis_prompt_hash_before_writing(tmp_path):
    ledger = PredictionLedger(tmp_path / "predictions.sqlite3")
    retrieval, analysis, verification, critic = completed_bundle()
    analysis = replace(analysis, prompt_hash="0" * 64)

    with pytest.raises(PredictionLedgerError, match="Analysis prompt hash"):
        ledger.append(retrieval, analysis, verification, critic)

    assert not ledger.path.exists()


def test_ledger_rejects_raw_and_parsed_output_disagreement(tmp_path):
    ledger = PredictionLedger(tmp_path / "predictions.sqlite3")
    retrieval, analysis, verification, critic = completed_bundle()
    analysis = replace(analysis, raw_response='{"stance":"negative"}')

    with pytest.raises(PredictionLedgerError, match="raw response"):
        ledger.append(retrieval, analysis, verification, critic)


def test_ledger_rejects_critic_lineage_mismatch(tmp_path):
    ledger = PredictionLedger(tmp_path / "predictions.sqlite3")
    retrieval, analysis, verification, critic = completed_bundle()
    critic = replace(critic, source_prompt_hash="f" * 64)

    with pytest.raises(PredictionLedgerError, match="lineage"):
        ledger.append(retrieval, analysis, verification, critic)


def test_database_triggers_block_update_and_delete(tmp_path):
    ledger = PredictionLedger(tmp_path / "predictions.sqlite3")
    ledger.append(*completed_bundle())

    connection = sqlite3.connect(ledger.path)
    try:
        with pytest.raises(sqlite3.IntegrityError, match="append-only"):
            connection.execute(
                "UPDATE prediction_records SET payload_json = '{}' WHERE sequence = 1"
            )
        connection.rollback()
        with pytest.raises(sqlite3.IntegrityError, match="append-only"):
            connection.execute("DELETE FROM prediction_records WHERE sequence = 1")
    finally:
        connection.close()

    assert ledger.verify().record_count == 1


def test_verifier_detects_missing_append_only_trigger(tmp_path):
    ledger = PredictionLedger(tmp_path / "predictions.sqlite3")
    ledger.append(*completed_bundle())
    connection = sqlite3.connect(ledger.path)
    try:
        connection.execute("DROP TRIGGER prediction_records_no_update")
        connection.commit()
    finally:
        connection.close()

    with pytest.raises(LedgerIntegrityError, match="triggers are missing"):
        ledger.verify()


def test_verifier_detects_forged_appended_record(tmp_path):
    ledger = PredictionLedger(tmp_path / "predictions.sqlite3")
    first = ledger.append(*completed_bundle())
    payload = ledger.read_verified()[0]
    connection = sqlite3.connect(ledger.path)
    try:
        connection.execute(
            """
            INSERT INTO prediction_records (
                sequence, record_hash, previous_record_hash, recorded_at, payload_json
            ) VALUES (?, ?, ?, ?, ?)
            """,
            (
                2,
                "bad-hash",
                first.record_hash,
                payload["recorded_at"],
                json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")),
            ),
        )
        connection.commit()
    finally:
        connection.close()

    with pytest.raises(LedgerIntegrityError, match="record hash"):
        ledger.verify()


def test_recorded_at_requires_timezone(tmp_path):
    ledger = PredictionLedger(tmp_path / "predictions.sqlite3")

    with pytest.raises(PredictionLedgerError, match="include a timezone"):
        ledger.append(
            *completed_bundle(),
            recorded_at=datetime(2026, 9, 14, 9, 0),
        )

    assert not ledger.path.exists()
