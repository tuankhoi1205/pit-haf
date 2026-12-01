"""Frozen prompts and output schemas of the final protocol arms (prompt set v1.4).

v1.1 (development only, before any validation or test run): output limits shrink so a full
answer fits the 512-token budget (v1.0 smoke run: a synthesis hit the length limit), and the
prompts state that abstain_reason is "none" unless the direction is ABSTAIN.
v1.2 (development only): the verifier reviews at most 9 claims with notes of at most 60
characters (v1.1 development run: two verifications hit the 512-token limit).
v1.3 (development only, before any validation or test run): on the full v1.2 development split
no specialist stance was ever positive and the hierarchical arms answered DOWN on 146-151 of
154 samples. Two causes did not need labels to see:
- The JSON grammar orders required fields first, so every stance, direction, verdict and risk
  level was the first token the model wrote, before any claim. Every field is now required and
  the reasoning fields (claims, summary, note, risks) come before the verdict fields.
- The shared task said "DOWN if not positive" to every role, and specialists had no definition
  of their stance. The task now only defines the target; decision prompts state that UP and
  DOWN are symmetric and what confidence means, and role prompts define each stance.
v1.4 (development only, before any validation or test run): the v1.3 pilot (39 samples) flipped
every LLM arm to UP. Three causes did not need labels to see:
- The stance rule said only that a lack of good news is not bad news; it now says both ways.
  No fundamental or news stance had been negative.
- The hierarchical synthesis chose UP on 9 of 11 samples where no specialist leaned either
  way. Decision prompts now allow UP or DOWN only when specific evidence leans that way, and
  name the abstain reasons.
- Four risk calls hit the 512-token limit through unbounded conflict strings; each conflict is
  now at most 100 characters.

Every LLM arm sees only the evidence block it is given; evidence IDs are R* (report
passages), N* (news passages), F* (statement lines) and T (price summary). Claims must cite
IDs from the block. The texts below are hashed into every run; changing them is a new
prompt version, never an in-place edit after validation or test outputs exist. Runs made with
an earlier prompt set replay at the commit that recorded them.
"""

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

PROMPT_VERSION = "final_prompts_v1.4"


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Claim(Strict):
    text: str = Field(min_length=3, max_length=200)
    evidence: list[str] = Field(max_length=3)


# Field order is generation order: reasoning first, verdict last; every field is required.
class Decision(Strict):
    claims: list[Claim] = Field(max_length=3)
    summary: str = Field(max_length=300)
    direction: Literal["UP", "DOWN", "ABSTAIN"]
    confidence: float = Field(ge=0, le=1)
    abstain_reason: Literal[
        "none", "missing_evidence", "unresolved_conflict", "verification_failure", "low_confidence"
    ]


class Findings(Strict):
    claims: list[Claim] = Field(max_length=3)
    summary: str = Field(max_length=250)
    stance: Literal["positive", "negative", "neutral", "insufficient"]


class Verdict(Strict):
    claim: int = Field(ge=1, le=9)
    note: str = Field(max_length=60)
    verdict: Literal["supported", "unsupported", "contradicted"]


class Verification(Strict):
    verdicts: list[Verdict] = Field(max_length=9)


class Risk(Strict):
    risks: list[Claim] = Field(max_length=3)
    conflicts: list[Annotated[str, Field(max_length=100)]] = Field(max_length=3)
    level: Literal["elevated", "normal", "insufficient"]


SYSTEM = (
    "Bạn là chuyên viên phân tích cổ phiếu Việt Nam. Chỉ dùng thông tin trong khối BẰNG CHỨNG; "
    "không dùng kiến thức bên ngoài về giá hay sự kiện sau thời điểm quyết định. Mỗi nhận định "
    "phải trích ID bằng chứng trong ngoặc vuông như [R1], [N2], [F1], [T]. Không bịa số liệu. "
    "Nếu bằng chứng không đủ, nói rõ là không đủ. Trả lời đúng JSON theo lược đồ."
)

TASK = (
    "Mã {ticker}. Thời điểm quyết định: {decision_at}. Mục tiêu: hướng lợi suất từ giá mở cửa "
    "phiên kế tiếp tới giá đóng cửa phiên thứ năm (UP nếu dương, DOWN nếu âm hoặc bằng 0)."
)

RULES = (
    "Viết claims và summary trước, rồi mới chọn direction. UP và DOWN ngang nhau: chỉ chọn UP "
    "hoặc DOWN khi bằng chứng cụ thể nghiêng về hướng đó; thiếu tin tốt không phải lý do chọn "
    "DOWN, thiếu tin xấu không phải lý do chọn UP. Nếu bằng chứng không nghiêng rõ, chọn ABSTAIN. "
    "confidence là xác suất direction đúng, từ 0,5 tới 1. abstain_reason: missing_evidence, "
    'unresolved_conflict hoặc low_confidence khi ABSTAIN, "none" khi chọn UP hoặc DOWN.'
)

STANCE = (
    "Viết claims và summary trước, rồi mới chọn stance. stance là điều bằng chứng nói về giá "
    "trong 5 phiên tới: positive nếu nghiêng về tăng, negative nếu nghiêng về giảm, neutral nếu "
    "không nghiêng rõ, insufficient nếu không có bằng chứng liên quan. Đọc bằng chứng theo đúng "
    "nội dung: lợi nhuận tăng, vượt kế hoạch, hợp đồng mới là tín hiệu tốt; lỗ, nợ xấu tăng, bị "
    "xử phạt là tín hiệu xấu. Thiếu tin tốt không phải tín hiệu xấu, thiếu tin xấu không phải "
    "tín hiệu tốt."
)

ANSWER = "Trả JSON: claims (≤3, mỗi claim ≤200 ký tự, trích ID), summary, direction, confidence, abstain_reason."
FINDINGS = "Trả JSON: claims (≤3, mỗi claim ≤200 ký tự, trích ID), summary, stance."

DECIDE = "{task}\n" + RULES + "\n\nBẰNG CHỨNG:\n{evidence}\n\n" + ANSWER

NO_EVIDENCE = (
    "{task}\n" + RULES + "\n\nKhông có khối bằng chứng nào được cấp. Trả JSON: claims (để trống "
    "nếu không có bằng chứng), summary, direction, confidence, abstain_reason."
)

ANALYST = (
    "{task}\n\nViết phân tích ngắn về doanh nghiệp từ bằng chứng (tình hình kinh doanh, tài chính, "
    "tin tức, giá). " + STANCE + "\n\nBẰNG CHỨNG:\n{evidence}\n\n" + FINDINGS
)

DECIDE_FROM_REPORT = (
    "{task}\n" + RULES + "\n\nBáo cáo phân tích đã viết (chỉ dựa trên bằng chứng):\n{report}"
    "\n\nBẰNG CHỨNG:\n{evidence}\n\n" + ANSWER
)

SPECIALIST = {
    "fundamental": (
        "{task}\n\nVai trò: chuyên gia cơ bản. Đánh giá kết quả kinh doanh, sức khỏe tài chính và "
        "kế hoạch từ báo cáo và dòng BCTC. " + STANCE + "\n\nBẰNG CHỨNG:\n{evidence}\n\n" + FINDINGS
    ),
    "news": (
        "{task}\n\nVai trò: chuyên gia tin tức. Đánh giá các tin gần đây và tác động có thể tới "
        "giá. " + STANCE + "\n\nBẰNG CHỨNG:\n{evidence}\n\n" + FINDINGS
    ),
    "technical": (
        "{task}\n\nVai trò: chuyên gia kỹ thuật. Đánh giá xu hướng giá và biến động gần đây so "
        "với VNINDEX: lợi suất dương và mạnh hơn VNINDEX là xu hướng tăng, âm và yếu hơn VNINDEX "
        "là xu hướng giảm, tín hiệu trái chiều là neutral. " + STANCE
        + "\n\nBẰNG CHỨNG:\n{evidence}\n\n" + FINDINGS
    ),
}  # fmt: skip

VERIFY = (
    "Kiểm chứng từng nhận định dưới đây so với đúng các bằng chứng nó trích. supported: bằng "
    "chứng nói rõ điều đó; unsupported: bằng chứng không nói; contradicted: bằng chứng nói ngược "
    "lại. Không dùng kiến thức ngoài.\n\nNHẬN ĐỊNH:\n{claims}\n\nBẰNG CHỨNG:\n{evidence}\n\n"
    "Trả JSON: verdicts (mỗi mục: claim là số thứ tự nhận định, note ≤60 ký tự, rồi verdict)."
)

RISK = (
    "{task}\n\nVai trò: kiểm soát rủi ro. Từ các nhận định của chuyên gia, chỉ ra rủi ro và mâu "
    "thuẫn đáng kể có trong bằng chứng, không nêu rủi ro chung của mọi doanh nghiệp. level: "
    "elevated nếu có rủi ro cụ thể đáng kể, normal nếu không, insufficient nếu không đủ bằng "
    "chứng.\n\nNHẬN ĐỊNH:\n{claims}\n\nBẰNG CHỨNG:\n{evidence}\n\n"
    "Trả JSON: risks (≤3, mỗi risk trích ID), conflicts (≤3, mỗi mục ≤100 ký tự), level."
)

SYNTHESIS = (
    "{task}\n\nVai trò: tổng hợp. Kết hợp đánh giá của các chuyên gia và rủi ro thành quyết "
    "định. neutral và insufficient không kéo về hướng nào; nếu không chuyên gia nào nghiêng rõ "
    "hoặc hai bên cân bằng, chọn ABSTAIN. "
    + RULES
    + "\n\nĐÁNH GIÁ CHUYÊN GIA:\n{findings}\n\nRỦI RO:\n{risk}"
    "\n\nBẰNG CHỨNG:\n{evidence}\n\n" + ANSWER
)


def texts():
    """Every frozen prompt text and output schema, for hashing into run manifests."""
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
        "schemas": {
            s.__name__: s.model_json_schema() for s in (Decision, Findings, Verification, Risk)
        },
    }
