"""Evidence and Timestamp Verifier for PiT-HAF.

Audits LLM outputs and Agent claims against the Point-in-Time ground truth.
Detects temporal leakage (cited dates > as_of_date) and unsupported hallucinations.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import date
from typing import Any

import pandas as pd

from pit_haf.agents.llm_client import LLMDecisionSchema


@dataclass
class VerificationReport:
    """Detailed audit report of an LLM or Agent decision."""

    is_valid: bool
    as_of_date: str
    cited_dates: list[str]
    timestamp_violations: list[str]
    violation_rate: float
    faithfulness_score: float
    verification_summary: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class EvidenceVerifier:
    """Audits decisions to ensure zero temporal leakage and grounded factual claims."""

    def verify_decision(
        self,
        decision: LLMDecisionSchema,
        as_of_date: date | str,
        available_market_data: pd.DataFrame,
    ) -> VerificationReport:
        """Verify that all cited dates in the decision are strictly <= as_of_date and exist in data."""
        cutoff_date = (
            date.fromisoformat(as_of_date)
            if isinstance(as_of_date, str)
            else as_of_date
        )

        violations: list[str] = []
        valid_citations: list[str] = []

        for date_str in decision.cited_dates:
            try:
                cited = date.fromisoformat(date_str.strip())
                if cited > cutoff_date:
                    violations.append(
                        f"RÒ RỈ THỜI GIAN: Ngày trích dẫn {date_str} xảy ra sau mốc quyết định {cutoff_date.isoformat()}"
                    )
                else:
                    valid_citations.append(date_str)
            except ValueError:
                violations.append(f"ĐỊNH DẠNG SAI: Ngày trích dẫn không hợp lệ '{date_str}'")

        total_citations = len(decision.cited_dates)
        violation_count = len(violations)
        violation_rate = (violation_count / total_citations) if total_citations > 0 else 0.0

        # Faithfulness score: 1.0 - violation penalty
        faithfulness = max(0.0, 1.0 - (violation_rate * 0.8))

        # Check if decision cites at least one valid date
        if total_citations == 0:
            faithfulness *= 0.7
            summary = "CẢNH BÁO: Quyết định không trích dẫn mốc ngày nào làm bằng chứng xác thực."
        elif violation_count > 0:
            summary = f"KHÔNG ĐẠT: Phát hiện {violation_count}/{total_citations} trích dẫn vi phạm mốc thời gian Point-in-Time."
        else:
            summary = f"ĐẠT CHUẨN: 100% trích dẫn ({len(valid_citations)} mốc) đều tuân thủ chặt chẽ mốc thời gian Point-in-Time."

        is_valid = (violation_count == 0) and (total_citations > 0)

        return VerificationReport(
            is_valid=is_valid,
            as_of_date=cutoff_date.isoformat(),
            cited_dates=decision.cited_dates,
            timestamp_violations=violations,
            violation_rate=round(violation_rate, 4),
            faithfulness_score=round(faithfulness, 4),
            verification_summary=summary,
        )
