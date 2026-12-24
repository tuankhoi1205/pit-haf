"""Thousands separators: rewritten only when the cited lines settle how the number is read."""

from pit_haf.research import final_citation_repair as cr
from pit_haf.research import final_claim_labels as cl
from pit_haf.research import final_number_format as nf

FULL = "dòng BCTC 2023 trang 9: lợi nhuận sau thuế năm 2023: 11.793.095.479.543 VND"


def test_a_thousands_comma_becomes_a_dot():
    assert nf.rewrite("Lãi 11,793 tỷ đồng", [FULL]) == "Lãi 11.793 tỷ đồng"
    assert nf.rewrite("Lãi 11,793,095 triệu", [FULL]) == "Lãi 11.793.095 triệu"
    assert nf.rewrite("Kế hoạch 11,534 tỷ", ["kế hoạch 11.534 tỷ"]) == "Kế hoạch 11.534 tỷ"


def test_unclear_numbers_stay_as_written():
    assert nf.rewrite("Lãi 11,793 tỷ", ["lãi 99 tỷ"]) == "Lãi 11,793 tỷ"
    assert nf.rewrite("Tăng 11,793 lần", [FULL, "tăng 11,793 lần"]) == "Tăng 11,793 lần"
    assert nf.rewrite("Tăng 20,4% và 1,5 tỷ", ["20.4 và 1.5"]) == "Tăng 20,4% và 1,5 tỷ"
    assert nf.rewrite("Lãi 1,793 tỷ", [FULL]) == "Lãi 1,793 tỷ"
    assert nf.rewrite("Lãi 11,793 tỷ", []) == "Lãi 11,793 tỷ"


def test_a_unit_in_thousands_keeps_the_decimal_comma():
    assert nf.rewrite("Lãi 11,793 nghìn tỷ", [FULL]) == "Lãi 11,793 nghìn tỷ"
    assert nf.rewrite("Lãi 11,793 ngàn tỷ", [FULL]) == "Lãi 11,793 ngàn tỷ"


def claim_row(claim, arm=cr.LABELLED_ARMS[0], after=("F1",)):
    return {"variant": "main", "sample_id": "s", "ticker": "GAS", "decision_at": "2025-01-31",
            "arm": arm, "claim": claim, "place": 0, "lines": {"F1": FULL, "R1": "báo cáo"},
            "after": list(after)}  # fmt: skip


def test_only_cited_lines_count():
    rows = [
        claim_row("Lãi 11,793 tỷ"),
        claim_row("Lãi 11,793 tỷ", after=("R1",)),
        claim_row("Lãi tốt"),
    ]
    found = nf.changed(rows)
    assert [c["rewritten"] for c in found] == ["Lãi 11.793 tỷ"]
    assert nf.counts(rows, found) == {f"main:{cr.LABELLED_ARMS[0]}": {"claims": 3, "rewritten": 1}}


def test_the_two_versions_go_to_different_parts():
    rows = [claim_row("Lãi 11,793 tỷ"), claim_row("Lãi 11,793 tỷ", arm="A5_no_verifier")]
    items = nf.sheet_items(nf.changed(rows))
    assert sorted(i["claim"] for i in items) == ["Lãi 11,793 tỷ", "Lãi 11.793 tỷ"]
    assert len({i["cited_evidence"] for i in items}) == 1
    first, second = cr.halves([{**i, "claim": i["original"]} for i in items])
    assert len(first) == len(second) == 1
    raw = cl.sheet_csv(items).decode("utf-8-sig")
    assert not any(word in raw for word in ("before", "after", "main", "HAF"))
    key = {i["item_id"]: {"sample_id": "s", "uses": i["uses"]} for i in items}
    given = {i["item_id"]: "supported" if "." in i["claim"] else "contradicted" for i in items}
    assert cr.change(cr.paired(key, given, {"s": "2025-01"})) == -1
