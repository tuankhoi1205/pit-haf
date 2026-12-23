"""Exploratory prompt variant v2: prompt swap, config differences, own lock, build, replay."""

import hashlib
import json
from pathlib import Path

import pytest
from pydantic import ValidationError
from test_final_pipeline_instruct import FakeAdapter, FakeInputs, fake_run

from pit_haf.research import final_evaluation as fe
from pit_haf.research import final_evidence as ev
from pit_haf.research import final_pipeline as fp
from pit_haf.research import final_pipeline_instruct as ins
from pit_haf.research import final_pipeline_v2 as v2
from pit_haf.research import final_prompts as prompts
from pit_haf.research import final_prompts_v2 as v2p
from pit_haf.research import final_test_lock as lock
from pit_haf.research import structured_coverage as archive

ROOT = Path(__file__).resolve().parents[1]
RAW = (ROOT / v2.PROFILE).read_bytes()
BASE_RAW = (ROOT / ins.PROFILE).read_bytes()
MAIN_RAW = (ROOT / fp.PROFILE).read_bytes()


def test_prompt_set_changes_only_the_two_l2_texts_and_restores_them():
    frozen = prompts.texts()
    frozen_sha = lock.prompt_sha()
    with v2p.active():
        changed = prompts.texts()
        assert prompts.PROMPT_VERSION == "final_prompts_v2.1"
        assert lock.prompt_sha() == v2.prompt_sha() != frozen_sha
    assert prompts.texts() == frozen and lock.prompt_sha() == frozen_sha
    differ = {k for k in frozen if frozen[k] != changed[k]}
    assert differ == {"version", "analyst", "decide_from_report"}
    assert v2p.WEIGH in changed["decide_from_report"] and v2p.TWO_SIDED in changed["analyst"]
    # Both new texts keep the frozen rules and stance definition, with a shorter answer format.
    assert (
        prompts.RULES in changed["decide_from_report"]
        and v2p.ANSWER in changed["decide_from_report"]
    )
    assert prompts.STANCE in changed["analyst"] and v2p.FINDINGS in changed["analyst"]
    for name in ("analyst", "decide_from_report"):
        assert changed[name].format(task="t", evidence="e", report="r")


def test_restored_after_an_error_and_refused_on_another_base(monkeypatch):
    frozen = prompts.texts()
    with pytest.raises(RuntimeError), v2p.active():
        raise RuntimeError("stop")
    assert prompts.texts() == frozen
    monkeypatch.setattr(prompts, "PROMPT_VERSION", "final_prompts_v1.3")
    with pytest.raises(ValueError, match="frozen v1.4"), v2p.active():
        pass


def test_config_differs_from_instruct_only_in_arms_and_prompt_version():
    base, variant = ins.Plan.model_validate_json(BASE_RAW), v2.Plan.model_validate_json(RAW)
    v2.check(base, variant)
    assert variant.arms == ["L2_pit_single_agent"] and variant.model == base.model
    changed = variant.model_copy(update={"retrieval": {**variant.retrieval, "report_passages": 5}})
    with pytest.raises(ValueError, match="beyond arms and prompts"):
        v2.check(base, changed)
    with pytest.raises(ValueError, match="single-agent arm"):
        v2.check(base, variant.model_copy(update={"arms": base.arms}))
    for schema, raw in ((v2.Plan, BASE_RAW), (ins.Plan, RAW), (fp.Plan, RAW), (v2.Plan, MAIN_RAW)):
        with pytest.raises(ValidationError):
            schema.model_validate_json(raw)


def test_test_split_needs_the_v2_lock(tmp_path):
    with pytest.raises(ValueError, match="no v2 test-lock"):
        v2.guard(tmp_path, RAW, "test")
    (tmp_path / "configs").mkdir()
    frozen = {"config_sha256": hashlib.sha256(RAW).hexdigest(), "prompt_sha256": lock.prompt_sha()}
    (tmp_path / v2.TEST_LOCK).write_text(json.dumps(frozen), encoding="utf-8")
    with pytest.raises(ValueError, match="does not name"):
        v2.guard(tmp_path, RAW, "test")
    own = {**frozen, "prompt_sha256": v2.prompt_sha(), "ollama_version": "0.40.24"}
    (tmp_path / v2.TEST_LOCK).write_text(json.dumps(own), encoding="utf-8")
    assert v2.guard(tmp_path, RAW, "test")["ollama_version"] == "0.40.24"
    assert v2.guard(tmp_path, RAW, "validation") is None


def v2_run(root, run_id, sample_ids, version="0.40.24", prompt_sha=None):
    """A sealed fake v2 validation run; its manifest carries the v2 prompt hash."""
    folder = root / "outputs" / fp.NAMESPACE / run_id
    (folder / "model").mkdir(parents=True)
    (folder / "plan.json").write_bytes(RAW)
    (folder / "model" / "inspection.json").write_text(
        json.dumps({"server_version": version}), encoding="utf-8"
    )
    manifest = {"run_kind": "final_arms_run", "plan_sha256": hashlib.sha256(RAW).hexdigest(),
                "prompt_sha256": prompt_sha or v2.prompt_sha(),
                "selection": {"split": "validation", "arms": v2.ARMS, "sample_ids": sample_ids}}  # fmt: skip
    (folder / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    archive.seal(folder.resolve())
    return run_id


def test_validation_coverage_is_read_with_the_v2_prompt_hash(tmp_path):
    root = tmp_path.resolve()
    run = v2_run(root, "20261201T000000Z-0000000a", ["S1", "S2"])
    plan_sha = hashlib.sha256(RAW).hexdigest()
    with pytest.raises(ValueError, match="another config or prompt set"):
        lock.coverage(root, [run], plan_sha)
    with v2p.active():
        seen, _ = lock.coverage(root, [run], plan_sha)
    assert seen == {"S1": run, "S2": run}


def test_comparison_pairs_v2_and_instruct_runs_of_the_same_samples(tmp_path, monkeypatch):
    root = tmp_path.resolve()
    base = fake_run(root, "20261201T000000Z-0000000a", ["S1"], raw=BASE_RAW)
    variant = v2_run(root, "20261201T000000Z-0000000b", ["S1"])
    labels = ["UP", "DOWN", "UP", "DOWN"]

    def rows(directions):
        return [
            {"sample_id": f"S{i}", "month": f"2024-0{7 + i % 2}", "split": "validation",
             "label": label, "arms": {v2.ARM: {"direction": d}}}
            for i, (label, d) in enumerate(zip(labels, directions, strict=True))
        ]  # fmt: skip

    sides = {base: rows(["UP", "UP", "UP", "UP"]), variant: rows(["UP", "DOWN", "UP", "ABSTAIN"])}
    monkeypatch.setattr(fe, "joined_rows", lambda root, runs: (sides[runs[0]], "panel"))
    folder, result = v2.compare(root, [base], [variant], resamples=50)
    split = result["splits"]["validation"]
    # Both answered S0..S2: v2 is right on all three (F1 1.0), the base on two (F1 0.8 and 0).
    assert split["macro_f1_v2_minus_base"]["estimate"] == pytest.approx(1.0 - 0.4)
    assert split["balanced_accuracy_v2_minus_base"]["estimate"] == pytest.approx(1.0 - 0.5)
    assert split["sides"]["v2"]["up_share"] == pytest.approx(2 / 3)
    assert split["sides"]["base"]["up_share"] == 1.0 and split["sides"]["v2"]["coverage"] == 0.75
    assert split["same_direction_share"] == 0.5 and split["labels_up_share"] == 0.5
    assert result["exploratory"] is True
    assert set(json.loads((folder / "manifest.json").read_bytes())["runs"]) == {base, variant}
    with pytest.raises(ValidationError):
        v2.compare(root, [variant], [variant], resamples=50)
    frozen = v2_run(root, "20261201T000000Z-0000000c", ["S1"], prompt_sha=lock.prompt_sha())
    sides[frozen] = sides[variant]
    with pytest.raises(ValueError, match="v2 prompt set"):
        v2.compare(root, [base], [frozen], resamples=50)
    sides[variant] = sides[variant][:3]
    with pytest.raises(ValueError, match="same samples"):
        v2.compare(root, [base], [variant], resamples=50)
    sides[variant] = [{**r, "split": "test"} for r in rows(["UP", "DOWN", "UP", "DOWN"])]
    sides[base] = [{**r, "split": "test"} for r in sides[base]]
    with pytest.raises(ValueError, match="both test locks"):
        v2.compare(root, [base], [variant], resamples=50)


class RecordingAdapter(FakeAdapter):
    def __init__(self):
        self.texts = []

    def extract(self, messages, destination, *, schema):
        self.texts.append(messages[-1]["content"])
        return super().extract(messages, destination, schema=schema)


def test_fixture_run_sends_the_v2_texts_seals_and_replays(tmp_path, monkeypatch):
    root = tmp_path.resolve()
    (root / "configs").mkdir()
    for profile, raw in ((v2.PROFILE, RAW), (ins.PROFILE, BASE_RAW), (fp.PROFILE, MAIN_RAW)):
        (root / profile).write_bytes(raw)
    hit = {"version_id": "ar2022", "family": "report", "kind": "annual_report", "period": "2022",
           "title": "t", "page": 3, "start": 0, "end": 20, "text": "Doanh thu tăng 20%",
           "page_text_hash": "0" * 64, "score": 1.0, "available_at": "2023-03-29T00:00:00+07:00",
           "future_or_unproven": False}  # fmt: skip
    monkeypatch.setattr(
        ev, "retrieve", lambda pool, docs, ticker, query, limit, at=None: [hit] if docs else []
    )
    monkeypatch.setattr(fp, "Inputs", FakeInputs)
    with pytest.raises(ValueError, match="explicit test fixture"):
        v2.build(root, "development", adapter=FakeAdapter())
    adapter = RecordingAdapter()
    folder, summary = v2.build(root, "development", adapter=adapter, test_fixture=True)
    assert summary["samples"] == 1 and summary["directions"] == {"L2_pit_single_agent:UP": 1}
    assert len(adapter.texts) == 2
    assert v2p.TWO_SIDED in adapter.texts[0] and v2p.WEIGH in adapter.texts[1]
    assert prompts.PROMPT_VERSION == "final_prompts_v1.4"
    manifest = json.loads((folder / "manifest.json").read_bytes())
    assert manifest["prompt_sha256"] == v2.prompt_sha() and manifest["run_kind"] == "test_fixture"
    stored = json.loads((folder / "prompts.json").read_bytes())
    assert stored["version"] == "final_prompts_v2.1" and stored["analyst"] == v2p.ANALYST
    assert json.loads((folder / "variant.json").read_bytes())["variant"] == "v2-two-sided-l2"
    for name in ("final_pipeline_v2.py", "final_prompts_v2.py", "final_pipeline_instruct.py"):
        assert (folder / "code" / name).exists()
    assert v2.replay(root, folder, test_fixture=True) == summary
    with pytest.raises(ValueError, match="binding differs"):
        fp_replay_outside(root, folder)
    assert archive.files(folder) == json.loads((folder / "integrity.json").read_bytes())["files"]


def fp_replay_outside(root, folder):
    """The v1.4 texts outside ``active()`` give another prompt hash than the run recorded."""
    raw = (folder / "plan.json").read_bytes()
    plan = v2.Plan.model_validate_json(raw)
    manifest = json.loads((folder / "manifest.json").read_bytes())
    if manifest != fp.manifest_for(raw, plan, manifest["selection"], True):
        raise ValueError("Final run code, prompt or plan binding differs")
