"""Test lock: validation coverage rules, never overwriting, and the locked evaluation inputs."""

import hashlib
import json
from pathlib import Path

import pytest

from pit_haf.research import final_evaluation_v11 as ev11
from pit_haf.research import final_pipeline as fp
from pit_haf.research import final_test_lock as lock
from pit_haf.research import structured_coverage as archive

ROOT = Path(__file__).resolve().parents[1]
RAW = (ROOT / fp.PROFILE).read_bytes()
PLAN_SHA = hashlib.sha256(RAW).hexdigest()


def fake_run(
    root, run_id, sample_ids, *, plan_sha=PLAN_SHA, kind="final_arms_run", split="validation"
):
    folder = root / "outputs" / fp.NAMESPACE / run_id
    folder.mkdir(parents=True)
    (folder / "plan.json").write_bytes(RAW)
    plan = fp.Plan.model_validate_json(RAW)
    manifest = {"run_kind": kind, "plan_sha256": plan_sha, "prompt_sha256": lock.prompt_sha(),
                "selection": {"split": split, "arms": plan.arms, "sample_ids": sample_ids}}  # fmt: skip
    (folder / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    archive.seal(folder.resolve())
    return run_id


def test_coverage_refuses_overlap_foreign_configs_and_fixtures(tmp_path):
    root = tmp_path.resolve()
    a = fake_run(root, "20261201T000000Z-0000000a", ["S1", "S2"])
    b = fake_run(root, "20261201T000000Z-0000000b", ["S3"])
    seen, seals = lock.coverage(root, [a, b], PLAN_SHA)
    assert seen == {"S1": a, "S2": a, "S3": b} and set(seals) == {a, b}
    c = fake_run(root, "20261201T000000Z-0000000c", ["S3"])
    with pytest.raises(ValueError, match="two runs"):
        lock.coverage(root, [a, b, c], PLAN_SHA)
    d = fake_run(root, "20261201T000000Z-0000000d", ["S4"], plan_sha="0" * 64)
    with pytest.raises(ValueError, match="another config"):
        lock.coverage(root, [d], PLAN_SHA)
    e = fake_run(root, "20261201T000000Z-0000000e", ["S5"], kind="test_fixture")
    with pytest.raises(ValueError, match="fixture"):
        lock.coverage(root, [e], PLAN_SHA)
    f = fake_run(root, "20261201T000000Z-0000000f", ["S6"], split="development")
    with pytest.raises(ValueError, match="full-arm validation"):
        lock.coverage(root, [f], PLAN_SHA)


def test_an_existing_lock_is_never_overwritten(tmp_path):
    (tmp_path / "configs").mkdir()
    (tmp_path / fp.TEST_LOCK).write_text("{}", encoding="utf-8")
    with pytest.raises(ValueError, match="never overwritten"):
        lock.write(tmp_path, [])


def test_test_evaluation_uses_the_locked_config_and_validation_runs(tmp_path):
    rows = [{"split": "validation", "run": "v1"}, {"split": "test", "run": "t1"}]
    with pytest.raises(ValueError, match="under the test lock"):
        ev11.check_test_lock(tmp_path, rows, b"{}")
    (tmp_path / "configs").mkdir()
    good = {
        "evaluation_config_sha256": hashlib.sha256(b"{}").hexdigest(),
        "validation_runs": {"v1": "x"},
    }
    (tmp_path / fp.TEST_LOCK).write_text(json.dumps(good), encoding="utf-8")
    ev11.check_test_lock(tmp_path, rows, b"{}")
    with pytest.raises(ValueError, match="evaluation config"):
        ev11.check_test_lock(tmp_path, rows, b"{ }")
    with pytest.raises(ValueError, match="validation runs"):
        ev11.check_test_lock(tmp_path, rows + [{"split": "validation", "run": "v2"}], b"{}")
