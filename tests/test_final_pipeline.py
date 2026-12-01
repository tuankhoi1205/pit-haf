"""Final pipeline v1.0: gate, evidence blocks, claim checks, call budgets, reuse and test lock."""

import json
from pathlib import Path

import pytest

from pit_haf.research import final_evidence as ev
from pit_haf.research import final_pipeline as fp
from pit_haf.research import final_prompts as prompts

ROOT = Path(__file__).resolve().parents[1]
PLAN = fp.Plan.model_validate_json(
    (ROOT / fp.PROFILE)
    .read_bytes()
    .replace(b"STATEMENT_RUN", b"20261128T000000Z-00000000")
    .replace(b"STATEMENT_SEAL", b"0" * 64)
)


class FakePool:
    def __init__(self, docs, pages=None):
        self.docs, self._pages = docs, pages or {}

    def for_ticker(self, ticker):
        return [d for d in self.docs if d["ticker"] == ticker]

    def pages(self, catalog, version_id):
        return self._pages.get(version_id, ())


def doc(version, family, available, period="2023", published=None):
    return {"catalog": 0, "version_id": version, "ticker": "FPT", "family": family,
            "kind": "annual_report" if family == "report" else "news_article", "period": period,
            "publication_date": published or "", "available_at": available, "title": version}  # fmt: skip


def test_gate_admits_only_evidenced_reports_and_recent_news_by_decision_time():
    pool = FakePool([
        doc("ar2022", "report", "2023-03-29T00:00:00+07:00", "2022"),
        doc("ar2023", "report", "2024-03-28T00:00:00+07:00", "2023"),
        doc("unproven", "report", None, "2023"),
        doc("ar2019", "report", "2020-04-01T00:00:00+07:00", "2019"),
        doc("old_news", "news", "2023-01-02T00:00:00+07:00", published="2023-01-01"),
        doc("news", "news", "2023-07-20T00:00:00+07:00", published="2023-07-19"),
        doc("late_news", "news", "2023-08-01T00:00:00+07:00", published="2023-07-31"),
    ])  # fmt: skip
    rules = PLAN.gate
    at = "2023-07-31T16:00:00+07:00"
    assert [d["version_id"] for d in ev.admitted(pool, "FPT", at, rules)] == ["ar2022", "news"]
    ungated = {d["version_id"] for d in ev.admitted(pool, "FPT", at, rules, gated=False)}
    assert ungated == {"ar2022", "ar2023", "unproven", "old_news", "news", "late_news"}
    assert ev.news_available_at("2023-07-31") == "2023-08-01T00:00:00+07:00"


def test_price_summary_stops_at_the_decision_close():
    rows = [{"code": "FPT", "session": f"2023-07-{d:02d}", "close": str(100 + d), "adjusted_close": str(100 + d)} for d in range(1, 31)]  # fmt: skip
    index = [
        {"code": "VNINDEX", "session": r["session"], "close": "1000", "adjusted_close": ""}
        for r in rows
    ]
    bars = {"FPT": rows, "VNINDEX": index}
    summary = ev.price_summary(bars, "FPT", "VNINDEX", "2023-07-25")
    assert summary["close_vnd"] == "125" and summary["return_5"] == pytest.approx(125 / 120 - 1)
    assert summary["return_60"] is None and summary["vnindex_return_20"] == 0
    assert ev.price_summary(bars, "FPT", "VNINDEX", "2023-08-01")["available"] is False


def test_claim_checks_flag_unknown_ids_and_numbers_absent_from_cited_evidence():
    shown = [
        {"id": "R1", "text": "Doanh thu 52.618 tỷ đồng"},
        {"id": "T", "text": "lợi suất 20 phiên 3.10%"},
    ]
    rows = fp.check_claims(
        [{"text": "Doanh thu đạt 52.618 tỷ", "evidence": ["[R1]"]},
         {"text": "Lợi nhuận 9.203 tỷ", "evidence": ["R1"]},
         {"text": "Tin tốt", "evidence": ["N4"]}],
        shown,
    )  # fmt: skip
    assert [r["citation_valid"] for r in rows] == [True, True, False]
    assert rows[0]["numbers_not_in_cited_evidence"] == [] and rows[1][
        "numbers_not_in_cited_evidence"
    ] == ["9.203"]


def test_evidence_block_respects_the_character_budget():
    items = [{"id": f"R{i}", "header": "h", "text": "x" * 900} for i in range(1, 20)]
    text, shown = fp.evidence_block(items, PLAN)
    assert len(text) <= PLAN.retrieval["max_evidence_characters"] and 1 <= len(shown) < 19


class FakeAdapter:
    def __init__(self):
        self.calls = []

    def extract(self, messages, destination, *, schema):
        self.calls.append(schema.__name__)
        destination.mkdir(parents=True)
        output = {
            "Decision": {"direction": "UP", "confidence": 0.6, "abstain_reason": "none",
                         "claims": [{"text": "Doanh thu tăng", "evidence": ["R1"]}], "summary": "ok"},
            "Findings": {"stance": "positive", "claims": [{"text": "Doanh thu tăng", "evidence": ["R1"]}], "summary": "ok"},
            "Verification": {"verdicts": [{"claim": 1, "verdict": "supported", "note": "ok"}]},
            "Risk": {"level": "normal", "risks": [], "conflicts": []},
        }[schema.__name__]  # fmt: skip
        result = {"status": "schema_valid", "output": schema.model_validate(output).model_dump()}
        (destination / "result.json").write_text(json.dumps(result), encoding="utf-8")
        return result


class FakeInputs:
    def __init__(self):
        from pit_haf.data.evidence import EvidencePage  # noqa: F401  (schema reference only)

        self.pool = FakePool([doc("ar2022", "report", "2023-03-29T00:00:00+07:00", "2022"),
                              doc("news", "news", "2023-07-20T00:00:00+07:00", published="2023-07-19")])  # fmt: skip
        self.tool = []
        rows = [{"code": "FPT", "session": f"2023-07-{d:02d}", "close": str(100 + d), "adjusted_close": str(100 + d)} for d in range(1, 32)]  # fmt: skip
        self.bars = {"FPT": rows, "VNINDEX": [{**r, "code": "VNINDEX"} for r in rows]}


def test_arms_respect_budgets_and_reuse_identical_specialist_calls(tmp_path, monkeypatch):
    hit = {"version_id": "ar2022", "family": "report", "kind": "annual_report", "period": "2022",
           "title": "t", "page": 3, "start": 0, "end": 20, "text": "Doanh thu tăng 20%", "page_text_hash": "0" * 64,
           "score": 1.0, "available_at": "2023-03-29T00:00:00+07:00", "future_or_unproven": False}  # fmt: skip
    monkeypatch.setattr(
        ev, "retrieve", lambda pool, docs, ticker, query, limit, at=None: [hit] if docs else []
    )
    adapter = FakeAdapter()
    caller = fp.Caller(PLAN, tmp_path, adapter)
    runner = fp.Arms(PLAN, FakeInputs(), caller)
    sample = {"sample_id": "FPT:2023-07-31:p", "ticker": "FPT", "month": "2023-07", "split": "development",
              "decision_session": "2023-07-31", "decision_at": "2023-07-31T16:00:00+07:00"}  # fmt: skip
    result = runner.run(sample, PLAN.arms)
    arms = result["arms"]
    assert arms["Q3_momentum_20"]["direction"] == "UP" and arms["L0_llm_no_retrieval"]["calls"] == 1
    assert (
        arms["HAF_pit_hierarchical"]["calls"] == 6
        and arms["HAF_pit_hierarchical"]["new_model_calls"] == 6
    )
    assert arms["A5_no_verifier"]["calls"] == 5 and arms["A5_no_verifier"]["new_model_calls"] == 2
    assert arms["A7_no_statement_tool"]["new_model_calls"] <= 4
    # The fake verifier returns a verdict for claim 1 only; claims without a verdict are dropped.
    assert arms["HAF_pit_hierarchical"]["claims_passed_verifier"] == 1
    assert arms["HAF_pit_hierarchical"]["specialist_claims"] == 3
    assert len(adapter.calls) == len(caller.results)
    replayed = fp.Caller(PLAN, tmp_path / "again", replay_from=tmp_path)
    again = fp.Arms(PLAN, FakeInputs(), replayed).run(sample, PLAN.arms)
    assert again == result and len(adapter.calls) == len(caller.results)


def test_test_split_needs_a_lock_naming_config_and_prompts(tmp_path):
    raw = (ROOT / fp.PROFILE).read_bytes()
    with pytest.raises(ValueError, match="locked"):
        fp.guard_test(tmp_path, raw, "test")
    (tmp_path / "configs").mkdir()
    (tmp_path / fp.TEST_LOCK).write_text(
        json.dumps({"config_sha256": "x", "prompt_sha256": "y"}), encoding="utf-8"
    )
    with pytest.raises(ValueError, match="does not name"):
        fp.guard_test(tmp_path, raw, "test")
    fp.guard_test(tmp_path, raw, "development")
    assert prompts.PROMPT_VERSION == PLAN.prompt_version


def test_every_schema_field_is_required_and_verdict_fields_come_last():
    # The JSON grammar emits required fields first, in schema order: the reasoning must precede
    # the stance, direction, verdict or risk level it supports.
    last = {"Decision": ["direction", "confidence", "abstain_reason"], "Findings": ["stance"],
            "Verdict": ["verdict"], "Risk": ["level"]}  # fmt: skip
    for schema in (prompts.Decision, prompts.Findings, prompts.Verdict, prompts.Risk):
        body = schema.model_json_schema()
        fields = list(body["properties"])
        assert body["required"] == fields
        assert fields[-len(last[schema.__name__]) :] == last[schema.__name__]
    assert prompts.Verification.model_json_schema()["required"] == ["verdicts"]
    assert (
        "không dương" not in prompts.TASK
        and "BẰNG CHỨNG:\n{evidence}\n\nTrả JSON" in prompts.SYNTHESIS
    )


def test_earlier_prompt_sets_stay_readable_but_only_the_current_one_runs():
    raw = (ROOT / fp.PROFILE).read_bytes().replace(b"STATEMENT_RUN", b"20261128T000000Z-00000000")
    old = fp.Plan.model_validate_json(
        raw.replace(prompts.PROMPT_VERSION.encode(), b"final_prompts_v1.2")
    )
    with pytest.raises(ValueError, match="other than the current"):
        fp.runnable(old)
    fp.runnable(PLAN)
    conflicts = prompts.Risk.model_json_schema()["properties"]["conflicts"]
    assert conflicts["items"]["maxLength"] == 100 and conflicts["maxItems"] == 3
