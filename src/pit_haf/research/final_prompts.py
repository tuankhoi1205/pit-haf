"""Frozen prompts and output schemas of the final protocol arms (prompt set v1.1).

v1.1 (development only, before any validation or test run): output limits shrink so a full
answer fits the 512-token budget (v1.0 smoke run: a synthesis hit the length limit), and the
prompts state that abstain_reason is "none" unless the direction is ABSTAIN.
v1.2 (development only): the verifier reviews at most 9 claims with notes of at most 60
characters (v1.1 development run: two verifications hit the 512-token limit).

Every LLM arm sees only the evidence block it is given; evidence IDs are R* (report
passages), N* (news passages), F* (statement lines) and T (price summary). Claims must cite
IDs from the block. The texts below are hashed into every run; changing them is a new
prompt version, never an in-place edit after test outputs exist.
"""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

PROMPT_VERSION = "final_prompts_v1.2"


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Claim(Strict):
    text: str = Field(min_length=3, max_length=200)
    evidence: list[str] = Field(default_factory=list, max_length=3)


class Decision(Strict):
    direction: Literal["UP", "DOWN", "ABSTAIN"]
    confidence: float = Field(ge=0, le=1)
    abstain_reason: Literal[
        "none", "missing_evidence", "unresolved_conflict", "verification_failure", "low_confidence"
    ]
    claims: list[Claim] = Field(default_factory=list, max_length=3)
    summary: str = Field(max_length=300)


class Findings(Strict):
    stance: Literal["positive", "negative", "neutral", "insufficient"]
    claims: list[Claim] = Field(default_factory=list, max_length=3)
    summary: str = Field(max_length=250)


class Verdict(Strict):
    claim: int = Field(ge=1, le=9)
    verdict: Literal["supported", "unsupported", "contradicted"]
    note: str = Field(max_length=60)


class Verification(Strict):
    verdicts: list[Verdict] = Field(default_factory=list, max_length=9)


class Risk(Strict):
    level: Literal["elevated", "normal", "insufficient"]
    risks: list[Claim] = Field(default_factory=list, max_length=3)
    conflicts: list[str] = Field(default_factory=list, max_length=3)


SYSTEM = (
    "Bạn là chuyên viên phân tích cổ phiếu Việt Nam. Chỉ dùng thông tin trong khối BẰNG CHỨNG; "
    "không dùng kiến thức bên ngoài về giá hay sự kiện sau thời điểm quyết định. Mỗi nhận định "
    "phải trích ID bằng chứng trong ngoặc vuông như [R1], [N2], [F1], [T]. Không bịa số liệu. "
    "Nếu bằng chứng không đủ, nói rõ là không đủ. Trả lời đúng JSON theo lược đồ."
)

TASK = (
    "Mã {ticker}. Thời điểm quyết định: {decision_at}. Nhiệm vụ: dự báo hướng lợi suất từ giá mở "
    "cửa phiên kế tiếp tới giá đóng cửa phiên thứ năm (UP nếu dương, DOWN nếu không dương), "
    "hoặc ABSTAIN nếu bằng chứng không đủ hoặc mâu thuẫn. confidence là xác suất chủ quan cho "
    'hướng đã chọn (0–1). abstain_reason là "none" trừ khi direction là ABSTAIN. Trả lời ngắn gọn.'
)

DECIDE = "{task}\n\nBẰNG CHỨNG:\n{evidence}\n\nTrả JSON: direction, confidence, abstain_reason, claims (≤3, mỗi claim ≤200 ký tự, trích ID), summary."

NO_EVIDENCE = (
    "{task}\n\nKhông có khối bằng chứng nào được cấp. Trả JSON: direction, confidence, "
    "abstain_reason, claims (để trống nếu không có bằng chứng), summary."
)

ANALYST = (
    "{task}\n\nViết phân tích ngắn về doanh nghiệp từ bằng chứng (tình hình kinh doanh, tài chính, "
    "tin tức, giá). BẰNG CHỨNG:\n{evidence}\n\nTrả JSON: stance, claims (≤3, mỗi claim ≤200 ký tự, trích ID), summary."
)

DECIDE_FROM_REPORT = (
    "{task}\n\nBáo cáo phân tích đã viết (chỉ dựa trên bằng chứng):\n{report}\n\nBẰNG CHỨNG:\n{evidence}"
    "\n\nTrả JSON: direction, confidence, abstain_reason, claims (≤3, mỗi claim ≤200 ký tự, trích ID), summary."
)

SPECIALIST = {
    "fundamental": (
        "{task}\n\nVai trò: chuyên gia cơ bản. Đánh giá kết quả kinh doanh, sức khỏe tài chính và "
        "kế hoạch từ báo cáo và dòng BCTC. BẰNG CHỨNG:\n{evidence}\n\nTrả JSON: stance, claims (≤3, mỗi claim ≤200 ký tự), summary."
    ),
    "news": (
        "{task}\n\nVai trò: chuyên gia tin tức. Đánh giá các tin gần đây và tác động có thể tới "
        "giá. BẰNG CHỨNG:\n{evidence}\n\nTrả JSON: stance, claims (≤3, mỗi claim ≤200 ký tự), summary."
    ),
    "technical": (
        "{task}\n\nVai trò: chuyên gia kỹ thuật. Đánh giá xu hướng giá và biến động gần đây so "
        "với VNINDEX. BẰNG CHỨNG:\n{evidence}\n\nTrả JSON: stance, claims (≤3, mỗi claim ≤200 ký tự), summary."
    ),
}

VERIFY = (
    "Kiểm chứng từng nhận định dưới đây so với đúng các bằng chứng nó trích. supported: bằng "
    "chứng nói rõ điều đó; unsupported: bằng chứng không nói; contradicted: bằng chứng nói ngược "
    "lại. Không dùng kiến thức ngoài.\n\nNHẬN ĐỊNH:\n{claims}\n\nBẰNG CHỨNG:\n{evidence}\n\n"
    "Trả JSON: verdicts (claim là số thứ tự nhận định, verdict, note ≤60 ký tự)."
)

RISK = (
    "{task}\n\nVai trò: kiểm soát rủi ro. Từ các nhận định của chuyên gia, chỉ ra rủi ro và mâu "
    "thuẫn đáng kể.\n\nNHẬN ĐỊNH:\n{claims}\n\nBẰNG CHỨNG:\n{evidence}\n\n"
    "Trả JSON: level, risks (≤3, mỗi risk trích ID), conflicts (≤3)."
)

SYNTHESIS = (
    "{task}\n\nVai trò: tổng hợp. Kết hợp đánh giá của các chuyên gia và kiểm soát rủi ro thành "
    "quyết định.\n\nĐÁNH GIÁ CHUYÊN GIA:\n{findings}\n\nRỦI RO:\n{risk}\n\nBẰNG CHỨNG:\n{evidence}\n\n"
    "Trả JSON: direction, confidence, abstain_reason, claims (≤3, mỗi claim ≤200 ký tự, trích ID), summary."
)


def texts():
    """Every frozen prompt text, for hashing into run manifests."""
    return {
        "version": PROMPT_VERSION,
        "system": SYSTEM,
        "task": TASK,
        "decide": DECIDE,
        "no_evidence": NO_EVIDENCE,
        "analyst": ANALYST,
        "decide_from_report": DECIDE_FROM_REPORT,
        "specialist": SPECIALIST,
        "verify": VERIFY,
        "risk": RISK,
        "synthesis": SYNTHESIS,
    }
