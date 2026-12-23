import json

import pytest

from pit_haf.research import final_claim_check as cc

RAW = open(cc.PROFILE, "rb").read()
PLAN = cc.Plan.model_validate_json(RAW)


def claim(n, ticker, text):
    return {"sample_id": f"{ticker}:{n}", "ticker": ticker, "decision_at": "2024-01-31T16:00:00",
            "claim": text, "cited_evidence": f"[R{n}] bằng chứng {ticker}"}  # fmt: skip


CLAIMS = [
    claim(1, "FPT", "Doanh thu FPT tăng 20%"),
    claim(2, "HPG", "Lợi nhuận HPG giảm mạnh"),
    claim(3, "ACB", "ACB có tỷ lệ nợ xấu dưới 1%"),
]


class Fake:
    """Answers from a rule on the claim and evidence text; ``None`` is a failed call."""

    def __init__(self, rule, version=PLAN.model.server_version):
        self.rule, self.version, self.calls = rule, version, 0

    def inspect(self, destination):
        destination.mkdir(parents=True)
        return {"digest": PLAN.model.digest, "server_version": self.version}

    def extract(self, messages, destination, *, schema):
        self.calls += 1
        attempt = destination / "attempt-01"
        attempt.mkdir(parents=True)
        cc.dump(attempt / "request.json", {"messages": messages})
        verdict = self.rule(messages[-1]["content"], schema)
        output = None
        if verdict is not None:
            body = {"quote": "q", "difference": "không"} if schema is cc.Direct else {
                "parts": [{"fact": "f", "quote": "q", "status": "stated"}]}  # fmt: skip
            output = {**body, "verdict": verdict}
            (attempt / "content.txt").write_text(json.dumps(output), encoding="utf-8")
        cc.dump(destination / "result.json", {"output": output})
        return {"output": output}


def test_flip_reverses_one_direction_only():
    assert cc.flip("Doanh thu tăng trưởng 8%") == "Doanh thu suy giảm 8%"
    assert cc.flip("Lợi nhuận giảm mạnh") == "Lợi nhuận tăng mạnh"
    assert cc.flip("Doanh thu tăng nhưng lợi nhuận giảm") is None
    assert cc.flip("Áp dụng biện pháp giảm thiểu rủi ro") is None
    assert cc.flip("Nợ xấu dưới 1%") is None


def test_controls_are_unsupported_by_construction():
    items = cc.control_items(CLAIMS + CLAIMS, 3, 1)
    kinds = [i["kind"] for i in items]
    assert kinds.count("original") == 3 and kinds.count("swap") == 3 and kinds.count("flip") == 2
    for i in items:
        assert (i["ticker"] in i["cited_evidence"]) == (i["kind"] != "swap")
    assert items == cc.control_items(CLAIMS, 3, 1)


def test_prompt_choice_needs_separation_not_many_flags():
    items = cc.control_items(CLAIMS, 3, 1)
    always = {i["item_id"]: {"verdict": "insufficient"} for i in items}
    right = {i["item_id"]: {"verdict": "supported" if i["kind"] == "original" else "contradicted"}
             for i in items}  # fmt: skip
    scores = {"direct": cc.control_score(items, always), "parts": cc.control_score(items, right)}
    assert (scores["direct"]["score"], scores["parts"]["score"]) == (0, 1)
    assert cc.choose(scores, ["direct", "parts"]) == "parts"
    assert cc.choose({p: scores["direct"] for p in scores}, ["direct", "parts"]) == "direct"


def test_a_failed_call_flags_nothing():
    assert not cc.flagged(None)
    assert not cc.flagged({"verdict": "not_factual"})
    assert cc.flagged({"verdict": "contradicted"})


def test_sealed_run_is_re_read_and_tampering_is_refused(tmp_path):
    items = cc.control_items(CLAIMS, 3, 1)

    def rule(text, schema):
        return None if "ACB có" in text else "supported"

    folder, result = cc.execute(tmp_path, "controls", items, PLAN.prompt_candidates, PLAN, RAW, "", Fake(rule))  # fmt: skip
    assert result["scores"]["direct"]["failed_calls"] == 2
    assert cc.finished(tmp_path, folder.name, "controls", RAW)[1] == items
    with pytest.raises(ValueError, match="another step"):
        cc.finished(tmp_path, folder.name, "sheet", RAW)
    (folder / "answers.json").write_text("{}", encoding="utf-8")
    with pytest.raises(ValueError, match="differ from their seal"):
        cc.finished(tmp_path, folder.name, "controls", RAW)


def test_another_server_version_is_refused(tmp_path):
    fake = Fake(lambda *_: "supported", version="0.40.25")
    with pytest.raises(ValueError, match="another model or version"):
        cc.execute(tmp_path, "controls", [], ["direct"], PLAN, RAW, "", fake)
    assert fake.calls == 0


def test_sheet_messages_carry_no_label_column(tmp_path):
    (tmp_path / "sheet.csv").write_text(
        "item_id,ticker,decision_at,claim,cited_evidence,label,note\n"
        "C001,FPT,2025-01-24T16:00:00,Doanh thu tăng,[R1] x,SECRET,SECRET\n",
        encoding="utf-8-sig",
    )
    items = cc.sheet_items(tmp_path)
    assert "SECRET" not in json.dumps([items, cc.messages("direct", items[0])])


def test_analysis_compares_the_model_with_the_digit_check():
    def item(month, unsupported, model, digits):
        return {"month": month, "unsupported": unsupported,
                "flags": {"model": model, "digits": digits, "either": model or digits}}  # fmt: skip

    rows = [r for m in ("1", "2", "3") for r in (
        item(m, True, True, False), item(m, True, True, True),
        item(m, False, False, False), item(m, False, False, True))]  # fmt: skip
    result = cc.analyse(rows, resamples=50, seed=1)
    assert result["detection"]["model"]["youden"] == 1
    assert result["detection"]["model"]["unsupported_share_kept"] == 0
    assert result["detection"]["digits"]["youden"] == 0
    assert result["found_among_missed_by_digits"] == {"found": 3, "of": 3}
    assert result["conclusion"] == "useful"
