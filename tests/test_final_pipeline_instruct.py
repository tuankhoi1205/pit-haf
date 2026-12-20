"""Instruct-model variant: config differences, adapter request, own test lock, build and replay."""

import hashlib
import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from pit_haf.llm.ollama import HttpReply, OllamaAdapter, OllamaConfig
from pit_haf.research import final_evaluation as fe
from pit_haf.research import final_evaluation_v11 as ev11
from pit_haf.research import final_evidence as ev
from pit_haf.research import final_pipeline as fp
from pit_haf.research import final_pipeline_instruct as ins
from pit_haf.research import final_pipeline_thinking as th
from pit_haf.research import final_prompts as prompts
from pit_haf.research import final_test_lock as lock
from pit_haf.research import structured_coverage as archive

ROOT = Path(__file__).resolve().parents[1]
RAW = (ROOT / ins.PROFILE).read_bytes()
MAIN_RAW = (ROOT / fp.PROFILE).read_bytes()
OUTPUTS = {
    "Decision": {"direction": "UP", "confidence": 0.6, "abstain_reason": "none",
                 "claims": [{"text": "Doanh thu tăng", "evidence": ["R1"]}], "summary": "ok"},
    "Findings": {"stance": "positive", "claims": [{"text": "Doanh thu tăng", "evidence": ["R1"]}],
                 "summary": "ok"},
    "Verification": {"verdicts": [{"claim": 1, "verdict": "supported", "note": "ok"}]},
    "Risk": {"level": "normal", "risks": [], "conflicts": []},
}  # fmt: skip


def plans():
    return fp.Plan.model_validate_json(MAIN_RAW), ins.Plan.model_validate_json(RAW)


def test_registered_variant_differs_only_in_model_and_arms():
    main, variant = plans()
    ins.check(main, variant)
    assert variant.model.name == "qwen3:4b-instruct-2507-q4_K_M" and variant.arms == ins.ARMS
    assert variant.model.digest != main.model.digest
    same = variant.model.model_dump(exclude=set(ins.MODEL_FIELDS))
    assert same == main.model.model_dump(exclude=set(ins.MODEL_FIELDS))
    assert variant.prompt_version == main.prompt_version
    changed = variant.model_copy(update={"retrieval": {**variant.retrieval, "report_passages": 5}})
    with pytest.raises(ValueError, match="beyond model and arms"):
        ins.check(main, changed)
    reseeded = variant.model_copy(update={"model": variant.model.model_copy(update={"seed": 7})})
    with pytest.raises(ValueError, match="beyond model and arms"):
        ins.check(main, reseeded)
    same_model = variant.model.model_copy(update={"digest": main.model.digest})
    with pytest.raises(ValueError, match="another model"):
        ins.check(main, variant.model_copy(update={"model": same_model}))
    with pytest.raises(ValueError, match="registered arms"):
        ins.check(main, variant.model_copy(update={"arms": main.arms}))
    # Each plan schema refuses the other configs, so a run is never read as the wrong kind.
    with pytest.raises(ValidationError):
        fp.Plan.model_validate_json(RAW)
    with pytest.raises(ValidationError):
        ins.Plan.model_validate_json(MAIN_RAW)
    with pytest.raises(ValidationError):
        ins.Plan.model_validate_json((ROOT / th.PROFILE).read_bytes())
    with pytest.raises(ValidationError):
        th.Plan.model_validate_json(RAW)


def test_adapter_calls_the_instruct_tag_with_the_main_settings(tmp_path):
    main, variant = plans()
    sent = {}

    def transport(url, payload, timeout):
        sent.update(json.loads(payload))
        message = {"role": "assistant", "content": json.dumps(OUTPUTS["Decision"])}
        body = {"done": True, "done_reason": "stop", "message": message, "eval_count": 40}
        return HttpReply(200, json.dumps(body).encode(), {})

    config = OllamaConfig(model=variant.model.name, num_ctx=variant.model.num_ctx,
                          num_predict=variant.model.num_predict, max_retries=0,
                          timeout_seconds=variant.model.timeout_seconds)  # fmt: skip
    result = OllamaAdapter(config, transport).extract(
        fp.messages("x"), tmp_path / "calls" / "k", schema=prompts.Decision
    )
    assert sent["model"] == "qwen3:4b-instruct-2507-q4_K_M"
    assert sent["think"] is False and "format" in sent
    assert sent["options"]["num_ctx"] == main.model.num_ctx
    assert sent["options"]["num_predict"] == main.model.num_predict
    assert result["status"] == "schema_valid" and result["output"]["direction"] == "UP"
    assert th.reasoning_stats(tmp_path)["responses_with_reasoning"] == 0


def test_another_local_server_gets_the_same_request(tmp_path):
    _, variant = plans()
    seen = []

    def transport(url, payload, timeout):
        seen.append((url, json.loads(payload)))
        message = {"role": "assistant", "content": json.dumps(OUTPUTS["Decision"])}
        body = {"done": True, "done_reason": "stop", "message": message, "eval_count": 40}
        return HttpReply(200, json.dumps(body).encode(), {})

    usual = ins.model_adapter(variant)
    frozen = ins.model_adapter(variant, "http://127.0.0.1:11435")
    assert usual.config.base_url == OllamaConfig().base_url
    assert frozen.config.model_dump(exclude={"base_url"}) == usual.config.model_dump(
        exclude={"base_url"}
    )
    for name, adapter in (("usual", usual), ("frozen", frozen)):
        OllamaAdapter(adapter.config, transport).extract(
            fp.messages("x"), tmp_path / name / "k", schema=prompts.Decision
        )
    assert seen[0][0] == "http://127.0.0.1:11434/api/chat"
    assert seen[1][0] == "http://127.0.0.1:11435/api/chat"
    assert seen[0][1] == seen[1][1] and seen[1][1]["model"] == variant.model.name
    with pytest.raises(ValidationError):
        ins.model_adapter(variant, "http://example.com:11434")


def test_test_split_needs_the_variants_own_lock(tmp_path):
    with pytest.raises(ValueError, match="no instruct test-lock"):
        ins.guard(tmp_path, RAW, "test")
    (tmp_path / "configs").mkdir()
    main = {
        "config_sha256": hashlib.sha256(MAIN_RAW).hexdigest(),
        "prompt_sha256": lock.prompt_sha(),
    }
    (tmp_path / fp.TEST_LOCK).write_text(json.dumps(main), encoding="utf-8")
    with pytest.raises(ValueError, match="no instruct test-lock"):
        ins.guard(tmp_path, RAW, "test")
    with pytest.raises(ValueError, match="does not name"):
        fp.guard_test(tmp_path, RAW, "test")
    (tmp_path / ins.TEST_LOCK).write_text(json.dumps(main), encoding="utf-8")
    with pytest.raises(ValueError, match="does not name"):
        ins.guard(tmp_path, RAW, "test")
    own = {**main, "config_sha256": hashlib.sha256(RAW).hexdigest(), "ollama_version": "0.40.21"}
    (tmp_path / ins.TEST_LOCK).write_text(json.dumps(own), encoding="utf-8")
    assert ins.guard(tmp_path, RAW, "test")["ollama_version"] == "0.40.21"
    assert ins.guard(tmp_path, RAW, "validation") is None


def fake_run(root, run_id, sample_ids, version="0.40.21", raw=RAW):
    folder = root / "outputs" / fp.NAMESPACE / run_id
    (folder / "model").mkdir(parents=True)
    (folder / "plan.json").write_bytes(raw)
    (folder / "model" / "inspection.json").write_text(
        json.dumps({"server_version": version}), encoding="utf-8"
    )
    manifest = {"run_kind": "final_arms_run", "plan_sha256": hashlib.sha256(raw).hexdigest(),
                "prompt_sha256": lock.prompt_sha(),
                "selection": {"split": "validation", "arms": ins.ARMS, "sample_ids": sample_ids}}  # fmt: skip
    (folder / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    archive.seal(folder.resolve())
    return run_id


def test_coverage_runtime_version_and_panel_read_variant_runs(tmp_path):
    root = tmp_path.resolve()
    a = fake_run(root, "20261201T000000Z-0000000a", ["S1", "S2"])
    b = fake_run(root, "20261201T000000Z-0000000b", ["S3"], version="0.40.22")
    seen, seals = lock.coverage(root, [a, b], hashlib.sha256(RAW).hexdigest())
    assert seen == {"S1": a, "S2": a, "S3": b} and set(seals) == {a, b}
    assert [th.run_version(root, r) for r in (a, b)] == ["0.40.21", "0.40.22"]
    assert fe.run_panel(root / "outputs" / fp.NAMESPACE / a) == plans()[1].market_panel


def test_test_evaluation_can_name_the_variant_lock(tmp_path):
    rows = [{"split": "validation", "run": "v1"}, {"split": "test", "run": "t1"}]
    (tmp_path / "configs").mkdir()
    main = {"evaluation_config_sha256": hashlib.sha256(b"{}").hexdigest(),
            "validation_runs": {"m1": "x"}}  # fmt: skip
    (tmp_path / fp.TEST_LOCK).write_text(json.dumps(main), encoding="utf-8")
    with pytest.raises(ValueError, match="validation runs"):
        ev11.check_test_lock(tmp_path, rows, b"{}")
    with pytest.raises(ValueError, match="under the test lock"):
        ev11.check_test_lock(tmp_path, rows, b"{}", ins.TEST_LOCK)
    own = {**main, "validation_runs": {"v1": "y"}}
    (tmp_path / ins.TEST_LOCK).write_text(json.dumps(own), encoding="utf-8")
    ev11.check_test_lock(tmp_path, rows, b"{}", ins.TEST_LOCK)


def test_comparison_pairs_instruct_and_main_runs_of_the_same_samples(tmp_path, monkeypatch):
    root = tmp_path.resolve()
    main = fake_run(root, "20261201T000000Z-0000000a", ["S1"], raw=MAIN_RAW)
    variant = fake_run(root, "20261201T000000Z-0000000b", ["S1"])
    labels = ["UP", "DOWN", "UP", "DOWN"]

    def rows(directions):
        return [
            {"sample_id": f"S{i}", "month": f"2024-0{7 + i % 2}", "split": "validation",
             "label": label, "arms": {a: {"direction": d} for a in ins.COMPARED}}
            for i, (label, d) in enumerate(zip(labels, directions, strict=True))
        ]  # fmt: skip

    sides = {main: rows(["UP", "UP", "UP", "UP"]), variant: rows(["UP", "DOWN", "UP", "ABSTAIN"])}
    monkeypatch.setattr(fe, "joined_rows", lambda root, runs: (sides[runs[0]], "panel"))
    folder, result = ins.compare(root, [main], [variant], resamples=50)
    split = result["splits"]["validation"]
    haf = split["macro_f1_instruct_minus_main"]["HAF_pit_hierarchical"]
    # Both answered S0..S2: the instruct side is right on all three, the main side on two.
    assert haf["estimate"] == pytest.approx(1.0 - (0.8 + 0.0) / 2)
    assert split["same_direction_share"]["HAF_pit_hierarchical"] == 0.5
    assert split["samples"] == 4 and result["development_diagnostic_only"] is True
    assert set(split["holm_adjusted_p"]) == set(ins.COMPARED)
    stored = json.loads((folder / "manifest.json").read_bytes())
    assert set(stored["runs"]) == {main, variant}
    assert (folder / "integrity.json").exists()
    with pytest.raises(ValidationError):
        ins.compare(root, [variant], [variant], resamples=50)
    sides[variant] = sides[variant][:3]
    with pytest.raises(ValueError, match="same samples"):
        ins.compare(root, [main], [variant], resamples=50)
    sides[variant] = [{**r, "split": "test"} for r in rows(["UP", "DOWN", "UP", "DOWN"])]
    sides[main] = [{**r, "split": "test"} for r in sides[main]]
    with pytest.raises(ValueError, match="both test locks"):
        ins.compare(root, [main], [variant], resamples=50)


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
            {**base, "version_id": "ar2022", "family": "report", "kind": "annual_report",
             "period": "2022", "available_at": "2023-03-29T00:00:00+07:00", "title": "ar2022"},
            {**base, "version_id": "news", "family": "news", "kind": "news_article",
             "period": "2023", "publication_date": "2023-07-19",
             "available_at": "2023-07-20T00:00:00+07:00", "title": "news"},
        ]  # fmt: skip

    def for_ticker(self, ticker):
        return [d for d in self.docs if d["ticker"] == ticker]

    def pages(self, catalog, version_id):
        return ()


class FakeInputs:
    def __init__(self, root, plan):
        self.pool, self.tool = FakePool(), []
        rows = [{"code": "FPT", "session": f"2023-07-{d:02d}", "close": str(100 + d),
                 "adjusted_close": str(100 + d)} for d in range(1, 32)]  # fmt: skip
        self.bars = {"FPT": rows, "VNINDEX": [{**r, "code": "VNINDEX"} for r in rows]}
        self.samples = [{"sample_id": "FPT:2023-07-31:p", "ticker": "FPT", "month": "2023-07",
                         "split": "development", "label_status": "available", "label": "UP",
                         "decision_session": "2023-07-31",
                         "decision_at": "2023-07-31T16:00:00+07:00"}]  # fmt: skip


def test_fixture_run_seals_and_replays_with_the_variant_plan(tmp_path, monkeypatch):
    root = tmp_path.resolve()
    (root / "configs").mkdir()
    (root / ins.PROFILE).write_bytes(RAW)
    (root / fp.PROFILE).write_bytes(MAIN_RAW)
    hit = {"version_id": "ar2022", "family": "report", "kind": "annual_report", "period": "2022",
           "title": "t", "page": 3, "start": 0, "end": 20, "text": "Doanh thu tăng 20%",
           "page_text_hash": "0" * 64, "score": 1.0, "available_at": "2023-03-29T00:00:00+07:00",
           "future_or_unproven": False}  # fmt: skip
    monkeypatch.setattr(
        ev, "retrieve", lambda pool, docs, ticker, query, limit, at=None: [hit] if docs else []
    )
    monkeypatch.setattr(fp, "Inputs", FakeInputs)
    with pytest.raises(ValueError, match="explicit test fixture"):
        ins.build(root, "development", adapter=FakeAdapter())
    folder, summary = ins.build(root, "development", adapter=FakeAdapter(), test_fixture=True)
    assert summary["samples"] == 1 and summary["directions"]["HAF_pit_hierarchical:UP"] == 1
    manifest = json.loads((folder / "manifest.json").read_bytes())
    assert manifest["run_kind"] == "test_fixture" and manifest["selection"]["arms"] == ins.ARMS
    assert manifest["plan_sha256"] == hashlib.sha256(RAW).hexdigest()
    variant = json.loads((folder / "variant.json").read_bytes())
    assert variant["variant"] == "instruct" and variant["reasoning"]["responses"] == 0
    assert variant["ollama_base_url"] is None
    assert (folder / "code" / "final_pipeline_instruct.py").exists()
    assert ins.replay(root, folder, test_fixture=True) == summary
    with pytest.raises(ValidationError):
        fp.replay(root, folder, test_fixture=True)
    sample = next((folder / "samples").glob("*.json"))
    sample.write_text(sample.read_text(encoding="utf-8") + " ", encoding="utf-8")
    with pytest.raises(ValueError, match="archive hash differs"):
        ins.replay(root, folder, test_fixture=True)
