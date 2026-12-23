"""Exploratory prompt variant v2 of the single-agent arm, on the Instruct model and runtime.

Prompt set v2.1 (``final_prompts_v2``) asks the L2 analyst to weigh a fall against a rise and
tells the decision step that a sound business alone is no reason for UP. It was designed after
the 2025 test results of the main pipeline and of the Instruct variant were read, so it is an
exploratory experiment: its runs on the test months never replace a locked result.

``configs/final_pipeline_v2_0.json`` is the Instruct config with only two changes: the arm list
(L2 alone) and the prompt version. The model, its settings, the evidence and the retrieval are
the Instruct variant's, and runs go to the same frozen Ollama server through ``--ollama-url``.
So ``--compare`` against Instruct runs of the same samples isolates the prompt change: the
same model on the same runtime, only the two L2 prompts differ.

The steps follow the Instruct runner: development and validation runs, a lock written from
the validation runs (``configs/final_test_lock_v2_0.json``, which records that test outputs
were read before it), then one run of each test month under that lock. Every run and replay
puts the v2.1 texts into the prompt module only while it runs.
"""

import argparse
import hashlib
import json
import tempfile
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal

from pit_haf.data.hub import file_sha
from pit_haf.research import final_evaluation as fe
from pit_haf.research import final_market as transport
from pit_haf.research import final_pipeline as fp
from pit_haf.research import final_pipeline_instruct as ins
from pit_haf.research import final_pipeline_thinking as th
from pit_haf.research import final_prompts as prompts
from pit_haf.research import final_prompts_v2 as v2p
from pit_haf.research import final_test_lock as main_lock
from pit_haf.research import structured_coverage as archive
from pit_haf.research.calendar_audit import output_base

PROFILE = "configs/final_pipeline_v2_0.json"
TEST_LOCK = "configs/final_test_lock_v2_0.json"
ARM = "L2_pit_single_agent"
ARMS = [ARM]
COMPARISONS = "final-v2-comparisons"
SIDES = ("v2", "base")
decode = transport.decode


class Plan(ins.Plan):
    prompt_version: Literal["final_prompts_v2.1"]


def check(base, variant):
    """v2 may differ from the Instruct config only in its arm list and prompt set."""
    if variant.arms != ARMS:
        raise ValueError("The v2 config must run only the single-agent arm")
    skip = {"arms", "test_split", "prompt_version"}
    if base.model_dump(exclude=skip) != variant.model_dump(exclude=skip):
        raise ValueError("The v2 config differs from the Instruct config beyond arms and prompts")


def prompt_sha():
    with v2p.active():
        return main_lock.prompt_sha()


def load_plan(root):
    raw = (root / PROFILE).read_bytes()
    plan = Plan.model_validate_json(raw)
    check(ins.Plan.model_validate_json((root / ins.PROFILE).read_bytes()), plan)
    return raw, plan


def guard(root, raw, split):
    """The test split needs the v2 lock; returns it so the run can check the runtime."""
    if split != "test":
        return None
    path = root / TEST_LOCK
    if not path.exists():
        raise ValueError("Test split is locked: no v2 test-lock file")
    lock = decode(path.read_bytes())
    expected = {"config_sha256": hashlib.sha256(raw).hexdigest(), "prompt_sha256": prompt_sha()}
    if {k: lock.get(k) for k in expected} != expected:
        raise ValueError("v2 test lock does not name this config and prompt set")
    return lock


def build(root, split, *, months=None, tickers=None, limit=None, adapter=None, test_fixture=False,
          base_url=None):  # fmt: skip
    """``final_pipeline.build`` with this variant's plan, prompt set and test guard."""
    root = root.resolve()
    raw, plan = load_plan(root)
    lock = guard(root, raw, split)
    if adapter is not None and not test_fixture:
        raise ValueError("An injected model adapter requires an explicit test fixture")
    with v2p.active():
        fp.runnable(plan)
        inputs = fp.Inputs(root, plan)
        folder = transport.new_folder(root, fp.NAMESPACE)
        (folder / "plan.json").write_bytes(raw)
        server = None
        if adapter is None:
            adapter = ins.model_adapter(plan, base_url)
            server = adapter.config.base_url
            inspection = adapter.inspect(folder / "model")
            if inspection["digest"].removeprefix("sha256:") != plan.model.digest:
                raise ValueError(
                    "Installed model digest differs from the pinned digest; run stopped"
                )
            if lock is not None and inspection["server_version"] != lock.get("ollama_version"):
                raise ValueError("Installed Ollama version differs from the lock; run stopped")
        samples = fp.select(inputs, split, months, tickers, limit)
        selection = {"split": split, "months": months, "tickers": tickers, "limit": limit,
                     "arms": plan.arms, "sample_ids": [s["sample_id"] for s in samples]}  # fmt: skip
        caller = fp.Caller(plan, folder, adapter)
        summary = fp.execute(folder, plan, inputs, caller, samples, plan.arms)
        fp.dump(folder / "summary.json", summary)
        for name, path in fp.code_paths().items():
            (folder / name).parent.mkdir(exist_ok=True)
            (folder / name).write_bytes(path.read_bytes())
        for module in (ins, v2p):
            (folder / "code" / Path(module.__file__).name).write_bytes(
                Path(module.__file__).read_bytes()
            )
        (folder / "code" / "final_pipeline_v2.py").write_bytes(Path(__file__).read_bytes())
        (folder / "prompts.json").write_bytes(
            (json.dumps(prompts.texts(), ensure_ascii=False, indent=2) + "\n").encode()
        )
        fp.dump(folder / "variant.json", {"variant": "v2-two-sided-l2",
                                          "runner_sha256": file_sha(Path(__file__)),
                                          "prompts_sha256": file_sha(Path(v2p.__file__)),
                                          "base_config_sha256": file_sha(root / ins.PROFILE),
                                          "ollama_base_url": server,
                                          "reasoning": th.reasoning_stats(folder)})  # fmt: skip
        fp.dump(folder / "manifest.json", fp.manifest_for(raw, plan, selection, test_fixture))
    archive.seal(folder)
    return folder, summary


def replay(root, folder, *, test_fixture=False):
    """Every sample of a sealed v2 run again from its stored responses, without the model."""
    root, folder = root.resolve(), Path(folder).absolute()
    if folder.parent != output_base(root, fp.NAMESPACE) or not fp.RUN.fullmatch(folder.name):
        raise ValueError("Invalid final run locator")
    recorded = decode((folder / "integrity.json").read_bytes())["files"]
    if recorded != archive.files(folder):
        raise ValueError("Final run archive hash differs")
    raw = (folder / "plan.json").read_bytes()
    plan = Plan.model_validate_json(raw)
    manifest = decode((folder / "manifest.json").read_bytes())
    selection = manifest["selection"]
    with v2p.active():
        if manifest != fp.manifest_for(raw, plan, selection, test_fixture):
            raise ValueError("Final run code, prompt or plan binding differs")
        inputs = fp.Inputs(root, plan)
        wanted = set(selection["sample_ids"])
        keep = ["sample_id", "ticker", "month", "split", "decision_session", "decision_at"]
        samples = [{k: s[k] for k in keep} for s in inputs.samples if s["sample_id"] in wanted]
        samples.sort(key=lambda s: (s["month"], s["ticker"]))
        base = output_base(root, fp.NAMESPACE + "-replay-tmp")
        base.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=base) as scratch:
            scratch = Path(scratch)
            caller = fp.Caller(plan, scratch, replay_from=folder)
            summary = fp.execute(scratch, plan, inputs, caller, samples, selection["arms"])
            for path in sorted((scratch / "samples").glob("*.json")):
                if file_sha(path) != recorded.get("samples/" + path.name):
                    raise ValueError("Recomputed sample differs: " + path.name)
            if summary != decode((folder / "summary.json").read_bytes()):
                raise ValueError("Recomputed run summary differs")
    return summary


def lock_check(root, validation_runs):
    """Preconditions of the v2 test lock; writes nothing."""
    root = root.resolve()
    raw, plan = load_plan(root)
    if not (root / ins.TEST_LOCK).exists():
        raise ValueError("v2 is registered after the Instruct test lock")
    plan_sha = hashlib.sha256(raw).hexdigest()
    samples = decode((fp.sealed(root, plan.market_panel) / "samples.json").read_bytes())
    wanted = {
        s["sample_id"]
        for s in samples
        if s["split"] == "validation" and s["label_status"] == "available"
    }
    with v2p.active():
        seen, seals = main_lock.coverage(root, validation_runs, plan_sha)
    if set(seen) != wanted:
        missing, extra = sorted(wanted - set(seen)), sorted(set(seen) - wanted)
        raise ValueError(f"Validation coverage differs: missing {missing[:5]}, extra {extra[:5]}")
    versions = sorted({th.run_version(root, r) for r in validation_runs})
    if len(versions) != 1:
        raise ValueError("Validation runs were made on different Ollama versions")
    return {
        "protocol": "final_test_lock_v2",
        "exploratory": True,
        "test_outputs_read_before_this_lock": th.evaluations_with_test(root),
        "final_protocol_sha256": plan.final_protocol_sha256,
        "config_sha256": plan_sha,
        "base_config_sha256": file_sha(root / ins.PROFILE),
        "instruct_test_lock_sha256": file_sha(root / ins.TEST_LOCK),
        "prompt_sha256": prompt_sha(),
        "prompt_version": v2p.PROMPT_VERSION,
        "model_name": plan.model.name,
        "model_digest": plan.model.digest,
        "ollama_version": versions[0],
        "validation_runs": dict(sorted(seals.items())),
        "validation_samples": len(seen),
        "rules": "exploratory variant designed after the 2025 test results were read; one "
        "test run per month; a rerun is a new recorded run with its reason; no change to "
        "prompts, model, rules or samples after this lock; its test result never replaces "
        "a locked result",
    }


def lock_write(root, validation_runs):
    root = root.resolve()
    target = root / TEST_LOCK
    if target.exists():
        raise ValueError("The v2 test lock already exists and is never overwritten")
    lock = lock_check(root, validation_runs)
    lock["locked_at"] = datetime.now(UTC).isoformat(timespec="seconds")
    target.write_bytes((json.dumps(lock, indent=2) + "\n").encode())
    return lock


def paired(rows, metric):
    """v2 minus base on one classification metric, on samples both sides answered."""
    both = [r for r in rows if all(r["arms"][s]["direction"] in fe.CLASSES for s in SIDES)]
    values = [
        fe.classification([(r["arms"][s]["direction"], r["label"]) for r in both])[metric]
        for s in SIDES
    ]
    return None if None in values else values[0] - values[1]


def side_summary(rows, side):
    metrics = fe.arm_metrics(rows, side)
    answered = [
        r["arms"][side]["direction"] for r in rows if r["arms"][side]["direction"] in fe.CLASSES
    ]
    return {**metrics, "up_share": answered.count("UP") / len(answered) if answered else None}


def compare(root, base_runs, variant_runs, *, resamples=2000, seed=20261127):
    """v2 runs against Instruct runs of the same samples: only the L2 prompts differ."""
    root = root.resolve()
    base_sha, base_prompt, base_plan = th.binding(root, base_runs, ins.Plan)
    sha, prompt, plan = th.binding(root, variant_runs, Plan)
    check(base_plan, plan)
    if prompt != prompt_sha() or base_prompt == prompt:
        raise ValueError("v2 runs must carry the v2 prompt set and the base runs another")
    base_rows, base_panel = fe.joined_rows(root, base_runs)
    rows_v2, panel = fe.joined_rows(root, variant_runs)
    if base_panel != panel or [r["sample_id"] for r in base_rows] != [
        r["sample_id"] for r in rows_v2
    ]:
        raise ValueError("Compared sides must cover the same samples of one market panel")
    rows = [
        {**{k: v[k] for k in ("sample_id", "month", "split", "label")},
         "arms": {"v2": v["arms"][ARM], "base": b["arms"][ARM]}}
        for b, v in zip(base_rows, rows_v2, strict=True)
    ]  # fmt: skip
    splits = sorted({r["split"] for r in rows})
    if "test" in splits:
        if not all((root / p).exists() for p in (ins.TEST_LOCK, TEST_LOCK)):
            raise ValueError("Test outputs are compared only under both test locks")
        locked = [
            decode((root / p).read_bytes())["config_sha256"] for p in (ins.TEST_LOCK, TEST_LOCK)
        ]
        if locked != [base_sha, sha]:
            raise ValueError("Compared test runs must use the two locked configs")
    per_split = {}
    for split in splits:
        subset = [r for r in rows if r["split"] == split]
        per_split[split] = {
            "samples": len(subset),
            "months": len({r["month"] for r in subset}),
            "labels_up_share": sum(r["label"] == "UP" for r in subset) / len(subset),
            "sides": {s: side_summary(subset, s) for s in SIDES},
            "macro_f1_v2_minus_base": fe.bootstrap(
                subset, lambda rs: paired(rs, "macro_f1"), resamples=resamples, seed=seed
            ),
            "balanced_accuracy_v2_minus_base": fe.bootstrap(
                subset, lambda rs: paired(rs, "balanced_accuracy"), resamples=resamples, seed=seed
            ),
            "same_direction_share": sum(
                r["arms"]["v2"]["direction"] == r["arms"]["base"]["direction"] for r in subset
            )
            / len(subset),
        }
    result = {
        "protocol": "final_v2_comparison_v1.0",
        "arm": ARM,
        "base_runs": list(base_runs),
        "v2_runs": list(variant_runs),
        "splits": per_split,
        "statistics": {"resamples": resamples, "seed": seed, "unit": "decision month block"},
        "exploratory": True,
    }
    folder = transport.new_folder(root, COMPARISONS)
    transport.dump(folder / "comparison.json", result)
    seals = {r: fe.sealed_run(root, r)[1] for r in [*base_runs, *variant_runs]}
    transport.dump(folder / "manifest.json", {
        "runs": seals, "code_sha256": file_sha(Path(__file__)),
        "result_sha256": hashlib.sha256(json.dumps(result, sort_keys=True).encode()).hexdigest(),
    })  # fmt: skip
    archive.seal(folder)
    return folder, result


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--root", type=Path, default=Path("."))
    group = cli.add_mutually_exclusive_group(required=True)
    group.add_argument("--split", choices=["development", "validation", "test"])
    group.add_argument("--replay", type=Path)
    group.add_argument("--lock-check", action="store_true")
    group.add_argument("--lock-write", action="store_true")
    group.add_argument("--compare", action="store_true")
    cli.add_argument("--months", default="")
    cli.add_argument("--tickers", default="")
    cli.add_argument("--limit", type=int)
    cli.add_argument("--runs", default="", help="comma-separated run IDs of this variant")
    cli.add_argument("--base-runs", default="", help="Instruct runs of the same samples")
    cli.add_argument("--resamples", type=int, default=2000)
    cli.add_argument("--ollama-url", help="another loopback Ollama server; requests are unchanged")
    args = cli.parse_args()
    split = lambda s: [x for x in s.split(",") if x] or None  # noqa: E731
    if args.replay:
        out = {"path": str(args.replay), **replay(args.root, args.replay)}
    elif args.lock_check or args.lock_write:
        action = lock_check if args.lock_check else lock_write
        print(json.dumps(action(args.root, split(args.runs) or []), indent=2))
        return
    elif args.compare:
        folder, result = compare(args.root, split(args.base_runs) or [], split(args.runs) or [],
                                 resamples=args.resamples)  # fmt: skip
        out = {"path": str(folder), "splits": sorted(result["splits"])}
    else:
        folder, summary = build(args.root, args.split, months=split(args.months),
                                tickers=split(args.tickers), limit=args.limit,
                                base_url=args.ollama_url)  # fmt: skip
        out = {"path": str(folder), **summary}
    print(json.dumps(out, ensure_ascii=False))


if __name__ == "__main__":
    main()
