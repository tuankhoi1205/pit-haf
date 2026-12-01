"""Strict-only robustness of the final protocol: selected arms with report evidence only.

The protocol's ``strict_only_robustness`` reruns selected arms without news, whose provider
timestamps are unverified. This runner is the frozen v1.0 pipeline with
``configs/final_pipeline_reports_only_v1_0.json``, which may differ from the main config only in
having no news kinds and the arms L1, D2, L2 and HAF. Runs land in the ``final-runs`` namespace
with an unchanged manifest, so ``final_pipeline --replay`` replays them; they carry another plan
hash, so they are evaluated apart from the main runs. The test split needs the test lock to
name this config as ``reports_only_config_sha256``.
"""

import argparse
import hashlib
import json
from pathlib import Path

from pit_haf.data.hub import file_sha
from pit_haf.llm.ollama import OllamaAdapter, OllamaConfig
from pit_haf.research import final_market as transport
from pit_haf.research import final_pipeline as fp
from pit_haf.research import final_prompts as prompts
from pit_haf.research import structured_coverage as archive

PROFILE = "configs/final_pipeline_reports_only_v1_0.json"
LOCK_KEY = "reports_only_config_sha256"
ARMS = ["L1_naive_lexical_rag", "D2_ungated_rag", "L2_pit_single_agent", "HAF_pit_hierarchical"]


def check(main, variant):
    """The variant may change only the news kinds (to none) and the arm list."""
    if variant.gate["news_kinds"] or variant.arms != ARMS:
        raise ValueError("The reports-only config must have no news kinds and the registered arms")
    left = main.model_dump(exclude={"arms", "test_split"})
    right = variant.model_dump(exclude={"arms", "test_split"})
    left["gate"] = {k: v for k, v in left["gate"].items() if k != "news_kinds"}
    right["gate"] = {k: v for k, v in right["gate"].items() if k != "news_kinds"}
    if left != right:
        raise ValueError(
            "The reports-only config differs from the main config beyond news and arms"
        )


def guard(root, raw, split):
    if split != "test":
        return
    lock = root / fp.TEST_LOCK
    if not lock.exists():
        raise ValueError("Test split is locked: no test-lock file")
    expected = {LOCK_KEY: hashlib.sha256(raw).hexdigest(),
                "prompt_sha256": hashlib.sha256(fp.canonical(prompts.texts()).encode()).hexdigest()}  # fmt: skip
    if {k: transport.decode(lock.read_bytes()).get(k) for k in expected} != expected:
        raise ValueError("Test lock does not name the reports-only config and prompt set")


def build(root, split, *, months=None, tickers=None, limit=None, adapter=None, test_fixture=False):
    """Same steps as ``final_pipeline.build`` with this variant's config and test guard."""
    root = root.resolve()
    raw = (root / PROFILE).read_bytes()
    plan = fp.Plan.model_validate_json(raw)
    fp.runnable(plan)
    check(fp.Plan.model_validate_json((root / fp.PROFILE).read_bytes()), plan)
    guard(root, raw, split)
    if adapter is not None and not test_fixture:
        raise ValueError("An injected model adapter requires an explicit test fixture")
    inputs = fp.Inputs(root, plan)
    folder = transport.new_folder(root, fp.NAMESPACE)
    (folder / "plan.json").write_bytes(raw)
    if adapter is None:
        adapter = OllamaAdapter(OllamaConfig(model=plan.model.name, num_ctx=plan.model.num_ctx,
                                             num_predict=plan.model.num_predict, max_retries=0,
                                             timeout_seconds=plan.model.timeout_seconds))  # fmt: skip
        inspection = adapter.inspect(folder / "model")
        if inspection["digest"].removeprefix("sha256:") != plan.model.digest:
            raise ValueError("Installed model digest differs from the pinned digest; run stopped")
    samples = fp.select(inputs, split, months, tickers, limit)
    selection = {"split": split, "months": months, "tickers": tickers, "limit": limit, "arms": plan.arms,
                 "sample_ids": [s["sample_id"] for s in samples]}  # fmt: skip
    caller = fp.Caller(plan, folder, adapter)
    summary = fp.execute(folder, plan, inputs, caller, samples, plan.arms)
    fp.dump(folder / "summary.json", summary)
    for name, path in fp.code_paths().items():
        (folder / name).parent.mkdir(exist_ok=True)
        (folder / name).write_bytes(path.read_bytes())
    (folder / "code" / "final_pipeline_reports_only.py").write_bytes(Path(__file__).read_bytes())
    (folder / "prompts.json").write_bytes(
        (json.dumps(prompts.texts(), ensure_ascii=False, indent=2) + "\n").encode()
    )
    fp.dump(folder / "variant.json", {"variant": "strict_only_reports", "runner_sha256": file_sha(Path(__file__)),
                                      "main_config_sha256": file_sha(root / fp.PROFILE)})  # fmt: skip
    fp.dump(folder / "manifest.json", fp.manifest_for(raw, plan, selection, test_fixture))
    archive.seal(folder)
    return folder, summary


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--root", type=Path, default=Path("."))
    cli.add_argument("--split", choices=["development", "validation", "test"], required=True)
    cli.add_argument("--months", default="")
    cli.add_argument("--tickers", default="")
    cli.add_argument("--limit", type=int)
    args = cli.parse_args()
    split = lambda s: [x for x in s.split(",") if x] or None  # noqa: E731
    folder, summary = build(args.root, args.split, months=split(args.months),
                            tickers=split(args.tickers), limit=args.limit)  # fmt: skip
    print(json.dumps({"path": str(folder), **summary}, ensure_ascii=False))


if __name__ == "__main__":
    main()
