"""Strict-only robustness runner: the config may differ only in news kinds and arms."""

import hashlib
import json
from pathlib import Path

import pytest

from pit_haf.research import final_pipeline as fp
from pit_haf.research import final_pipeline_reports_only as ro
from pit_haf.research import final_prompts as prompts

ROOT = Path(__file__).resolve().parents[1]


def plans():
    main = fp.Plan.model_validate_json((ROOT / fp.PROFILE).read_bytes())
    variant = fp.Plan.model_validate_json((ROOT / ro.PROFILE).read_bytes())
    return main, variant


def test_registered_variant_differs_only_in_news_and_arms():
    main, variant = plans()
    ro.check(main, variant)
    assert variant.gate["news_kinds"] == [] and variant.arms == ro.ARMS
    changed = variant.model_copy(update={"retrieval": {**variant.retrieval, "report_passages": 5}})
    with pytest.raises(ValueError, match="beyond news"):
        ro.check(main, changed)
    with pytest.raises(ValueError, match="no news kinds"):
        ro.check(main, variant.model_copy(update={"gate": main.gate}))


def test_test_split_needs_the_reports_only_lock_key(tmp_path):
    raw = (ROOT / ro.PROFILE).read_bytes()
    with pytest.raises(ValueError, match="locked"):
        ro.guard(tmp_path, raw, "test")
    (tmp_path / "configs").mkdir()
    prompt = hashlib.sha256(fp.canonical(prompts.texts()).encode()).hexdigest()
    main_only = {"config_sha256": hashlib.sha256(raw).hexdigest(), "prompt_sha256": prompt}
    (tmp_path / fp.TEST_LOCK).write_text(json.dumps(main_only), encoding="utf-8")
    with pytest.raises(ValueError, match="reports-only"):
        ro.guard(tmp_path, raw, "test")
    lock = {**main_only, ro.LOCK_KEY: hashlib.sha256(raw).hexdigest()}
    (tmp_path / fp.TEST_LOCK).write_text(json.dumps(lock), encoding="utf-8")
    ro.guard(tmp_path, raw, "test")
    ro.guard(tmp_path, raw, "validation")
