import json
from pathlib import Path

import pytest

from pit_haf.research import final_claim_labels as cl
from pit_haf.research import final_evidence as ev
from pit_haf.research import final_number_check as nc
from pit_haf.research import final_pipeline as fp
from pit_haf.research import final_price_line as pl

ROOT = Path(__file__).resolve().parents[1]
DAYS = [f"2024-{m:02d}-{d:02d}" for m in (1, 2, 3) for d in range(1, 29)]
BARS = {
    "FPT": [{"session": s, "close": str(100 + n), "adjusted_close": str(100 + n)} for n, s in enumerate(DAYS)],
    pl.INDEX: [{"session": s, "close": str(1000 + (-1) ** n * n)} for n, s in enumerate(DAYS)],
}  # fmt: skip


def test_config_is_the_instruct_config_with_haf_alone():
    _, plan = pl.load_plan(ROOT)
    assert plan.arms == [pl.ARM] and "no test run" in plan.test_split


def test_the_line_names_every_number_and_gives_the_index_the_same_statistics():
    old = ev.price_summary(BARS, "FPT", pl.INDEX, DAYS[-1])
    with pl.active():
        new = fp.ev.price_summary(BARS, "FPT", pl.INDEX, DAYS[-1])
        text = fp.technical_item(new)[0]["text"]
    assert {k: new[k] for k in old} == old
    index = {"X": [{**r, "adjusted_close": r["close"]} for r in BARS[pl.INDEX]], pl.INDEX: BARS[pl.INDEX]}  # fmt: skip
    own = ev.price_summary(index, "X", pl.INDEX, DAYS[-1])
    assert new["vnindex_volatility_20"] == own["volatility_20"]
    assert (new["vnindex_return_5"], new["vnindex_return_60"]) == (own["return_5"], own["return_60"])  # fmt: skip
    stock, index_part = text.split("; VNINDEX: ")
    assert fp.technical_item(old)[0]["text"].startswith(stock + "; VNINDEX 20 phiên ")
    for part in (stock, index_part):
        assert all(f"{n} phiên " in part for n in (5, 20, 60)) and "độ lệch chuẩn" in part


def test_later_bars_never_change_the_line():
    day = DAYS[-10]
    cut = {k: [r for r in v if r["session"] <= day] for k, v in BARS.items()}
    assert pl.price_summary(BARS, "FPT", pl.INDEX, day) == pl.price_summary(cut, "FPT", pl.INDEX, day)  # fmt: skip


def test_missing_history_and_missing_session():
    short = {k: v[:10] for k, v in BARS.items()}
    text = pl.technical_item(pl.price_summary(short, "FPT", pl.INDEX, DAYS[9]))[0]["text"]
    assert text.count("không đủ dữ liệu") == 4
    assert pl.technical_item(pl.price_summary(BARS, "FPT", pl.INDEX, "2030-01-01")) == []


def test_the_frozen_line_returns_after_an_error():
    with pytest.raises(RuntimeError), pl.active():
        assert fp.technical_item is pl.technical_item
        with pytest.raises(ValueError, match="already replaced"), pl.active():
            pass
        raise RuntimeError("stop")
    assert (fp.technical_item, ev.price_summary) == (pl.frozen_item, pl.frozen_summary)


def test_identical_requests_reuse_the_base_response(tmp_path):
    _, plan = pl.load_plan(ROOT)
    base, own = tmp_path / "base", tmp_path / "own"
    asked = []

    class Adapter:
        def extract(self, messages, destination, *, schema):
            asked.append(messages[0]["content"])
            destination.mkdir(parents=True)
            return {"status": "schema_valid", "output": {"from": "model"}}

    caller = pl.ReusingCaller(plan, own, Adapter(), base)
    same, changed = ([{"role": "user", "content": c}] for c in ("same", "changed"))
    stored = base / "calls" / caller.key(same, fp.prompts.Findings)
    stored.mkdir(parents=True)
    pl.dump(stored / "result.json", {"status": "schema_valid", "output": {"from": "base"}})
    assert caller(same, fp.prompts.Findings)[1]["output"] == {"from": "base"}
    assert caller(changed, fp.prompts.Findings)[1]["output"] == {"from": "model"}
    assert caller(same, fp.prompts.Findings)[2] is True
    assert asked == ["changed"] and len(caller.reused) == 1
    assert (own / "calls" / caller.reused[0] / "result.json").exists()


def fake_side(folder, line, spoken):
    """One HAF sample whose technical specialist and final decision both say ``spoken``."""
    for key, text in (("k1", f"BẰNG CHỨNG:\n[T] {line}\n\nTrả JSON"),
                      ("k2", f"BẰNG CHỨNG:\n[R1] báo cáo: a\n[T] {line}\n\nTrả JSON")):  # fmt: skip
        call = folder / "calls" / key
        (call / "attempt-01").mkdir(parents=True)
        pl.dump(call / "attempt-01/request.json", {"messages": [{"role": "user", "content": text}]})
        pl.dump(call / "result.json", {"output": {"claims": [{"text": spoken, "evidence": ["T"]}]}})
    claims = [{"text": spoken, "evidence": ["T"]}, {"text": "Doanh thu tăng", "evidence": ["R1"]}]
    calls = [{"arm": pl.ARM, "schema": s, "key": k} for s, k in (("Findings", "k1"), ("Decision", "k2"))]  # fmt: skip
    return folder, {"sample_id": "s", "ticker": "FPT", "decision_at": "2024-10-31T16:00:00",
                    "calls": calls, "arms": {pl.ARM: {"claims": claims}}}  # fmt: skip


def test_the_sheet_mixes_both_sides_and_hides_them(tmp_path):
    results = {"fixed": {"s": fake_side(tmp_path / "f", "giá mới", "Biến động thấp hơn VNINDEX")},
               "base": {"s": fake_side(tmp_path / "b", "giá cũ", "Biến động thấp hơn VNINDEX")}}  # fmt: skip
    items = pl.sheet_items(results)
    assert len(items) == 2 and all(len(i["uses"]) == 2 for i in items)
    assert {i["cited_evidence"] for i in items} == {"[T] giá mới", "[T] giá cũ"}
    raw = cl.sheet_csv(items).decode("utf-8-sig")
    assert not any(word in raw for word in ("fixed", "base", "specialist", "final"))


def test_the_conclusion_follows_the_interval():
    def row(month, side, unsupported, kind="specialist"):
        return {"sample_id": month, "month": month, "side": side, "kind": kind, "volatility": True, "unsupported": unsupported}  # fmt: skip

    rows = [row(m, s, s == "base", k) for m in "abc" for s in pl.SIDES for k in pl.KINDS]
    result = pl.analyse(rows, resamples=50)
    assert result["specialist_fixed_minus_base"]["estimate"] == -1
    assert result["conclusion"] == "fewer_unsupported"
    assert result["counts"]["final:base"]["volatility_vs_index_unsupported"] == 3
    assert pl.verdict({"low": -0.1, "high": 0.0}) == "inconclusive"
    assert pl.verdict({"low": 0.1, "high": 0.2}) == "more_unsupported"


def test_number_check_reads_the_header_the_model_saw():
    line = "annual_report 2024 trang 38: lợi nhuận tăng 2,2% so với kế hoạch, đạt 1.250 tỉ"
    assert nc.missing("Lợi nhuận tăng 2,2% so với kế hoạch năm 2024", [line]) == []
    assert nc.missing("Lợi nhuận đạt 1250 tỉ năm 2025", [line]) == ["2025"]
    assert nc.missing("Lợi nhuận đạt 1.350 tỉ", [line]) == ["1.350"]
    assert nc.missing("Có 3 dự án", []) == []


def test_number_check_scores_a_labelled_sheet():
    items = [{"item_id": "a", "claim": "Năm 2024 lãi", "cited_evidence": "[R1] báo cáo 2024: lãi"},
             {"item_id": "b", "claim": "Lãi 500 tỉ", "cited_evidence": "[R1] báo cáo 2024: lãi"}]  # fmt: skip
    rows = [{"item_id": k, "unsupported": k == "b", "flags": {"digits": True, "model": False}} for k in "ab"]  # fmt: skip
    table = nc.sheet_table(items, rows)
    assert (table["frozen"]["youden"], table["corrected"]["youden"]) == (0, 1)
    assert json.dumps(table)
