from pathlib import Path

import pytest

from pit_haf.research import final_claim_labels as cl
from pit_haf.research import final_pipeline as fp
from pit_haf.research import final_statement_units as su

ROOT = Path(__file__).resolve().parents[1]
LINES = {
    "version_id": "v", "year": "2023",
    "lines": {
        "net_cash_flow": {"value": "(14.126.565.762.736)", "unit": "VND", "page": 9, "label": "Lưu chuyển tiền thuần", "line_code": "50"},
        "profit_after_tax": {"value": "11.793.095.479.543", "unit": "VND", "page": 8, "label": "Lợi nhuận sau thuế", "line_code": "60"},
    },
}  # fmt: skip


@pytest.mark.parametrize("model", ["main", "instruct"])
def test_each_config_is_the_frozen_config_with_haf_alone(model):
    _, plan = su.load_plan(ROOT, model)
    assert plan.arms == [su.ARM] and "no test run" in plan.test_split


@pytest.mark.parametrize(
    ("value", "unit", "text"),
    [
        ("11.793.095.479.543", "VND", "11.793 tỷ đồng"),
        ("18.190.866", "triệu đồng", "18.191 tỷ đồng"),
        ("849.482.012", "triệu VND", "849.482 tỷ đồng"),
        ("(14.126.565.762.736)", "VND", "-14.127 tỷ đồng"),
        ("(60.244.674.309)", "VND", "-60,2 tỷ đồng"),
        ("606.101.390.592", "VND", "606 tỷ đồng"),
    ],
)
def test_amounts_are_written_in_billions_the_vietnamese_way(value, unit, text):
    assert su.billions(value, unit) == text


@pytest.mark.parametrize(("value", "unit"), [("11,793", "VND"), ("11.793", "USD"), ("11.793", None)])
def test_an_unknown_amount_or_unit_stops_the_run(value, unit):
    with pytest.raises(ValueError, match="Unknown statement amount"):
        su.billions(value, unit)


def test_only_the_amount_changes_and_the_frozen_line_returns():
    old = fp.statement_items(LINES)
    with su.active("fixed"):
        new = fp.statement_items(LINES)
        with pytest.raises(ValueError, match="already replaced"), su.active("base"):
            pass
    assert fp.statement_items is su.frozen_items
    assert new[1]["text"] == old[1]["text"].replace("11.793.095.479.543 VND", "11.793 tỷ đồng")
    assert [{**i, "text": ""} for i in new] == [{**i, "text": ""} for i in old]
    with su.active("base"):
        assert fp.statement_items(LINES) == old
    assert su.statement_items(None) == []


def fake_side(folder, line, spoken, cited):
    """One HAF sample whose fundamental specialist and final answer both say ``spoken``."""
    for key, text in (("k1", f"BẰNG CHỨNG:\n[R1] báo cáo: a\n[F1] {line}\n\nTrả JSON"),
                      ("k2", f"BẰNG CHỨNG:\n[R1] báo cáo: a\n[F1] {line}\n[T] giá\n\nTrả JSON")):  # fmt: skip
        call = folder / "calls" / key
        (call / "attempt-01").mkdir(parents=True)
        su.dump(call / "attempt-01/request.json", {"messages": [{"role": "user", "content": text}]})
        su.dump(call / "result.json", {"output": {"claims": [{"text": spoken, "evidence": [cited]}]}})  # fmt: skip
    claims = [{"text": spoken, "evidence": [cited]}, {"text": "Doanh thu tăng", "evidence": ["R1"]}]
    calls = [{"arm": su.ARM, "schema": s, "key": k} for s, k in (("Findings", "k1"), ("Decision", "k2"))]  # fmt: skip
    return folder, {"sample_id": "s", "ticker": "GAS", "decision_at": "2024-10-31T16:00:00",
                    "calls": calls, "arms": {su.ARM: {"claims": claims, "direction": "UP"}}}  # fmt: skip


def test_the_sheet_keeps_statement_claims_of_both_sides_and_hides_the_side(tmp_path):
    results = {
        ("main", "fixed", "s"): fake_side(tmp_path / "f", "LNST: 11.793 tỷ đồng", "Lãi 11.793 tỷ", "/F1"),
        ("main", "base", "s"): fake_side(tmp_path / "b", "LNST: 11.793.095.479.543 VND", "Lãi 11,793 tỷ", "F1"),
    }  # fmt: skip
    items = su.sheet_items(results)
    assert len(items) == 2 and all(len(i["uses"]) == 2 for i in items)
    assert {i["claim"]: i["english"] for i in items} == {"Lãi 11.793 tỷ": False, "Lãi 11,793 tỷ": True}  # fmt: skip
    raw = cl.sheet_csv(items).decode("utf-8-sig")
    assert not any(word in raw for word in ("fixed", "base", "specialist", "main", "english"))
    assert su.directions(results)["main"]["changed"] == 0


def test_the_conclusion_needs_fewer_errors_and_no_loss_of_supported_claims():
    def row(month, side, bad):
        return {"sample_id": month, "month": month, "ticker": "GAS", "model": "main", "side": side,
                "kind": "final", "english": False, "claim": "c", "unsupported": bad,
                "label": "contradicted" if bad else "supported"}  # fmt: skip

    rows = [row(m, s, s == "base") for m in "abc" for s in su.SIDES]
    result = su.analyse(rows, resamples=50)
    assert result["fixed_minus_base"]["estimate"] == -1 and result["conclusion"] == "useful"
    assert result["counts"]["main:final:base"]["contradicted"] == 3
    assert su.verdict({"low": -0.3, "high": -0.1}, {"fixed": 4, "base": 9}) == "better_but_used_less"  # fmt: skip
    assert su.verdict({"low": -0.3, "high": 0.0}, {"fixed": 9, "base": 9}) == "inconclusive"
    assert su.verdict({"low": 0.1, "high": 0.3}, {"fixed": 9, "base": 9}) == "harmful"
