"""Append-only, hash-chained ledger for Point-in-Time prediction runs."""

from __future__ import annotations

import hashlib
import json
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from pit_haf.agents.critic_agent import CriticAgentRun
from pit_haf.agents.evidence_verifier import (
    VerificationReport,
    verify_single_agent_run,
)
from pit_haf.llm.single_agent import SingleAgentRun
from pit_haf.retrieval.temporal_store import RetrievalAudit, TemporalDocument

SCHEMA_VERSION = 1
GENESIS_HASH = "0" * 64
REQUIRED_TRIGGERS = {
    "prediction_records_no_update",
    "prediction_records_no_delete",
    "ledger_metadata_no_update",
    "ledger_metadata_no_delete",
}


class PredictionLedgerError(RuntimeError):
    """Raised when a prediction run cannot be recorded safely."""


class LedgerIntegrityError(PredictionLedgerError):
    """Raised when the on-disk ledger fails an integrity check."""


@dataclass(frozen=True)
class LedgerReceipt:
    """Identity and status of one appended prediction record."""

    sequence: int
    record_hash: str
    previous_record_hash: str
    signal_eligible: bool
    path: Path


@dataclass(frozen=True)
class LedgerAudit:
    """Summary returned after verifying every retained ledger record."""

    record_count: int
    last_record_hash: str | None
    chain_valid: bool
    append_only_triggers: bool
    signal_eligible_count: int


def _canonical_json(value: Any) -> str:
    return json.dumps(
        value,
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    )


def _sha256_text(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _record_hash(sequence: int, previous_record_hash: str, payload: dict) -> str:
    return _sha256_text(
        _canonical_json(
            {
                "payload": payload,
                "previous_record_hash": previous_record_hash,
                "sequence": sequence,
            }
        )
    )


def _utc_iso(value: datetime, field_name: str) -> str:
    if value.tzinfo is None or value.utcoffset() is None:
        raise PredictionLedgerError(f"{field_name} must include a timezone.")
    return value.astimezone(timezone.utc).isoformat()


def _document_payload(document: TemporalDocument) -> dict:
    return {
        "document_id": document.document_id,
        "version": document.version,
        "ticker": document.ticker,
        "title": document.title,
        "text": document.text,
        "source": document.source,
        "event_time": document.event_time.isoformat(),
        "available_at": document.available_at.isoformat(),
        "retrieved_at": document.retrieved_at.isoformat(),
        "source_url": document.source_url,
        "availability_evidence": document.availability_evidence,
        "is_synthetic": document.is_synthetic,
        "content_hash": document.content_hash,
    }


def _retrieval_payload(retrieval: RetrievalAudit) -> dict:
    return {
        "query": retrieval.query,
        "ticker": retrieval.ticker,
        "decision_at": retrieval.decision_at.isoformat(),
        "total_candidates": retrieval.total_candidates,
        "eligible_candidates": retrieval.eligible_candidates,
        "excluded_future_candidates": retrieval.excluded_future_candidates,
        "superseded_candidates": retrieval.superseded_candidates,
        "temporal_filter": retrieval.temporal_filter,
        "passed": retrieval.passed,
        "results": [
            {
                "rank": rank,
                "score": result.score,
                "matched_terms": result.matched_terms,
                "snippet": result.snippet,
                "document": _document_payload(result.document),
            }
            for rank, result in enumerate(retrieval.results, start=1)
        ],
    }


def _verification_payload(verification: VerificationReport) -> dict:
    return {
        "overall_verdict": verification.overall_verdict,
        "boundary_passed": verification.boundary_passed,
        "decision_at_consistent": verification.decision_at_consistent,
        "run_issues": verification.run_issues,
        "passed_count": verification.passed_count,
        "weak_count": verification.weak_count,
        "failed_count": verification.failed_count,
        "citation_count": verification.citation_count,
        "pass_rate": verification.pass_rate,
        "citation_checks": [
            {
                "document_id": check.document_id,
                "claim": check.claim,
                "verdict": check.verdict,
                "document_found": check.document_found,
                "in_llm_evidence": check.in_llm_evidence,
                "temporal_passed": check.temporal_passed,
                "numeric_passed": check.numeric_passed,
                "lexical_support_ratio": check.lexical_support_ratio,
                "matched_terms": check.matched_terms,
                "missing_numbers": check.missing_numbers,
                "reasons": check.reasons,
            }
            for check in verification.citation_checks
        ],
    }


def _analysis_payload(run: SingleAgentRun) -> dict:
    return {
        "model": run.model,
        "prompt": run.prompt,
        "prompt_hash": run.prompt_hash,
        "raw_response": run.raw_response,
        "latency_seconds": run.latency_seconds,
        "evidence_ids": run.evidence_ids,
        "decision_at": run.decision_at,
        "pit_passed": run.pit_passed,
        "forecast_horizon_sessions": run.forecast_horizon_sessions,
        "parsed_output": run.analysis.model_dump(mode="json"),
    }


def _critic_payload(run: CriticAgentRun) -> dict:
    return {
        "model": run.model,
        "prompt": run.prompt,
        "prompt_hash": run.prompt_hash,
        "raw_response": run.raw_response,
        "latency_seconds": run.latency_seconds,
        "evidence_ids": run.evidence_ids,
        "decision_at": run.decision_at,
        "pit_passed": run.pit_passed,
        "source_prompt_hash": run.source_prompt_hash,
        "verifier_verdict": run.verifier_verdict,
        "forecast_horizon_sessions": run.forecast_horizon_sessions,
        "parsed_output": run.assessment.model_dump(mode="json"),
    }


def _parsed_json(value: str, field_name: str) -> Any:
    try:
        return json.loads(value)
    except json.JSONDecodeError as exc:
        raise PredictionLedgerError(f"{field_name} is not valid JSON.") from exc


def _validate_bundle(
    retrieval: RetrievalAudit,
    analysis: SingleAgentRun,
    verification: VerificationReport,
    critic: CriticAgentRun,
) -> None:
    if not retrieval.passed or not analysis.pit_passed or not critic.pit_passed:
        raise PredictionLedgerError("Only Point-in-Time-passed runs can enter the ledger.")
    recomputed = verify_single_agent_run(analysis, retrieval)
    if verification != recomputed:
        raise PredictionLedgerError("Verifier report does not match the prediction run.")
    if _sha256_text(analysis.prompt) != analysis.prompt_hash:
        raise PredictionLedgerError("Analysis prompt hash does not match its content.")
    if _sha256_text(critic.prompt) != critic.prompt_hash:
        raise PredictionLedgerError("Critic prompt hash does not match its content.")
    if critic.source_prompt_hash != analysis.prompt_hash:
        raise PredictionLedgerError("Critic lineage does not point to the analysis prompt.")
    if critic.evidence_ids != analysis.evidence_ids:
        raise PredictionLedgerError("Critic and analysis evidence IDs do not match.")
    if critic.decision_at != analysis.decision_at:
        raise PredictionLedgerError("Critic and analysis decision times do not match.")
    if critic.verifier_verdict != verification.overall_verdict:
        raise PredictionLedgerError("Critic verifier verdict does not match the report.")
    if critic.forecast_horizon_sessions != analysis.forecast_horizon_sessions:
        raise PredictionLedgerError("Critic and analysis forecast horizons do not match.")
    if analysis.forecast_horizon_sessions < 1:
        raise PredictionLedgerError("Forecast horizon must be positive.")
    if _parsed_json(analysis.raw_response, "Analysis raw_response") != (
        analysis.analysis.model_dump(mode="json")
    ):
        raise PredictionLedgerError("Analysis raw response does not match parsed output.")
    if _parsed_json(critic.raw_response, "Critic raw_response") != (
        critic.assessment.model_dump(mode="json")
    ):
        raise PredictionLedgerError("Critic raw response does not match parsed output.")

    evidence_by_id = {
        result.document.document_id: result.document for result in retrieval.results
    }
    missing_ids = set(analysis.evidence_ids) - evidence_by_id.keys()
    if missing_ids:
        raise PredictionLedgerError(
            "Prediction evidence is missing from retrieval: "
            + ", ".join(sorted(missing_ids))
        )
    if any(
        evidence_by_id[document_id].available_at > retrieval.decision_at
        for document_id in analysis.evidence_ids
    ):
        raise PredictionLedgerError("Future evidence cannot enter the prediction ledger.")


def _prediction_payload(
    retrieval: RetrievalAudit,
    analysis: SingleAgentRun,
    verification: VerificationReport,
    critic: CriticAgentRun,
    recorded_at: datetime,
) -> dict:
    signal_eligible = (
        verification.overall_verdict == "pass"
        and critic.assessment.verdict == "accept"
    )
    return {
        "schema_version": SCHEMA_VERSION,
        "recorded_at": _utc_iso(recorded_at, "recorded_at"),
        "decision": {
            "ticker": retrieval.ticker,
            "decision_at": retrieval.decision_at.isoformat(),
            "forecast_horizon_sessions": analysis.forecast_horizon_sessions,
            "execution_policy": "earliest_next_session_open",
            "label_definition": "next_session_open_to_horizon_close_return",
            "label_status": "pending",
        },
        "retrieval": _retrieval_payload(retrieval),
        "analysis": _analysis_payload(analysis),
        "verification": _verification_payload(verification),
        "critic": _critic_payload(critic),
        "outcome": {
            "critic_verdict": critic.assessment.verdict,
            "recommended_stance": critic.assessment.recommended_stance,
            "recommended_confidence": critic.assessment.recommended_confidence,
            "signal_eligible": signal_eligible,
        },
    }


class PredictionLedger:
    """SQLite ledger whose API and database triggers only permit appends."""

    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)

    def _create(self) -> sqlite3.Connection:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        connection = sqlite3.connect(self.path)
        connection.row_factory = sqlite3.Row
        connection.executescript(
            f"""
            CREATE TABLE ledger_metadata (
                singleton INTEGER PRIMARY KEY CHECK (singleton = 1),
                schema_version INTEGER NOT NULL
            );
            INSERT INTO ledger_metadata (singleton, schema_version)
            VALUES (1, {SCHEMA_VERSION});

            CREATE TABLE prediction_records (
                sequence INTEGER PRIMARY KEY,
                record_hash TEXT NOT NULL UNIQUE,
                previous_record_hash TEXT NOT NULL,
                recorded_at TEXT NOT NULL,
                payload_json TEXT NOT NULL
            );

            CREATE TRIGGER prediction_records_no_update
            BEFORE UPDATE ON prediction_records
            BEGIN
                SELECT RAISE(ABORT, 'prediction ledger is append-only');
            END;
            CREATE TRIGGER prediction_records_no_delete
            BEFORE DELETE ON prediction_records
            BEGIN
                SELECT RAISE(ABORT, 'prediction ledger is append-only');
            END;
            CREATE TRIGGER ledger_metadata_no_update
            BEFORE UPDATE ON ledger_metadata
            BEGIN
                SELECT RAISE(ABORT, 'prediction ledger metadata is immutable');
            END;
            CREATE TRIGGER ledger_metadata_no_delete
            BEFORE DELETE ON ledger_metadata
            BEGIN
                SELECT RAISE(ABORT, 'prediction ledger metadata is immutable');
            END;
            """
        )
        connection.commit()
        return connection

    def _connect_existing(self) -> sqlite3.Connection:
        if not self.path.exists() or self.path.stat().st_size == 0:
            raise LedgerIntegrityError("Ledger file is missing or empty.")
        connection = sqlite3.connect(self.path)
        connection.row_factory = sqlite3.Row
        return connection

    @staticmethod
    def _validate_schema(connection: sqlite3.Connection) -> None:
        try:
            metadata = connection.execute(
                "SELECT schema_version FROM ledger_metadata WHERE singleton = 1"
            ).fetchone()
        except sqlite3.DatabaseError as exc:
            raise LedgerIntegrityError("Ledger schema is missing or unreadable.") from exc
        if metadata is None or metadata["schema_version"] != SCHEMA_VERSION:
            raise LedgerIntegrityError("Ledger schema version is invalid.")
        triggers = {
            row["name"]
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type = 'trigger'"
            ).fetchall()
        }
        if not REQUIRED_TRIGGERS.issubset(triggers):
            raise LedgerIntegrityError("Append-only ledger triggers are missing.")

    @staticmethod
    def _verified_records(connection: sqlite3.Connection) -> tuple[list[dict], str]:
        PredictionLedger._validate_schema(connection)
        try:
            rows = connection.execute(
                """
                SELECT sequence, record_hash, previous_record_hash,
                       recorded_at, payload_json
                FROM prediction_records
                ORDER BY sequence
                """
            ).fetchall()
        except sqlite3.DatabaseError as exc:
            raise LedgerIntegrityError("Prediction records are unreadable.") from exc

        records: list[dict] = []
        previous_hash = GENESIS_HASH
        for expected_sequence, row in enumerate(rows, start=1):
            if row["sequence"] != expected_sequence:
                raise LedgerIntegrityError("Ledger sequence is not contiguous.")
            if row["previous_record_hash"] != previous_hash:
                raise LedgerIntegrityError("Ledger previous hash link is invalid.")
            try:
                payload = json.loads(row["payload_json"])
            except json.JSONDecodeError as exc:
                raise LedgerIntegrityError("Ledger payload is not valid JSON.") from exc
            if _canonical_json(payload) != row["payload_json"]:
                raise LedgerIntegrityError("Ledger payload is not canonical JSON.")
            if payload.get("recorded_at") != row["recorded_at"]:
                raise LedgerIntegrityError("Ledger recorded_at columns disagree.")
            expected_hash = _record_hash(expected_sequence, previous_hash, payload)
            if row["record_hash"] != expected_hash:
                raise LedgerIntegrityError("Ledger record hash is invalid.")
            records.append(payload)
            previous_hash = row["record_hash"]
        return records, previous_hash

    def append(
        self,
        retrieval: RetrievalAudit,
        analysis: SingleAgentRun,
        verification: VerificationReport,
        critic: CriticAgentRun,
        *,
        recorded_at: datetime | None = None,
    ) -> LedgerReceipt:
        """Validate and atomically append one completed prediction bundle."""
        _validate_bundle(retrieval, analysis, verification, critic)
        timestamp = recorded_at or datetime.now(timezone.utc)
        _utc_iso(timestamp, "recorded_at")

        try:
            connection = (
                self._connect_existing()
                if self.path.exists() and self.path.stat().st_size > 0
                else self._create()
            )
        except sqlite3.DatabaseError as exc:
            raise PredictionLedgerError("Cannot open the prediction ledger.") from exc
        try:
            connection.execute("BEGIN IMMEDIATE")
            records, previous_hash = self._verified_records(connection)
            sequence = len(records) + 1
            payload = _prediction_payload(
                retrieval,
                analysis,
                verification,
                critic,
                timestamp,
            )
            payload_json = _canonical_json(payload)
            current_hash = _record_hash(sequence, previous_hash, payload)
            connection.execute(
                """
                INSERT INTO prediction_records (
                    sequence, record_hash, previous_record_hash,
                    recorded_at, payload_json
                ) VALUES (?, ?, ?, ?, ?)
                """,
                (
                    sequence,
                    current_hash,
                    previous_hash,
                    payload["recorded_at"],
                    payload_json,
                ),
            )
            connection.commit()
        except LedgerIntegrityError:
            connection.rollback()
            raise
        except sqlite3.DatabaseError as exc:
            connection.rollback()
            raise PredictionLedgerError(
                "Cannot append the prediction record atomically."
            ) from exc
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

        audit = self.verify()
        if audit.last_record_hash != current_hash:
            raise LedgerIntegrityError("New record is not the verified ledger head.")
        return LedgerReceipt(
            sequence=sequence,
            record_hash=current_hash,
            previous_record_hash=previous_hash,
            signal_eligible=payload["outcome"]["signal_eligible"],
            path=self.path,
        )

    def verify(self) -> LedgerAudit:
        """Verify schema, append-only triggers and the complete SHA-256 chain."""
        if not self.path.exists():
            return LedgerAudit(
                record_count=0,
                last_record_hash=None,
                chain_valid=True,
                append_only_triggers=True,
                signal_eligible_count=0,
            )
        connection = self._connect_existing()
        try:
            records, last_hash = self._verified_records(connection)
        finally:
            connection.close()
        return LedgerAudit(
            record_count=len(records),
            last_record_hash=last_hash if records else None,
            chain_valid=True,
            append_only_triggers=True,
            signal_eligible_count=sum(
                bool(record["outcome"]["signal_eligible"]) for record in records
            ),
        )

    def read_verified(self) -> tuple[dict, ...]:
        """Return records only after the entire retained chain passes verification."""
        if not self.path.exists():
            return ()
        connection = self._connect_existing()
        try:
            records, _ = self._verified_records(connection)
        finally:
            connection.close()
        return tuple(records)
