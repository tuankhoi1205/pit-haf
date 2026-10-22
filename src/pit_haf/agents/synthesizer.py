"""Synthesizer Agent for PiT-HAF.

Hierarchically aggregates specialist memos (Technical, Risk, Verifier)
into a unified, audited investment decision.
"""

from __future__ import annotations

from pit_haf.agents.agent_models import ActionType, AgentMemo, SynthesizerDecision
from pit_haf.data.pit_guard import AuditRecord


def synthesize_decision(
    symbol: str,
    as_of_time: str,
    technical_memo: AgentMemo,
    risk_memo: AgentMemo,
    audit_record: AuditRecord,
) -> SynthesizerDecision:
    """Aggregate specialist memos into a final decision while verifying Point-in-Time compliance."""
    # 1. Evidence and Timestamp Verification
    audit_passed = not audit_record.has_leakage_attempt
    audit_notes = "Kiểm toán thời gian hợp lệ: Toàn bộ dữ liệu nằm trước hoặc bằng as_of_time."
    if not audit_passed:
        audit_notes = (
            f"CẢNH BÁO KIỂM TOÁN: Phát hiện {audit_record.blocked_bars} nến tương lai cố tình truy xuất! "
            f"Các bằng chứng vi phạm thời gian đã bị loại bỏ."
        )

    # 2. Score weighting between technical and risk
    # Default weights: Technical 0.6, Risk 0.4
    action_scores = {"BUY": 0.0, "HOLD": 0.0, "SELL": 0.0}

    # Technical weight
    tech_action = technical_memo.action
    action_scores[tech_action] += 0.6 * technical_memo.confidence

    # Risk weight
    risk_action = risk_memo.action
    action_scores[risk_action] += 0.4 * risk_memo.confidence

    # If risk is severe SELL while tech is BUY, risk dampens to HOLD
    if tech_action == "BUY" and risk_action == "SELL":
        final_action: ActionType = "HOLD"
        final_confidence = 0.55
        rationale = (
            "Tín hiệu kỹ thuật phát lệnh MUA nhưng Risk Agent cảnh báo rủi ro biến động cao. "
            "Synthesizer quyết định bảo lưu vị thế NẮM GIỮ (HOLD) để bảo toàn vốn."
        )
    else:
        # Pick action with highest combined score
        final_action = max(action_scores, key=lambda k: action_scores[k])
        final_confidence = round(action_scores[final_action], 2)
        rationale = (
            f"Quyết định {final_action} được tổng hợp từ Technical Agent (Tín hiệu: {tech_action}, Tin cậy: {technical_memo.confidence:.0%}) "
            f"và Risk Agent (Tín hiệu: {risk_action}, Tin cậy: {risk_memo.confidence:.0%})."
        )

    if not audit_passed:
        final_confidence = round(final_confidence * 0.8, 2)
        rationale += " (Độ tin cậy bị hạ 20% do cảnh báo vi phạm Point-in-Time)."

    return SynthesizerDecision(
        symbol=symbol,
        as_of_time=as_of_time,
        final_action=final_action,
        confidence=final_confidence,
        rationale=rationale,
        memos=[technical_memo, risk_memo],
        audit_passed=audit_passed,
        audit_notes=audit_notes,
    )
