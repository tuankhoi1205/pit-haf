"""Runtime diagnostic: main plan on a named server, validation only, compared with locked runs."""

import hashlib
import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from pit_haf.llm.ollama import OllamaConfig
from pit_haf.research import final_evaluation as fe
from pit_haf.research import final_evidence as ev
from pit_haf.research import final_pipeline as fp
from pit_haf.research import final_pipeline_instruct as ins
from pit_haf.research import final_runtime_diagnostic as rd
from pit_haf.research import final_test_lock as lock
from pit_haf.research import structured_coverage as archive

ROOT = Path(__file__).resolve().parents[1]
MAIN_RAW = (ROOT / fp.PROFILE).read_bytes()
LOCKED, RERUN = "20261201T000000Z-0000000a", "20261201T000000Z-0000000b"
OUTPUTS = {
    "Decision": {"direction": "UP", "confidence": 0.6, "abstain_reason": "none",
                 "claims": [{"text": "Doanh thu tăng", "evidence": ["R1"]}], "summary": "ok"},
    "Findings": {"stance": "positive", "claims": [{"text": "Doanh thu tăng", "evidence": ["R1"]}],
                 "summary": "ok"},
    "Verification": {"verdicts": [{"claim": 1, "verdict": "supported", "note": "ok"}]},
    "Risk": {"level": "normal", "risks": [], "conflicts": []},
}  # fmt: skip


class FakeAdapter:
    def extract(self, messages, destination, *, schema):
        destination.mkdir(parents=True)
        output = schema.model_validate(OUTPUTS[schema.__name__]).model_dump()
        result = {"status": "schema_valid", "output": output}
        (destination / "result.json").write_text(json.dumps(result), encoding="utf-8")
        return result


class FakePool:
    def __init__(self):
        base = {"catalog": 0, "ticker": "FPT", "publication_date": ""}
        self.docs = [
            {**base, "version_id": "ar2023", "family": "report", "kind": "annual_report",
             "period": "2023", "available_at": "2024-03-29T00:00:00+07:00", "title": "ar2023"},
        ]  # fmt: skip

    def for_ticker(self, ticker):
        return [d for d in self.docs if d["ticker"] == ticker]

    def pages(self, catalog, version_id):
        return ()


class FakeInputs:
    def __init__(self, root, plan):
        self.pool, self.tool = FakePool(), []
        rows = [{"code": "FPT", "session": f"2024-07-{d:02d}", "close": str(100 + d),
                 "adjusted_close": str(100 + d)} for d in range(1, 32)]  # fmt: skip
        self.bars = {"FPT": rows, "VNINDEX": [{**r, "code": "VNINDEX"} for r in rows]}
        base = {"ticker": "FPT", "label_status": "available", "label": "UP"}
        self.samples = [
            {**base, "sample_id": "FPT:2024-07-31:p", "month": "2024-07", "split": "validation",
             "decision_session": "2024-07-31", "decision_at": "2024-07-31T16:00:00+07:00"},
            {**base, "sample_id": "FPT:2023-07-31:p", "month": "2023-07", "split": "development",
             "decision_session": "2023-07-31", "decision_at": "2023-07-31T16:00:00+07:00"},
            {**base, "sample_id": "FPT:2025-01-31:p", "month": "2025-01", "split": "test",
             "decision_session": "2025-01-31", "decision_at": "2025-01-31T16:00:00+07:00"},
        ]  # fmt: skip


def test_the_named_server_gets_the_main_pipelines_request_settings():
    plan = fp.Plan.model_validate_json(MAIN_RAW)
    main = OllamaConfig(model=plan.model.name, num_ctx=plan.model.num_ctx,
                        num_predict=plan.model.num_predict, max_retries=0,
                        timeout_seconds=plan.model.timeout_seconds)  # fmt: skip
    other = ins.model_adapter(plan, "http://127.0.0.1:11435").config
    assert other.base_url == "http://127.0.0.1:11435" != main.base_url
    assert other.model_dump(exclude={"base_url"}) == main.model_dump(exclude={"base_url"})
    assert set(rd.ARMS) <= set(plan.arms) and set(rd.COMPARED) <= set(rd.ARMS)


def test_fixture_run_is_a_main_plan_validation_run_and_replays(tmp_path, monkeypatch):
    root = tmp_path.resolve()
    (root / "configs").mkdir()
    (root / fp.PROFILE).write_bytes(MAIN_RAW)
    hit = {"version_id": "ar2023", "family": "report", "kind": "annual_report", "period": "2023",
           "title": "t", "page": 3, "start": 0, "end": 20, "text": "Doanh thu tăng 20%",
           "page_text_hash": "0" * 64, "score": 1.0, "available_at": "2024-03-29T00:00:00+07:00",
           "future_or_unproven": False}  # fmt: skip
    monkeypatch.setattr(
        ev, "retrieve", lambda pool, docs, ticker, query, limit, at=None: [hit] if docs else []
    )
    monkeypatch.setattr(fp, "Inputs", FakeInputs)
    with pytest.raises(ValueError, match="explicit test fixture"):
        rd.build(root, adapter=FakeAdapter())
    with pytest.raises(ValueError, match="Name the Ollama server"):
        rd.build(root)
    folder, summary = rd.build(root, adapter=FakeAdapter(), test_fixture=True)
    # Only the validation sample runs: development and test are never selected.
    assert summary["samples"] == 1 and summary["directions"]["HAF_pit_hierarchical:UP"] == 1
    manifest = json.loads((folder / "manifest.json").read_bytes())
    assert manifest["selection"]["split"] == "validation"
    assert manifest["selection"]["sample_ids"] == ["FPT:2024-07-31:p"]
    assert manifest["selection"]["arms"] == rd.ARMS
    assert manifest["plan_sha256"] == hashlib.sha256(MAIN_RAW).hexdigest()
    assert (folder / "plan.json").read_bytes() == MAIN_RAW
    variant = json.loads((folder / "variant.json").read_bytes())
    assert variant["variant"] == "runtime-diagnostic" and variant["ollama_base_url"] is None
    assert (folder / "code" / "final_runtime_diagnostic.py").exists()
    assert fp.replay(root, folder, test_fixture=True) == summary
    sample = next((folder / "samples").glob("*.json"))
    sample.write_text(sample.read_text(encoding="utf-8") + " ", encoding="utf-8")
    with pytest.raises(ValueError, match="archive hash differs"):
        fp.replay(root, folder, test_fixture=True)


def fake_run(root, run_id, version, raw=MAIN_RAW):
    folder = root / "outputs" / fp.NAMESPACE / run_id
    (folder / "model").mkdir(parents=True)
    (folder / "plan.json").write_bytes(raw)
    (folder / "model" / "inspection.json").write_text(
        json.dumps({"server_version": version}), encoding="utf-8"
    )
    manifest = {"run_kind": "final_arms_run", "plan_sha256": hashlib.sha256(raw).hexdigest(),
                "prompt_sha256": lock.prompt_sha(),
                "selection": {"split": "validation", "arms": rd.ARMS, "sample_ids": ["S0"]}}  # fmt: skip
    (folder / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    archive.seal(folder.resolve())
    return run_id


def rows(directions, split="validation"):
    labels = ["UP", "DOWN", "UP", "DOWN"]
    return [
        {"sample_id": f"S{i}", "month": f"2024-0{7 + i % 2}", "split": split, "label": label,
         "arms": {a: {"direction": d} for a in rd.ARMS}}
        for i, (label, d) in enumerate(zip(labels, directions, strict=True))
    ]  # fmt: skip


def test_comparison_counts_directions_and_macro_f1_against_the_locked_runs(tmp_path, monkeypatch):
    root = tmp_path.resolve()
    fake_run(root, LOCKED, "0.40.21")
    fake_run(root, RERUN, "0.40.24")
    sides = {LOCKED: rows(["UP", "UP", "UP", "UP"]), RERUN: rows(["UP", "DOWN", "UP", "ABSTAIN"])}
    monkeypatch.setattr(fe, "joined_rows", lambda root, runs: (sides[runs[0]], "panel"))
    folder, result = rd.compare(root, [LOCKED], [RERUN], resamples=50)
    assert result["ollama_versions"] == {"locked": "0.40.21", "rerun": "0.40.24"}
    assert result["samples"] == 4 and result["months"] == 2
    haf = result["arms"]["HAF_pit_hierarchical"]
    assert haf == {"samples": 4, "same_direction": 2, "both_answered": 3,
                   "locked": {"UP": 4}, "rerun": {"ABSTAIN": 1, "DOWN": 1, "UP": 2}}  # fmt: skip
    assert set(result["arms"]) == set(rd.ARMS)
    # Both answered S0..S2: the rerun is right on all three, the locked run on two.
    estimate = result["macro_f1_rerun_minus_locked"]["HAF_pit_hierarchical"]["estimate"]
    assert estimate == pytest.approx(1.0 - (0.8 + 0.0) / 2)
    assert set(result["holm_adjusted_p"]) == set(rd.COMPARED)
    assert result["development_diagnostic_only"] is True
    stored = json.loads((folder / "manifest.json").read_bytes())
    assert set(stored["runs"]) == {LOCKED, RERUN}
    assert json.loads((folder / "integrity.json").read_bytes())["files"] == archive.files(folder)
    assert json.loads((folder / "comparison.json").read_bytes()) == result


def test_comparison_refuses_sides_that_are_not_a_locked_run_and_its_rerun(tmp_path, monkeypatch):
    root = tmp_path.resolve()
    fake_run(root, LOCKED, "0.40.21")
    fake_run(root, RERUN, "0.40.24")
    same, other = "20261201T000000Z-0000000c", "20261201T000000Z-0000000d"
    fake_run(root, same, "0.40.21")
    fake_run(root, other, "0.40.24", raw=(ROOT / ins.PROFILE).read_bytes())
    sides = {LOCKED: rows(["UP"] * 4), RERUN: rows(["UP"] * 4)}
    monkeypatch.setattr(fe, "joined_rows", lambda root, runs: (sides[runs[0]], "panel"))
    with pytest.raises(ValueError, match="two different Ollama versions"):
        rd.compare(root, [LOCKED], [same], resamples=50)
    with pytest.raises(ValueError, match="different Ollama versions"):
        rd.compare(root, [LOCKED, RERUN], [RERUN], resamples=50)
    with pytest.raises(ValidationError):
        rd.compare(root, [LOCKED], [other], resamples=50)
    sides[RERUN] = sides[RERUN][:3]
    with pytest.raises(ValueError, match="same samples"):
        rd.compare(root, [LOCKED], [RERUN], resamples=50)
    sides[LOCKED], sides[RERUN] = rows(["UP"] * 4, "test"), rows(["UP"] * 4, "test")
    with pytest.raises(ValueError, match="validation runs only"):
        rd.compare(root, [LOCKED], [RERUN], resamples=50)
