"""Prompt set v2.1: an exploratory change to the single-agent arm (L2), made after the test was read.

Every LLM arm of the frozen v1.4 set answered UP far more often than the labels are UP, on the
development, validation and test splits, with the main model and with the Instruct model
(docs 64, 66 and 68). Annual reports and company news are written in a positive tone, and the
L2 analyst read that tone as a reason for UP. This set changes only the two L2 prompts:

- The analyst lists the strongest point for a fall and the strongest point for a rise, each
  with a citation, and is told that a positive tone, a plan or a target is not by itself a
  sign of a rise over five sessions.
- The decision step compares those two points and is told that a rise and a fall over five
  sessions are about equally likely, so a sound business alone is no reason for UP.

- Both steps answer in fewer, shorter fields: at most two claims of at most 120 characters, one
  per side, and a short summary.

Every other text, every schema, the evidence, the retrieval and the model settings are the
frozen v1.4 ones. Because this change was designed after the test results of v1.4 were read,
any run of it on the 2025 test months is exploratory and never replaces a locked result.

v2.0 (development only, before any validation run): the first development month was stopped
after 16 calls, because 3 of them hit the 512-token output limit: the two-sided summary and
three long claims did not fit. v2.1 keeps the same instructions and asks for shorter answers.

``active()`` puts the two texts and the version into ``final_prompts`` for the length of one
run or replay and restores them afterwards. The pinned module file never changes, so every
other run and every replay of an earlier run sees exactly the v1.4 texts.
"""

import contextlib

from pit_haf.research import final_prompts as base

PROMPT_VERSION = "final_prompts_v2.1"
BASE_VERSION = "final_prompts_v1.4"

TWO_SIDED = (
    "Xét cả hai phía. Báo cáo thường niên và tin doanh nghiệp thường viết giọng tích cực; giọng "
    "tích cực chung chung, kế hoạch hay mục tiêu chưa thực hiện không phải là dấu hiệu giá tăng "
    "trong 5 phiên. Chỉ tính điểm cụ thể có thể tác động tới giá trong 5 phiên tới: số liệu mới "
    "so với kỳ trước, sự kiện mới, rủi ro mới, xu hướng giá trong dòng [T]."
)

FINDINGS = (
    "Trả JSON ngắn: claims (≤2: điểm mạnh nhất cho phía giảm và điểm mạnh nhất cho phía tăng nếu "
    "bằng chứng có; mỗi claim ≤120 ký tự, trích ID), summary (≤200 ký tự, dạng 'Giảm: ...; "
    "Tăng: ...; Nghiêng về: ...'), stance."
)

ANSWER = (
    "Trả JSON ngắn: claims (≤2, mỗi claim ≤120 ký tự, trích ID), summary (≤150 ký tự), direction, "
    "confidence, abstain_reason."
)

WEIGH = (
    "Trước khi chọn, so sánh điểm mạnh nhất của phía giảm với điểm mạnh nhất của phía tăng trong "
    "báo cáo. Trong 5 phiên, giá tăng hay giảm có khả năng gần ngang nhau: doanh nghiệp kinh "
    "doanh tốt hay có kế hoạch tăng trưởng không phải lý do đủ để chọn UP. Chọn hướng của phía "
    "có bằng chứng cụ thể và mới hơn."
)

ANALYST = (
    "{task}\n\nViết phân tích ngắn về doanh nghiệp từ bằng chứng (tình hình kinh doanh, tài chính, "
    "tin tức, giá). " + TWO_SIDED + " " + base.STANCE + "\n\nBẰNG CHỨNG:\n{evidence}\n\n"
    + FINDINGS
)  # fmt: skip

DECIDE_FROM_REPORT = (
    "{task}\n" + base.RULES + " " + WEIGH + "\n\nBáo cáo phân tích đã viết (chỉ dựa trên bằng "
    "chứng):\n{report}\n\nBẰNG CHỨNG:\n{evidence}\n\n" + ANSWER
)

CHANGED = {
    "PROMPT_VERSION": PROMPT_VERSION,
    "ANALYST": ANALYST,
    "DECIDE_FROM_REPORT": DECIDE_FROM_REPORT,
}


@contextlib.contextmanager
def active():
    """The v2 texts in ``final_prompts`` for the duration of the block; v1.4 again afterwards.

    A nested block inside an active one changes nothing.
    """
    if all(getattr(base, name) == value for name, value in CHANGED.items()):
        yield
        return
    if base.PROMPT_VERSION != BASE_VERSION:
        raise ValueError("Prompt set v2 applies only on top of the frozen v1.4 set")
    saved = {name: getattr(base, name) for name in CHANGED}
    for name, value in CHANGED.items():
        setattr(base, name, value)
    try:
        yield
    finally:
        for name, value in saved.items():
            setattr(base, name, value)
