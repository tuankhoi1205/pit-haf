"""Pydantic and data models for PiT-HAF hierarchical agents.

Defines standardized schemas for Agent memos, risk assessments,
evidence verification, and synthesizer final decisions.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any, Literal

ActionType = Literal["BUY", "SELL", "HOLD"]


@dataclass
class AgentMemo:
    """Individual specialist agent memorandum."""

    agent_name: str
    as_of_time: str
    action: ActionType
    confidence: float  # 0.0 to 1.0
    summary: str
    key_metrics: dict[str, Any]
    evidence_timestamps: list[str]

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class SynthesizerDecision:
    """Final synthesized investment decision with audit trail."""

    symbol: str
    as_of_time: str
    final_action: ActionType
    confidence: float
    rationale: str
    memos: list[AgentMemo]
    audit_passed: bool
    audit_notes: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "symbol": self.symbol,
            "as_of_time": self.as_of_time,
            "final_action": self.final_action,
            "confidence": self.confidence,
            "rationale": self.rationale,
            "audit_passed": self.audit_passed,
            "audit_notes": self.audit_notes,
            "memos": [m.to_dict() for m in self.memos],
        }
