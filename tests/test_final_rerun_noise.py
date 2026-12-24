"""Rerun comparison: counts requests, answers and directions of two sealed runs."""

import hashlib
import json

import pytest

from pit_haf.research import final_pipeline as fp
from pit_haf.research import final_rerun_noise as rn
from pit_haf.research import structured_coverage as archive

ARM = "HAF_pit_hierarchical"
FIRST, SECOND, THIRD = (f"20261201T000000Z-0000000{n}" for n in "abc")


def key(*parts):
    return hashlib.sha256(json.dumps(parts).encode()).hexdigest()[:24]


def sample(name, stance, direction):
    """Two calls: the second request carries the first answer, as in the real pipeline."""
    first, second = key(name, "findings"), key(name, "decision", stance)
    calls = [{"arm": ARM, "key": first, "schema": "Findings", "status": "schema_valid"},
             {"arm": ARM, "key": second, "schema": "Decision", "status": "schema_valid"}]  # fmt: skip
    outputs = {first: {"stance": stance}, second: {"direction": direction}}
    return {"sample_id": name, "arms": {ARM: {"direction": direction}}, "calls": calls}, outputs


def run(root, run_id, samples, *, split="validation", version="0.40.24", plan=b"{}", digest="d"):
    folder = root / "outputs" / fp.NAMESPACE / run_id
    (folder / "model").mkdir(parents=True)
    (folder / "samples").mkdir()
    (folder / "plan.json").write_bytes(plan)
    inspection = {"server_version": version, "digest": digest}
    (folder / "model" / "inspection.json").write_text(json.dumps(inspection), encoding="utf-8")
    for n, (row, outputs) in enumerate(samples):
        (folder / "samples" / f"{n:03d}.json").write_text(json.dumps(row), encoding="utf-8")
        for name, output in outputs.items():
            (folder / "calls" / name).mkdir(parents=True, exist_ok=True)
            stored = {"status": "schema_valid", "output": output}
            (folder / "calls" / name / "result.json").write_text(json.dumps(stored), encoding="utf-8")
    manifest = {"prompt_sha256": "p", "code_hashes": {"a.py": "1"},
                "selection": {"split": split, "arms": [ARM],
                              "sample_ids": [row["sample_id"] for row, _ in samples]}}  # fmt: skip
    (folder / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    archive.seal(folder.resolve())
    return run_id


def test_a_rerun_with_the_same_answers_is_fully_reproduced(tmp_path):
    root = tmp_path.resolve()
    rows = [sample("S1", "positive", "UP"), sample("S2", "negative", "DOWN")]
    seen = rn.pair(root, run(root, FIRST, rows), run(root, SECOND, rows))
    assert seen["samples"] == seen["reproduced_samples"] == 2 and seen["same_code"]
    assert seen["calls"] == {"first": 4, "second": 4, "same_request": 4, "same_answer": 4}
    assert seen["by_schema"] == {"Decision": {"same_request": 2, "same_answer": 2},
                                 "Findings": {"same_request": 2, "same_answer": 2}}  # fmt: skip
    assert seen["arms"][ARM] == {"samples": 2, "same_direction": 2,
                                 "first": {"DOWN": 1, "UP": 1}, "second": {"DOWN": 1, "UP": 1}}  # fmt: skip


def test_one_changed_answer_changes_the_request_after_it(tmp_path):
    root = tmp_path.resolve()
    first = [sample("S1", "positive", "UP"), sample("S2", "negative", "DOWN")]
    again = [sample("S1", "neutral", "ABSTAIN"), sample("S2", "negative", "DOWN")]
    seen = rn.pair(root, run(root, FIRST, first), run(root, SECOND, again))
    # S1: the findings request is the same and its answer differs; the decision request differs.
    assert seen["calls"] == {"first": 4, "second": 4, "same_request": 3, "same_answer": 2}
    assert seen["by_schema"]["Findings"] == {"same_request": 2, "same_answer": 1}
    assert seen["reproduced_samples"] == 1
    assert seen["arms"][ARM]["same_direction"] == 1
    assert seen["arms"][ARM]["second"] == {"ABSTAIN": 1, "DOWN": 1}


def test_same_requests_with_another_final_answer_are_not_reproduced(tmp_path):
    root = tmp_path.resolve()
    row, outputs = sample("S1", "positive", "UP")
    other = {**row, "arms": {ARM: {"direction": "DOWN"}}}
    changed = {**outputs, row["calls"][1]["key"]: {"direction": "DOWN"}}
    seen = rn.pair(root, run(root, FIRST, [(row, outputs)]), run(root, SECOND, [(other, changed)]))
    assert seen["calls"]["same_request"] == 2 and seen["calls"]["same_answer"] == 1
    assert seen["reproduced_samples"] == 0 and seen["arms"][ARM]["same_direction"] == 0


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ({"version": "0.40.21"}, "server_version"),
        ({"plan": b'{"a": 1}'}, "plan_sha256"),
        ({"digest": "e"}, "model_digest"),
        ({"split": "development"}, "split"),
    ],
)
def test_runs_that_are_not_reruns_are_refused(tmp_path, change, message):
    root = tmp_path.resolve()
    rows = [sample("S1", "positive", "UP")]
    run(root, FIRST, rows)
    run(root, SECOND, rows, **change)
    with pytest.raises(ValueError, match=message):
        rn.pair(root, FIRST, SECOND)


def test_other_samples_and_the_test_split_are_refused(tmp_path):
    root = tmp_path.resolve()
    run(root, FIRST, [sample("S1", "positive", "UP")])
    run(root, SECOND, [sample("S2", "positive", "UP")])
    with pytest.raises(ValueError, match="different samples"):
        rn.pair(root, FIRST, SECOND)
    other = tmp_path.resolve() / "t"
    for name in (FIRST, SECOND):
        run(other, name, [sample("S1", "positive", "UP")], split="test")
    with pytest.raises(ValueError, match="test split"):
        rn.pair(other, FIRST, SECOND)


def test_a_changed_run_file_is_refused(tmp_path):
    root = tmp_path.resolve()
    rows = [sample("S1", "positive", "UP")]
    run(root, FIRST, rows)
    run(root, SECOND, rows)
    path = root / "outputs" / fp.NAMESPACE / SECOND / "samples" / "000.json"
    path.write_text(path.read_text(encoding="utf-8").replace("UP", "DOWN"), encoding="utf-8")
    with pytest.raises(ValueError, match="hash differs"):
        rn.pair(root, FIRST, SECOND)


def test_comparison_sums_pairs_and_is_sealed_with_the_run_seals(tmp_path):
    root = tmp_path.resolve()
    first = [sample("S1", "positive", "UP"), sample("S2", "negative", "DOWN")]
    again = [sample("S1", "neutral", "ABSTAIN"), sample("S2", "negative", "DOWN")]
    run(root, FIRST, first)
    run(root, SECOND, again)
    run(root, THIRD, first)
    with pytest.raises(ValueError, match="two different runs"):
        rn.compare(root, [(FIRST, FIRST)])
    folder, result = rn.compare(root, [(FIRST, SECOND), (FIRST, THIRD)])
    assert result["labels_read"] is False and len(result["pairs"]) == 2
    assert result["total"]["samples"] == 4 and result["total"]["reproduced_samples"] == 3
    assert result["total"]["calls"] == {"first": 8, "second": 8, "same_request": 7,
                                        "same_answer": 6}  # fmt: skip
    assert result["total"]["arms"][ARM] == {
        "samples": 4, "same_direction": 3,
        "first": {"DOWN": 2, "UP": 2}, "second": {"ABSTAIN": 1, "DOWN": 2, "UP": 1},
    }  # fmt: skip
    manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    assert set(manifest["runs"]) == {FIRST, SECOND, THIRD}
    assert json.loads((folder / "integrity.json").read_bytes())["files"] == archive.files(folder)
    assert json.loads((folder / "comparison.json").read_bytes()) == result
