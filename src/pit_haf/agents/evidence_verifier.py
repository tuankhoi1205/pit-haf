"""Deterministic evidence verifier for grounded Point-in-Time analysis."""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime
from typing import Literal

from pit_haf.llm.single_agent import EvidenceCitation, SingleAgentRun
from pit_haf.retrieval.temporal_store import RetrievalAudit, TemporalDocument

TOKEN_PATTERN = re.compile(r"[^\W_]+", flags=re.UNICODE)
NUMBER_PATTERN = re.compile(r"(?<!\w)\d+(?:[.,]\d+)*(?:\s*%)?")
STOP_WORDS = {
    "ai",
    "bị",
    "bởi",
    "các",
    "cho",
    "chỉ",
    "có",
    "của",
    "do",
    "dựa",
    "khi",
    "là",
    "một",
    "những",
    "này",
    "qua",
    "rằng",
    "sau",
    "sẽ",
    "theo",
    "trong",
    "trên",
    "tại",
    "từ",
    "và",
    "vào",
    "với",
    "về",
    "đã",
    "được",
    "để",
}

CitationVerdict = Literal["pass", "weak", "fail"]
OverallVerdict = Literal["pass", "weak", "fail"]


@dataclass(frozen=True)
class EvidenceVerifierConfig:
    """Locked thresholds for deterministic lexical support checks."""

    pass_support_ratio: float = 0.45
    weak_support_ratio: float = 0.20

    def __post_init__(self) -> None:
        if not 0 <= self.weak_support_ratio < self.pass_support_ratio <= 1:
            raise ValueError(
                "Support thresholds must satisfy 0 <= weak < pass <= 1."
            )


@dataclass(frozen=True)
class CitationVerification:
    """Audit result for one LLM claim and its cited document."""

    document_id: str
    claim: str
    verdict: CitationVerdict
    document_found: bool
    in_llm_evidence: bool
    temporal_passed: bool
    numeric_passed: bool
    lexical_support_ratio: float
    matched_terms: tuple[str, ...]
    missing_numbers: tuple[str, ...]
    reasons: tuple[str, ...]


@dataclass(frozen=True)
class VerificationReport:
    """Aggregate verifier output used for UI display and experiment logging."""

    overall_verdict: OverallVerdict
    boundary_passed: bool
    decision_at_consistent: bool
    citation_checks: tuple[CitationVerification, ...]
    run_issues: tuple[str, ...]

    @property
    def passed_count(self) -> int:
        return sum(check.verdict == "pass" for check in self.citation_checks)

    @property
    def weak_count(self) -> int:
        return sum(check.verdict == "weak" for check in self.citation_checks)

    @property
    def failed_count(self) -> int:
        return sum(check.verdict == "fail" for check in self.citation_checks)

    @property
    def citation_count(self) -> int:
        return len(self.citation_checks)

    @property
    def pass_rate(self) -> float:
        if not self.citation_checks:
            return 1.0 if self.overall_verdict == "pass" else 0.0
        return self.passed_count / len(self.citation_checks)


def _content_terms(value: str) -> set[str]:
    return {
        token
        for token in (item.casefold() for item in TOKEN_PATTERN.findall(value))
        if len(token) >= 2 and not token.isdigit() and token not in STOP_WORDS
    }


def _number_references(value: str) -> dict[str, str]:
    references: dict[str, str] = {}
    for match in NUMBER_PATTERN.findall(value):
        compact = re.sub(r"[.,\s]", "", match)
        references.setdefault(compact, match.strip())
    return references


def _verify_citation(
    citation: EvidenceCitation,
    evidence_by_id: dict[str, TemporalDocument],
    llm_evidence_ids: set[str],
    decision_at: datetime,
    config: EvidenceVerifierConfig,
) -> CitationVerification:
    document = evidence_by_id.get(citation.document_id)
    document_found = document is not None
    in_llm_evidence = citation.document_id in llm_evidence_ids
    temporal_passed = bool(document and document.available_at <= decision_at)
    claim_numbers = _number_references(citation.claim)
    evidence_numbers = _number_references(document.text) if document else {}
    missing_numbers = tuple(
        original
        for normalized, original in claim_numbers.items()
        if normalized not in evidence_numbers
    )
    numeric_passed = not missing_numbers

    claim_terms = _content_terms(citation.claim)
    evidence_terms = _content_terms(document.text) if document else set()
    matched_terms = tuple(sorted(claim_terms & evidence_terms))
    support_ratio = len(matched_terms) / len(claim_terms) if claim_terms else 0.0

    reasons: list[str] = []
    if not document_found:
        reasons.append("document_id không tồn tại trong kết quả retrieval")
    if not in_llm_evidence:
        reasons.append("document_id không thuộc tập evidence đã gửi cho LLM")
    if document_found and not temporal_passed:
        reasons.append("tài liệu chưa khả dụng tại decision_at")
    if missing_numbers:
        reasons.append("số liệu không có trong chunk: " + ", ".join(missing_numbers))

    hard_failure = (
        not document_found
        or not in_llm_evidence
        or not temporal_passed
        or not numeric_passed
    )
    if hard_failure or support_ratio < config.weak_support_ratio:
        verdict: CitationVerdict = "fail"
        if not hard_failure:
            reasons.append("mức khớp từ khóa quá thấp")
    elif support_ratio < config.pass_support_ratio:
        verdict = "weak"
        reasons.append("mức khớp từ khóa còn yếu; cần kiểm tra ngữ nghĩa")
    else:
        verdict = "pass"
        reasons.append("ID, thời gian, số liệu và từ khóa đều vượt kiểm tra")

    return CitationVerification(
        document_id=citation.document_id,
        claim=citation.claim,
        verdict=verdict,
        document_found=document_found,
        in_llm_evidence=in_llm_evidence,
        temporal_passed=temporal_passed,
        numeric_passed=numeric_passed,
        lexical_support_ratio=support_ratio,
        matched_terms=matched_terms,
        missing_numbers=missing_numbers,
        reasons=tuple(reasons),
    )


def verify_single_agent_run(
    run: SingleAgentRun,
    retrieval: RetrievalAudit,
    config: EvidenceVerifierConfig | None = None,
) -> VerificationReport:
    """Verify a completed LLM run without another model call."""
    selected_config = config or EvidenceVerifierConfig()
    run_issues: list[str] = []
    try:
        run_decision_at = datetime.fromisoformat(run.decision_at.replace("Z", "+00:00"))
        decision_at_consistent = run_decision_at == retrieval.decision_at
    except ValueError:
        decision_at_consistent = False
    if not decision_at_consistent:
        run_issues.append("decision_at của LLM run không khớp retrieval audit")

    evidence_by_id = {
        result.document.document_id: result.document for result in retrieval.results
    }
    llm_evidence_ids = set(run.evidence_ids)
    missing_evidence_ids = llm_evidence_ids - evidence_by_id.keys()
    if missing_evidence_ids:
        run_issues.append(
            "evidence ID của LLM không có trong retrieval: "
            + ", ".join(sorted(missing_evidence_ids))
        )
    boundary_passed = (
        run.pit_passed
        and retrieval.passed
        and decision_at_consistent
        and not missing_evidence_ids
        and all(
            evidence_by_id[document_id].available_at <= retrieval.decision_at
            for document_id in llm_evidence_ids
            if document_id in evidence_by_id
        )
    )
    if not boundary_passed:
        run_issues.append("ranh giới Point-in-Time của run không đạt")

    checks = tuple(
        _verify_citation(
            citation,
            evidence_by_id,
            llm_evidence_ids,
            retrieval.decision_at,
            selected_config,
        )
        for citation in run.analysis.citations
    )
    if not checks and run.analysis.stance != "insufficient_evidence":
        run_issues.append("nhận định có hướng nhưng không có citation")

    if run_issues or any(check.verdict == "fail" for check in checks):
        overall_verdict: OverallVerdict = "fail"
    elif any(check.verdict == "weak" for check in checks):
        overall_verdict = "weak"
    else:
        overall_verdict = "pass"
    return VerificationReport(
        overall_verdict=overall_verdict,
        boundary_passed=boundary_passed,
        decision_at_consistent=decision_at_consistent,
        citation_checks=checks,
        run_issues=tuple(run_issues),
    )
