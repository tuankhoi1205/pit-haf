"""Field order variant: renamed schemas, answer lines, restored outputs, build, replay, compare."""

import hashlib
import json
from pathlib import Path

import pytest
from pydantic import ValidationError
from test_final_pipeline_instruct import OUTPUTS, FakeInputs, fake_run

from pit_haf.research import final_evaluation as fe
from pit_haf.research import final_evidence as ev
from pit_haf.research import final_field_order as fo
from pit_haf.research import final_pipeline as fp
from pit_haf.research import final_pipeline_instruct as ins
from pit_haf.research import final_prompts as prompts
from pit_haf.research import final_test_lock as lock
from pit_haf.research import structured_coverage as archive

ROOT = Path(__file__).resolve().parents[1]
RAW = (ROOT / fo.PROFILE).read_bytes()
BASE_RAW = (ROOT / ins.PROFILE).read_bytes()
MAIN_RAW = (ROOT / fp.PROFILE).read_bytes()
FROZEN = {s.__name__: s for s in fo.RENAMED}


def without_titles(value):
    if isinstance(value, dict):
        return {k: without_titles(v) for k, v in value.items() if k != "title"}
    return [without_titles(v) for v in value] if isinstance(value, list) else value


def test_new_keys_sort_into_the_designed_order_and_keep_every_limit():
    for name, schema in fo.SCHEMAS.items():
        new = list(fo.KEYS[name].values())
        assert sorted(new) == new == list(schema.model_fields)
        assert list(fo.KEYS[name]) == list(FROZEN[name].model_fields)
        renamed = without_titles(schema.model_json_schema())
        frozen = without_titles(FROZEN[name].model_json_schema())
        back = {v: k for k, v in fo.KEYS[name].items()}
        renamed["properties"] = {back[k]: v for k, v in renamed["properties"].items()}
        renamed["required"] = [back[k] for k in renamed["required"]]
        assert renamed == frozen
    assert set(fo.SCHEMAS) == {"Decision", "Findings", "Risk"}
    with pytest.raises(ValidationError):
        fo.SCHEMAS["Decision"].model_validate(OUTPUTS["Decision"])


def ordered(name):
    keys = fo.KEYS.get(name)
    return OUTPUTS[name] if keys is None else {keys[k]: v for k, v in OUTPUTS[name].items()}


def test_restore_gives_the_usual_keys_in_the_frozen_order():
    for name in fo.KEYS:
        restored = fo.restore(name, fo.SCHEMAS[name].model_validate(ordered(name)).model_dump())
        assert list(restored) == list(FROZEN[name].model_fields)
        assert FROZEN[name].model_validate(restored).model_dump() == restored
    assert fo.restore("Verification", OUTPUTS["Verification"]) == OUTPUTS["Verification"]


def test_active_changes_only_answer_lines_and_schemas_and_restores_them():
    frozen, frozen_sha = prompts.texts(), lock.prompt_sha()
    with fo.active():
        changed = prompts.texts()
        assert (
            prompts.PROMPT_VERSION == fo.PROMPT_VERSION
            and prompts.Decision is not FROZEN["Decision"]
        )
        assert lock.prompt_sha() == fo.prompt_sha() != frozen_sha
        with fo.active():
            assert prompts.texts() == changed
        assert prompts.PROMPT_VERSION == fo.PROMPT_VERSION
    assert prompts.texts() == frozen and prompts.Decision is FROZEN["Decision"]
    differ = {k for k in frozen if frozen[k] != changed[k]}
    assert differ == {"version", "decide", "no_evidence", "analyst", "decide_from_report",
                      "specialist", "risk", "synthesis", "schemas"}  # fmt: skip
    assert changed["schemas"]["Verification"] == frozen["schemas"]["Verification"]
    used = {"decide": "Decision", "no_evidence": "Decision", "decide_from_report": "Decision",
            "synthesis": "Decision", "analyst": "Findings", "risk": "Risk"}  # fmt: skip
    texts = [(changed[k], frozen[k], name) for k, name in used.items()]
    texts += [
        (changed["specialist"][r], frozen["specialist"][r], "Findings")
        for r in frozen["specialist"]
    ]
    for new, old, name in texts:
        head, _, tail = new.rpartition("Trả JSON")
        assert head == old.rpartition("Trả JSON")[0]
        places = [tail.index(key) for key in fo.KEYS[name].values()]
        assert places == sorted(places)
        assert new.format(task="t", evidence="e", report="r", claims="c", findings="f", risk="k")


def test_restored_after_an_error_and_refused_on_another_base(monkeypatch):
    frozen = prompts.texts()
    with pytest.raises(RuntimeError), fo.active():
        raise RuntimeError("stop")
    assert prompts.texts() == frozen
    monkeypatch.setattr(prompts, "PROMPT_VERSION", "final_prompts_v1.3")
    with pytest.raises(ValueError, match="frozen v1.4"), fo.active():
        pass


def test_answer_line_needs_each_key_once():
    assert fo.answer_line("x Trả JSON: risks, conflicts, level.", "Risk").endswith(
        "a_risks, b_conflicts, c_level."
    )
    with pytest.raises(ValueError, match="names level 0 times"):
        fo.answer_line("Trả JSON: risks, conflicts.", "Risk")
    with pytest.raises(ValueError, match="no answer line"):
        fo.answer_line("risks, conflicts, level", "Risk")


def test_config_is_the_instruct_config_with_another_prompt_version():
    base, variant = ins.Plan.model_validate_json(BASE_RAW), fo.Plan.model_validate_json(RAW)
    fo.check(base, variant)
    assert variant.arms == base.arms and variant.model == base.model
    changed = variant.model_copy(update={"retrieval": {**variant.retrieval, "report_passages": 5}})
    with pytest.raises(ValueError, match="differs from the Instruct config"):
        fo.check(base, changed)
    with pytest.raises(ValueError, match="differs from the Instruct config"):
        fo.check(base, variant.model_copy(update={"arms": base.arms[:1]}))
    for schema, raw in ((fo.Plan, BASE_RAW), (ins.Plan, RAW), (fp.Plan, RAW), (fo.Plan, MAIN_RAW)):
        with pytest.raises(ValidationError):
            schema.model_validate_json(raw)


class OrderedAdapter:
    """Answers with the renamed keys and stores the text a model would have written."""

    def __init__(self, scrambled=()):
        self.texts, self.schemas, self.scrambled = [], [], scrambled

    def extract(self, messages, destination, *, schema):
        self.texts.append(messages[-1]["content"])
        self.schemas.append(schema)
        (destination / "attempt-01").mkdir(parents=True)
        output = schema.model_validate(ordered(schema.__name__)).model_dump()
        written = dict(sorted(output.items(), reverse=schema.__name__ in self.scrambled))
        (destination / "attempt-01" / "content.txt").write_text(
            json.dumps(written, ensure_ascii=False), encoding="utf-8"
        )
        result = {"status": "schema_valid", "output": output}
        (destination / "result.json").write_text(json.dumps(result), encoding="utf-8")
        return result


def fixture_root(tmp_path, monkeypatch):
    root = tmp_path.resolve()
    (root / "configs").mkdir()
    for profile, raw in ((fo.PROFILE, RAW), (ins.PROFILE, BASE_RAW), (fp.PROFILE, MAIN_RAW)):
        (root / profile).write_bytes(raw)
    hit = {"version_id": "ar2022", "family": "report", "kind": "annual_report", "period": "2022",
           "title": "t", "page": 3, "start": 0, "end": 20, "text": "Doanh thu tăng 20%",
           "page_text_hash": "0" * 64, "score": 1.0, "available_at": "2023-03-29T00:00:00+07:00",
           "future_or_unproven": False}  # fmt: skip
    monkeypatch.setattr(
        ev, "retrieve", lambda pool, docs, ticker, query, limit, at=None: [hit] if docs else []
    )
    monkeypatch.setattr(fp, "Inputs", FakeInputs)
    return root


def test_fixture_run_asks_with_new_keys_hands_on_usual_keys_seals_and_replays(
    tmp_path, monkeypatch
):
    root = fixture_root(tmp_path, monkeypatch)
    with pytest.raises(ValueError, match="explicit test fixture"):
        fo.build(root, "development", adapter=OrderedAdapter())
    with pytest.raises(ValueError, match="not registered for the test split"):
        fo.build(root, "test", adapter=OrderedAdapter(), test_fixture=True)
    adapter = OrderedAdapter()
    folder, summary = fo.build(root, "development", adapter=adapter, test_fixture=True)
    assert summary["samples"] == 1 and summary["model_calls_issued"] == len(adapter.texts)
    assert set(summary["directions"]) == {f"{arm}:UP" for arm in ins.ARMS}
    assert {s.__name__ for s in adapter.schemas} == {"Decision", "Findings", "Verification", "Risk"}
    assert all(s is fo.SCHEMAS.get(s.__name__, prompts.Verification) for s in adapter.schemas)
    assert all("a_claims" in t or "a_risks" in t or "verdicts" in t for t in adapter.texts)
    assert prompts.PROMPT_VERSION == "final_prompts_v1.4" and prompts.Risk is FROZEN["Risk"]
    sample = json.loads(next((folder / "samples").glob("*.json")).read_bytes())
    haf = sample["arms"]["HAF_pit_hierarchical"]
    assert haf["direction"] == "UP" and haf["abstain_reason"] == "none" and haf["summary"] == "ok"
    assert haf["risk_level"] == "normal" and set(haf["specialist_stances"].values()) == {"positive"}
    assert haf["claims"][0]["citation_valid"] is True
    stored = [
        json.loads(p.read_bytes())["output"] for p in (folder / "calls").glob("*/result.json")
    ]
    assert any("c_direction" in o for o in stored) and not any("direction" in o for o in stored)
    manifest = json.loads((folder / "manifest.json").read_bytes())
    assert manifest["prompt_sha256"] == fo.prompt_sha() and manifest["run_kind"] == "test_fixture"
    assert json.loads((folder / "prompts.json").read_bytes())["version"] == fo.PROMPT_VERSION
    variant = json.loads((folder / "variant.json").read_bytes())
    assert variant["variant"] == "field-order-prefix" and variant["keys"] == fo.KEYS
    for name, count in variant["written"].items():
        assert count["answers"] == count["designed_order"] > 0, name
    for name in ("final_field_order.py", "final_pipeline_instruct.py", "final_prompts.py"):
        assert (folder / "code" / name).exists()
    assert fo.replay(root, folder, test_fixture=True) == summary
    assert archive.files(folder) == json.loads((folder / "integrity.json").read_bytes())["files"]
    # Outside ``active()`` the frozen texts give another prompt hash than the run recorded.
    outside = fp.manifest_for(RAW, fo.Plan.model_validate_json(RAW), manifest["selection"], True)
    assert outside["prompt_sha256"] == lock.prompt_sha() != manifest["prompt_sha256"]


def test_written_counts_answers_not_in_the_designed_order(tmp_path, monkeypatch):
    root = fixture_root(tmp_path, monkeypatch)
    folder, _ = fo.build(root, "development", adapter=OrderedAdapter(scrambled=("Decision",)),
                         test_fixture=True)  # fmt: skip
    counts = fo.written(folder)
    assert counts["Decision"]["designed_order"] == 0 < counts["Decision"]["answers"]
    assert counts["Findings"]["designed_order"] == counts["Findings"]["answers"] > 0
    # Read with the frozen key names, a run of this variant has no answer in the designed order.
    assert fo.written(folder, with_new_keys=False)["Risk"]["designed_order"] == 0


def ordered_run(root, run_id, sample_ids, prompt_sha=None):
    """A sealed fake run of this variant; its manifest carries the variant's prompt hash."""
    folder = root / "outputs" / fp.NAMESPACE / run_id
    (folder / "samples").mkdir(parents=True)
    (folder / "plan.json").write_bytes(RAW)
    manifest = {"run_kind": "final_arms_run", "plan_sha256": hashlib.sha256(RAW).hexdigest(),
                "prompt_sha256": prompt_sha or fo.prompt_sha(),
                "selection": {"split": "validation", "arms": ins.ARMS, "sample_ids": sample_ids}}  # fmt: skip
    (folder / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    archive.seal(folder.resolve())
    return run_id


def test_comparison_pairs_the_two_sides_arm_by_arm(tmp_path, monkeypatch):
    root = tmp_path.resolve()
    base = fake_run(root, "20261201T000000Z-0000000a", ["S1"], raw=BASE_RAW)
    variant = ordered_run(root, "20261201T000000Z-0000000b", ["S1"])
    labels = ["UP", "DOWN", "UP", "DOWN"]

    def rows(directions, split="validation"):
        return [
            {"sample_id": f"S{i}", "month": f"2024-0{7 + i % 2}", "split": split, "label": label,
             "arms": {arm: {"direction": d, "abstain_reason": "low_confidence" if d == "ABSTAIN" else "none"}
                      for arm in ins.ARMS}}
            for i, (label, d) in enumerate(zip(labels, directions, strict=True))
        ]  # fmt: skip

    sides = {base: rows(["UP", "UP", "UP", "UP"]), variant: rows(["UP", "DOWN", "UP", "ABSTAIN"])}
    monkeypatch.setattr(fe, "joined_rows", lambda root, runs: (sides[runs[0]], "panel"))
    folder, result = fo.compare(root, [base], [variant], resamples=50)
    split = result["splits"]["validation"]
    assert set(split["arms"]) == set(ins.ARMS)
    haf = split["arms"]["HAF_pit_hierarchical"]
    gaps = haf["ordered_minus_base"]
    # Both answered S0..S2: the ordered side is right on all three, the base on two.
    assert gaps["macro_f1"]["estimate"] == pytest.approx(1.0 - 0.4)
    assert gaps["balanced_accuracy"]["estimate"] == pytest.approx(1.0 - 0.5)
    assert gaps["up_share"]["estimate"] == pytest.approx(2 / 3 - 1.0)
    assert gaps["coverage"]["estimate"] == pytest.approx(0.75 - 1.0)
    assert haf["sides"]["ordered"]["abstain_reasons"] == {"low_confidence": 1}
    assert haf["same_direction_share"] == 0.5 and haf["labels_up_share"] == 0.5
    assert set(split["decision_change_holm_p"]) == {
        f"{arm}:{name}" for arm in fo.PRIMARY for name in ("up_share", "coverage")
    }
    assert result["exploratory"] is True and set(result["written"]) == {"base", "ordered"}
    assert set(json.loads((folder / "manifest.json").read_bytes())["runs"]) == {base, variant}
    with pytest.raises(ValidationError):
        fo.compare(root, [variant], [variant], resamples=50)
    frozen = ordered_run(root, "20261201T000000Z-0000000c", ["S1"], prompt_sha=lock.prompt_sha())
    sides[frozen] = sides[variant]
    with pytest.raises(ValueError, match="field order set"):
        fo.compare(root, [base], [frozen], resamples=50)
    sides[variant] = sides[variant][:3]
    with pytest.raises(ValueError, match="same samples"):
        fo.compare(root, [base], [variant], resamples=50)
    sides[variant], sides[base] = rows(["UP"] * 4, "test"), rows(["UP"] * 4, "test")
    with pytest.raises(ValueError, match="not compared on the test split"):
        fo.compare(root, [base], [variant], resamples=50)
