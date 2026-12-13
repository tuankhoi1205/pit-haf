"""Reasoning-on variant of the final pipeline: a second registered experiment.

The main experiment calls qwen3:4b with ``think: false`` and a JSON grammar, so the model writes
JSON from its first token although the tag is a Thinking model. This runner is the frozen v1.0
pipeline and prompt set with ``configs/final_pipeline_thinking_v1_0.json``, which may differ from
the main config only in the model's reasoning flag, context size, output budget and timeout, and
in running the arms L1, D2, L2 and HAF. Runs land in the ``final-runs`` namespace; they carry
another plan hash, so they are evaluated apart from the main runs.

The variant has its own test lock, ``configs/final_test_lock_thinking_v1_0.json``. It is written
from this variant's validation runs, only while no sealed evaluation holds test rows, and it
pins the Ollama version of those runs; a test run on another version is refused.

``--compare`` sets this variant against main runs of the same samples: per arm, the Macro-F1
difference on samples both answered, over month blocks, with Holm over the compared arms.
"""

import argparse
import hashlib
import json
import tempfile
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal

from pydantic import Field

from pit_haf.data.hub import file_sha
from pit_haf.llm.ollama import OllamaAdapter, OllamaConfig
from pit_haf.research import final_claim_labels as claims
from pit_haf.research import final_evaluation as fe
from pit_haf.research import final_evaluation_v11 as ev11
from pit_haf.research import final_market as transport
from pit_haf.research import final_pipeline as fp
from pit_haf.research import final_prompts as prompts
from pit_haf.research import final_test_lock as main_lock
from pit_haf.research import structured_coverage as archive
from pit_haf.research.calendar_audit import output_base

PROFILE = "configs/final_pipeline_thinking_v1_0.json"
TEST_LOCK = "configs/final_test_lock_thinking_v1_0.json"
ARMS = ["L1_naive_lexical_rag", "D2_ungated_rag", "L2_pit_single_agent", "HAF_pit_hierarchical"]
MODEL_FIELDS = ("num_ctx", "num_predict", "think", "timeout_seconds")
COMPARISONS = "final-thinking-comparisons"
COMPARED = ("L1_naive_lexical_rag", "L2_pit_single_agent", "HAF_pit_hierarchical")
decode = transport.decode


class Model(fp.Model):
    num_ctx: Literal[8192]
    num_predict: int = Field(ge=1024, le=4096)
    think: Literal[True]


class Plan(fp.Plan):
    model: Model


class Config(OllamaConfig):
    """The audited adapter's config with the reasoning settings its base class forbids."""

    num_ctx: Literal[8192] = 8192
    num_predict: int = Field(default=4096, ge=1, le=4096)
    think: Literal[True] = True


def check(main, variant):
    """The variant may change only the model's reasoning settings and the arm list."""
    if variant.arms != ARMS:
        raise ValueError("The thinking config must run the registered arms")
    left, right = (p.model_dump(exclude={"arms", "test_split"}) for p in (main, variant))
    for side in (left, right):
        side["model"] = {k: v for k, v in side["model"].items() if k not in MODEL_FIELDS}
    if left != right:
        raise ValueError(
            "The thinking config differs from the main config beyond reasoning settings and arms"
        )


def guard(root, raw, split):
    """The test split needs this variant's own lock; returns it so the run can check the runtime."""
    if split != "test":
        return None
    path = root / TEST_LOCK
    if not path.exists():
        raise ValueError("Test split is locked: no thinking test-lock file")
    lock = decode(path.read_bytes())
    expected = {
        "config_sha256": hashlib.sha256(raw).hexdigest(),
        "prompt_sha256": main_lock.prompt_sha(),
    }
    if {k: lock.get(k) for k in expected} != expected:
        raise ValueError("Thinking test lock does not name this config and prompt set")
    return lock


def reasoning_stats(folder):
    """Stored responses that carry reasoning text, so a run that did not reason is visible."""
    responses = with_reasoning = characters = 0
    for path in sorted((folder / "calls").glob("*/attempt-*/response.raw")):
        responses += 1
        try:
            message = json.loads(path.read_bytes()).get("message") or {}
        except (ValueError, AttributeError):
            continue
        text = message.get("thinking") or ""
        with_reasoning += bool(text.strip())
        characters += len(text)
    return {
        "responses": responses,
        "responses_with_reasoning": with_reasoning,
        "reasoning_characters": characters,
    }


def build(root, split, *, months=None, tickers=None, limit=None, adapter=None, test_fixture=False):
    """Same steps as ``final_pipeline.build`` with this variant's plan, adapter and test guard."""
    root = root.resolve()
    raw = (root / PROFILE).read_bytes()
    plan = Plan.model_validate_json(raw)
    fp.runnable(plan)
    check(fp.Plan.model_validate_json((root / fp.PROFILE).read_bytes()), plan)
    lock = guard(root, raw, split)
    if adapter is not None and not test_fixture:
        raise ValueError("An injected model adapter requires an explicit test fixture")
    inputs = fp.Inputs(root, plan)
    folder = transport.new_folder(root, fp.NAMESPACE)
    (folder / "plan.json").write_bytes(raw)
    if adapter is None:
        adapter = OllamaAdapter(Config(model=plan.model.name, num_ctx=plan.model.num_ctx,
                                       num_predict=plan.model.num_predict, max_retries=0,
                                       timeout_seconds=plan.model.timeout_seconds))  # fmt: skip
        inspection = adapter.inspect(folder / "model")
        if inspection["digest"].removeprefix("sha256:") != plan.model.digest:
            raise ValueError("Installed model digest differs from the pinned digest; run stopped")
        if lock is not None and inspection["server_version"] != lock.get("ollama_version"):
            raise ValueError("Installed Ollama version differs from the lock; run stopped")
    samples = fp.select(inputs, split, months, tickers, limit)
    selection = {"split": split, "months": months, "tickers": tickers, "limit": limit, "arms": plan.arms,
                 "sample_ids": [s["sample_id"] for s in samples]}  # fmt: skip
    caller = fp.Caller(plan, folder, adapter)
    summary = fp.execute(folder, plan, inputs, caller, samples, plan.arms)
    fp.dump(folder / "summary.json", summary)
    for name, path in fp.code_paths().items():
        (folder / name).parent.mkdir(exist_ok=True)
        (folder / name).write_bytes(path.read_bytes())
    (folder / "code" / "final_pipeline_thinking.py").write_bytes(Path(__file__).read_bytes())
    (folder / "prompts.json").write_bytes(
        (json.dumps(prompts.texts(), ensure_ascii=False, indent=2) + "\n").encode()
    )
    fp.dump(folder / "variant.json", {"variant": "thinking", "runner_sha256": file_sha(Path(__file__)),
                                      "main_config_sha256": file_sha(root / fp.PROFILE),
                                      "reasoning": reasoning_stats(folder)})  # fmt: skip
    fp.dump(folder / "manifest.json", fp.manifest_for(raw, plan, selection, test_fixture))
    archive.seal(folder)
    return folder, summary


def replay(root, folder, *, test_fixture=False):
    """``final_pipeline.replay`` for this variant's plan: every sample again, without the model."""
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


def evaluations_with_test(root):
    """Stored readings of test outputs; the variant is locked before any exists.

    These are sealed evaluations with test rows and exported claim sheets, which show test
    claims to the human labeller.
    """
    found = []
    for namespace in (fe.NAMESPACE, ev11.NAMESPACE):
        base = output_base(root, namespace)
        for path in sorted(base.glob("*/evaluation.json")):
            if "test" in decode(path.read_bytes()).get("splits", {}):
                found.append(f"{namespace}/{path.parent.name}")
    for path in sorted(output_base(root, claims.SHEETS).glob("*/manifest.json")):
        found.append(f"{claims.SHEETS}/{path.parent.name}")
    return found


def run_version(root, run_id):
    folder, _ = fe.sealed_run(root, run_id)
    return decode((folder / "model" / "inspection.json").read_bytes())["server_version"]


def lock_check(root, validation_runs):
    """Preconditions of the variant's test lock; writes nothing."""
    root = root.resolve()
    raw = (root / PROFILE).read_bytes()
    plan = Plan.model_validate_json(raw)
    fp.runnable(plan)
    main_raw = (root / fp.PROFILE).read_bytes()
    check(fp.Plan.model_validate_json(main_raw), plan)
    if not (root / fp.TEST_LOCK).exists():
        raise ValueError("The thinking variant is registered after the main test lock")
    evaluated = evaluations_with_test(root)
    if evaluated:
        raise ValueError("Test outputs were already read: " + ", ".join(evaluated[:3]))
    plan_sha = hashlib.sha256(raw).hexdigest()
    samples = decode((fp.sealed(root, plan.market_panel) / "samples.json").read_bytes())
    wanted = {
        s["sample_id"]
        for s in samples
        if s["split"] == "validation" and s["label_status"] == "available"
    }
    seen, seals = main_lock.coverage(root, validation_runs, plan_sha)
    if set(seen) != wanted:
        missing, extra = sorted(wanted - set(seen)), sorted(set(seen) - wanted)
        raise ValueError(f"Validation coverage differs: missing {missing[:5]}, extra {extra[:5]}")
    versions = sorted({run_version(root, r) for r in validation_runs})
    if len(versions) != 1:
        raise ValueError("Validation runs were made on different Ollama versions")
    return {
        "protocol": "final_test_lock_thinking_v1.0",
        "final_protocol_sha256": plan.final_protocol_sha256,
        "config_sha256": plan_sha,
        "main_config_sha256": hashlib.sha256(main_raw).hexdigest(),
        "main_test_lock_sha256": file_sha(root / fp.TEST_LOCK),
        "prompt_sha256": main_lock.prompt_sha(),
        "prompt_version": prompts.PROMPT_VERSION,
        "evaluation_config_sha256": file_sha(root / ev11.PROFILE),
        "model_digest": plan.model.digest,
        "ollama_version": versions[0],
        "validation_runs": dict(sorted(seals.items())),
        "validation_samples": len(seen),
        "sealed_evaluations_with_test_rows": 0,
        "rules": "second registered experiment next to the main test lock; one test run per arm; "
        "a rerun is a new recorded run with its reason; no change to prompts, model settings, "
        "rules, thresholds or samples after this lock",
    }


def lock_write(root, validation_runs):
    root = root.resolve()
    target = root / TEST_LOCK
    if target.exists():
        raise ValueError("The thinking test lock already exists and is never overwritten")
    lock = lock_check(root, validation_runs)
    lock["locked_at"] = datetime.now(UTC).isoformat(timespec="seconds")
    target.write_bytes((json.dumps(lock, indent=2) + "\n").encode())
    return lock


def paired_difference(rows, arm):
    """Macro-F1 of the reasoning run minus the main run of one arm, on samples both answered."""
    both = [
        r
        for r in rows
        if r["thinking"][arm]["direction"] in fe.CLASSES
        and r["main"][arm]["direction"] in fe.CLASSES
    ]
    left = fe.classification([(r["thinking"][arm]["direction"], r["label"]) for r in both])
    right = fe.classification([(r["main"][arm]["direction"], r["label"]) for r in both])
    if left["macro_f1"] is None or right["macro_f1"] is None:
        return None
    return left["macro_f1"] - right["macro_f1"]


def binding(root, runs, schema):
    """The one plan a set of sealed runs shares, read with its side's schema, and its hashes."""
    found, raws = set(), set()
    for run_id in runs:
        folder, _ = fe.sealed_run(root, run_id)
        manifest = decode((folder / "manifest.json").read_bytes())
        found.add((manifest["plan_sha256"], manifest["prompt_sha256"]))
        raws.add((folder / "plan.json").read_bytes())
    if len(found) != 1 or len(raws) != 1:
        raise ValueError("Compared runs of one side must share one plan and prompt set")
    return (*found.pop(), schema.model_validate_json(raws.pop()))


def compare(root, main_runs, variant_runs, *, resamples=2000, seed=20261127):
    """Reasoning runs against main runs of the same samples, arm by arm, over month blocks."""
    root = root.resolve()
    main_sha, main_prompt, main_plan = binding(root, main_runs, fp.Plan)
    sha, prompt, plan = binding(root, variant_runs, Plan)
    if main_prompt != prompt:
        raise ValueError("Compared sides must share the prompt set")
    check(main_plan, plan)
    main_rows, main_panel = fe.joined_rows(root, main_runs)
    variant_rows, panel = fe.joined_rows(root, variant_runs)
    if main_panel != panel or [r["sample_id"] for r in main_rows] != [
        r["sample_id"] for r in variant_rows
    ]:
        raise ValueError("Compared sides must cover the same samples of one market panel")
    rows = [
        {**{k: v[k] for k in ("sample_id", "month", "split", "label")},
         "thinking": v["arms"], "main": m["arms"]}
        for m, v in zip(main_rows, variant_rows, strict=True)
    ]  # fmt: skip
    splits = sorted({r["split"] for r in rows})
    if "test" in splits:
        if not all((root / p).exists() for p in (fp.TEST_LOCK, TEST_LOCK)):
            raise ValueError("Test outputs are compared only under both test locks")
        locked = [
            decode((root / p).read_bytes())["config_sha256"] for p in (fp.TEST_LOCK, TEST_LOCK)
        ]
        if locked != [main_sha, sha]:
            raise ValueError("Compared test runs must use the two locked configs")
    per_split = {}
    for split in splits:
        subset = [r for r in rows if r["split"] == split]
        endpoints = {
            arm: fe.bootstrap(subset, lambda rs, arm=arm: paired_difference(rs, arm),
                              resamples=resamples, seed=seed)
            for arm in COMPARED
        }  # fmt: skip
        per_split[split] = {
            "samples": len(subset),
            "months": len({r["month"] for r in subset}),
            "macro_f1_thinking_minus_main": endpoints,
            "holm_adjusted_p": fe.holm({k: v.get("p_value") for k, v in endpoints.items()}),
            "same_direction_share": {
                arm: sum(
                    r["thinking"][arm]["direction"] == r["main"][arm]["direction"] for r in subset
                )
                / len(subset)
                for arm in COMPARED
            },  # fmt: skip
        }
    result = {
        "protocol": "final_thinking_comparison_v1.0",
        "main_runs": list(main_runs),
        "thinking_runs": list(variant_runs),
        "arms": list(COMPARED),
        "splits": per_split,
        "statistics": {"resamples": resamples, "seed": seed, "unit": "decision month block"},
        "development_diagnostic_only": "test" not in splits,
    }
    folder = transport.new_folder(root, COMPARISONS)
    transport.dump(folder / "comparison.json", result)
    seals = {r: fe.sealed_run(root, r)[1] for r in [*main_runs, *variant_runs]}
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
    group.add_argument("--evaluate", action="store_true")
    group.add_argument("--compare", action="store_true")
    cli.add_argument("--months", default="")
    cli.add_argument("--tickers", default="")
    cli.add_argument("--limit", type=int)
    cli.add_argument("--runs", default="", help="comma-separated run IDs of this variant")
    cli.add_argument("--main-runs", default="", help="main runs of the same samples (--compare)")
    cli.add_argument("--resamples", type=int, default=2000)
    args = cli.parse_args()
    split = lambda s: [x for x in s.split(",") if x] or None  # noqa: E731
    if args.replay:
        out = {"path": str(args.replay), **replay(args.root, args.replay)}
    elif args.lock_check or args.lock_write:
        action = lock_check if args.lock_check else lock_write
        print(json.dumps(action(args.root, split(args.runs) or []), indent=2))
        return
    elif args.evaluate:
        folder, result = ev11.build(args.root, split(args.runs) or [], resamples=args.resamples,
                                    test_lock=TEST_LOCK)  # fmt: skip
        out = {"path": str(folder), "splits": sorted(result["splits"])}
    elif args.compare:
        folder, result = compare(args.root, split(args.main_runs) or [], split(args.runs) or [],
                                 resamples=args.resamples)  # fmt: skip
        out = {"path": str(folder), "splits": sorted(result["splits"])}
    else:
        folder, summary = build(args.root, args.split, months=split(args.months),
                                tickers=split(args.tickers), limit=args.limit)  # fmt: skip
        out = {"path": str(folder), **summary}
    print(json.dumps(out, ensure_ascii=False))


if __name__ == "__main__":
    main()
