"""Citation clean-up and repair: IDs, unique lines, blind pairs and the pre-set conclusion."""

from pit_haf.research import final_citation_repair as cr
from pit_haf.research import final_claim_labels as cl
from pit_haf.research import final_price_line as pl

LINES = {
    "R1": "annual_report 2023 trang 5: lợi nhuận trước thuế 611 tỷ đồng",
    "R2": "annual_report 2023 trang 9: doanh thu tăng 20,4% so với 2022",
    "F1": "dòng BCTC hợp nhất 2023 trang 7: doanh thu năm 2023: 27.589.123 triệu",
    "T": "tóm tắt giá tới phiên 2024-07-31: lợi suất 20 phiên -1.98%",
}


def test_clean_reads_the_id_out_of_other_forms():
    assert cr.clean(["/R2"], LINES) == ["R2"]
    assert cr.clean(["R2:5", "R2:6"], LINES) == ["R2"]
    assert cr.clean(["R1, /T"], LINES) == ["R1", "T"]
    assert cr.clean(["R1", "F1"], LINES) == ["R1", "F1"]


def test_clean_never_invents_an_id():
    assert cr.clean(["R5"], LINES) == ["R5"]
    assert cr.clean(["TCB", "R12", "FR1"], LINES) == ["TCB", "R12", "FR1"]
    assert not cr.valid(cr.clean(["R1", "R5"], LINES), LINES)
    assert not cr.valid([], LINES)


def test_repair_adds_the_only_line_that_holds_the_number():
    assert cr.repair("Doanh thu tăng 20,4%", ["R1"], LINES) == (["R1", "R2"], "repaired")
    assert cr.repair("Lợi nhuận 611 tỷ", ["R1"], LINES) == (["R1"], "no_missing_number")
    assert cr.repair("Lợi nhuận 999 tỷ", ["R1"], LINES) == (["R1"], "no_line_fits")
    assert cr.repair("Doanh thu 27.589 tỷ", ["R1"], LINES) == (["R1", "F1"], "repaired")


def test_repair_leaves_a_choice_between_lines_alone():
    lines = {**LINES, "R3": LINES["R2"]}
    assert cr.repair("Doanh thu tăng 20,4%", ["R1"], lines) == (["R1"], "several_lines_fit")


def test_repair_may_need_two_lines_but_not_three():
    claim = "Lợi nhuận 611 tỷ, doanh thu tăng 20,4%"
    assert cr.repair(claim, ["T"], LINES) == (["T", "R1", "R2"], "repaired")
    lines = {"T": "x", "R1": "số 111", "R2": "số 222", "R3": "số 333"}
    assert cr.repair("111, 222 và 333", ["T"], lines) == (["T"], "no_line_fits")


def test_a_number_must_start_one_number_of_the_line():
    assert cr.holds("27.589", LINES["F1"])
    assert not cr.holds("589", LINES["F1"])
    assert not cr.holds("120", "trang 1: 20 dự án")


def claim_row(claim, place, before, after, arm=cr.LABELLED_ARMS[0], outcome="repaired"):
    return {"variant": "main", "sample_id": "s", "ticker": "FPT", "decision_at": "2025-01-31",
            "arm": arm, "claim": claim, "place": place, "lines": LINES, "before": before,
            "after": after, "outcome": outcome}  # fmt: skip


def test_the_sheet_holds_both_versions_and_hides_them():
    rows = [claim_row("Doanh thu tăng 20,4%", 0, ["R1"], ["R1", "R2"]),
            claim_row("Lãi 611 tỷ", 1, ["R1"], ["R1"], outcome="no_missing_number"),
            claim_row("Doanh thu tăng 20,4%", 0, ["R1"], ["R1", "R2"], arm="L1_naive_lexical_rag")]  # fmt: skip
    items = cr.sheet_items(rows)
    assert len(items) == 2 and sorted(u[3] for i in items for u in i["uses"]) == ["after", "before"]
    raw = cl.sheet_csv(items).decode("utf-8-sig")
    assert not any(word in raw for word in ("before", "after", "main", "HAF"))
    first, second = cr.halves(items)
    assert len(first) == len(second) == 1


def test_labels_are_paired_and_opinions_are_left_out():
    arm = cr.LABELLED_ARMS[0]
    key = {"S1": {"sample_id": "s", "uses": [["main", arm, 0, "before"]]},
           "S2": {"sample_id": "s", "uses": [["main", arm, 0, "after"]]},
           "S3": {"sample_id": "s", "uses": [["main", arm, 1, "before"], ["main", arm, 1, "after"]]}}  # fmt: skip
    given = {"S1": "insufficient", "S2": "supported", "S3": "not_factual"}
    rows = cr.paired(key, given, {"s": "2025-01"})
    assert len(rows) == 1 and rows[0]["unsupported"] == {"before": True, "after": False}
    assert cr.change(rows) == -1


def row(month, before, after):
    return {"month": month, "variant": "main", "arm": "a", "before": "x", "after": "y",
            "unsupported": {"before": before, "after": after}}  # fmt: skip


def test_the_conclusion_follows_the_rule():
    good = cr.analyse([row(m, True, False) for m in "abc"], resamples=50)
    assert (good["conclusion"], good["unsupported_share"]["after"]) == ("useful", 0)
    none = cr.analyse([row(m, True, True) for m in "abc"], resamples=50)
    assert none["conclusion"] == "no_clear_gain"
    weak = [row(m, True, k > 0) for m in "abc" for k in range(3)]
    assert cr.analyse(weak, resamples=50)["conclusion"] == "gain_but_weak_citations"


def test_a_stored_claim_is_cleaned_then_repaired(tmp_path):
    text = "BẰNG CHỨNG:\n" + "\n".join(f"[{k}] {v}" for k, v in LINES.items()) + "\n\nTrả JSON"
    call = tmp_path / "calls" / "k" / "attempt-01"
    call.mkdir(parents=True)
    pl.dump(call / "request.json", {"messages": [{"role": "user", "content": text}]})
    said = [{"text": "Lãi 611 tỷ", "evidence": ["/R1"]}, {"text": "Doanh thu tăng 20,4%", "evidence": ["R1"]}]  # fmt: skip
    said = [{**c, "citation_valid": c["evidence"] == ["R1"], "numbers_not_in_cited_evidence": ["1"]} for c in said]  # fmt: skip
    result = {"calls": [{"arm": "A", "schema": "Decision", "key": "k"}], "arms": {"A": {"claims": said}}}  # fmt: skip
    first, second = cr.arm_claims(tmp_path, result, "A")
    assert first["malformed"] and first["valid"] == {"frozen": False, "cleaned": True}
    assert (first["flagged"]["header_read"], first["flagged"]["cleaned"]) == (True, False)
    assert not second["malformed"] and second["after"] == ["R1", "R2"]
    assert (second["flagged"]["cleaned"], second["flagged"]["repaired"]) == (True, False)
    facts = {"variant": "main", "arm": "A"}
    counts = cr.table([{**facts, **c} for c in (first, second)])["main:A"]
    assert counts["malformed_ids"] == 1 and counts["citation_valid"] == {"frozen": 1, "cleaned": 2}
    check = cr.id_check([{**facts, **c} for c in (first, second)])
    assert (check["share"], check["share_over_other_lines"]) == (1, 0)
