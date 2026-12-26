"""Runtime diagnostic of docs/research/66 and 79: the main config answered by another Ollama.

The main experiment ran on Ollama 0.40.21 and the Instruct variant on a frozen 0.40.24 copy, so
their comparison mixes the model with the runtime. This runner repeats the main validation runs
on a named loopback server: the main config and prompt set unchanged, the arms L1, D2, L2 and
HAF, validation only. The requests are the main pipeline's; each run records the address and
the version that answered, lands in the ``final-runs`` namespace with a ``variant.json`` and
replays like any main run.

``--compare`` sets such runs against the locked validation runs of the same samples: arm by arm,
the samples with the same direction, and for L1, L2 and HAF the Macro-F1 difference on samples
both answered, over month blocks, with Holm over those arms. Both sides must share the main plan
and prompt set and come from two different Ollama versions. Development and test are never run
or compared here.
"""

import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path

from pit_haf.data.hub import file_sha
from pit_haf.research import final_evaluation as fe
from pit_haf.research import final_market as transport
from pit_haf.research import final_pipeline as fp
from pit_haf.research import final_pipeline_instruct as instruct
from pit_haf.research import final_pipeline_thinking as th
from pit_haf.research import final_prompts as prompts
from pit_haf.research import structured_coverage as archive

SPLIT = "validation"
ARMS = ["L1_naive_lexical_rag", "D2_ungated_rag", "L2_pit_single_agent", "HAF_pit_hierarchical"]
COMPARED = ("L1_naive_lexical_rag", "L2_pit_single_agent", "HAF_pit_hierarchical")
COMPARISONS = "final-runtime-diagnostics"
PROTOCOL = "final_runtime_diagnostic_v1.0"


def build(root, *, months=None, base_url=None, adapter=None, test_fixture=False):
    """``final_pipeline.build`` for the registered arms on validation, answered by ``base_url``."""
    root = root.resolve()
    raw = (root / fp.PROFILE).read_bytes()
    plan = fp.Plan.model_validate_json(raw)
    fp.runnable(plan)
    if not set(ARMS) <= set(plan.arms):
        raise ValueError("The main config does not hold the registered arms")
    if adapter is not None and not test_fixture:
        raise ValueError("An injected model adapter requires an explicit test fixture")
    if adapter is None and base_url is None:
        raise ValueError("Name the Ollama server that answers this diagnostic")
    inputs = fp.Inputs(root, plan)
    folder = transport.new_folder(root, fp.NAMESPACE)
    (folder / "plan.json").write_bytes(raw)
    server = None
    if adapter is None:
        adapter = instruct.model_adapter(plan, base_url)
        server = adapter.config.base_url
        inspection = adapter.inspect(folder / "model")
        if inspection["digest"].removeprefix("sha256:") != plan.model.digest:
            raise ValueError("Installed model digest differs from the pinned digest; run stopped")
    samples = fp.select(inputs, SPLIT, months, None, None)
    selection = {"split": SPLIT, "months": months, "tickers": None, "limit": None, "arms": ARMS,
                 "sample_ids": [s["sample_id"] for s in samples]}  # fmt: skip
    caller = fp.Caller(plan, folder, adapter)
    summary = fp.execute(folder, plan, inputs, caller, samples, ARMS)
    fp.dump(folder / "summary.json", summary)
    for name, path in fp.code_paths().items():
        (folder / name).parent.mkdir(exist_ok=True)
        (folder / name).write_bytes(path.read_bytes())
    (folder / "code" / "final_runtime_diagnostic.py").write_bytes(Path(__file__).read_bytes())
    (folder / "prompts.json").write_bytes(
        (json.dumps(prompts.texts(), ensure_ascii=False, indent=2) + "\n").encode()
    )
    fp.dump(folder / "variant.json", {"variant": "runtime-diagnostic", "side": None,
                                      "runner_sha256": file_sha(Path(__file__)),
                                      "ollama_base_url": server})  # fmt: skip
    fp.dump(folder / "manifest.json", fp.manifest_for(raw, plan, selection, test_fixture))
    archive.seal(folder)
    return folder, summary


def difference(rows, arm):
    """Macro-F1 of the rerun minus the locked run of one arm, on samples both answered."""
    both = [
        r
        for r in rows
        if r["rerun"][arm]["direction"] in fe.CLASSES
        and r["locked"][arm]["direction"] in fe.CLASSES
    ]
    left = fe.classification([(r["rerun"][arm]["direction"], r["label"]) for r in both])
    right = fe.classification([(r["locked"][arm]["direction"], r["label"]) for r in both])
    if left["macro_f1"] is None or right["macro_f1"] is None:
        return None
    return left["macro_f1"] - right["macro_f1"]


def one_version(root, runs):
    versions = sorted({th.run_version(root, r) for r in runs})
    if len(versions) != 1:
        raise ValueError("The runs of one side were made on different Ollama versions")
    return versions[0]


def compare(root, locked_runs, rerun_runs, *, resamples=2000, seed=20261127):
    """Locked validation runs against their reruns on another Ollama version, arm by arm."""
    root = root.resolve()
    if th.binding(root, locked_runs, fp.Plan)[:2] != th.binding(root, rerun_runs, fp.Plan)[:2]:
        raise ValueError("Both sides must share the main plan and prompt set")
    versions = {"locked": one_version(root, locked_runs), "rerun": one_version(root, rerun_runs)}
    if versions["locked"] == versions["rerun"]:
        raise ValueError("The two sides must come from two different Ollama versions")
    locked_rows, panel = fe.joined_rows(root, locked_runs)
    rerun_rows, again = fe.joined_rows(root, rerun_runs)
    if panel != again or [r["sample_id"] for r in locked_rows] != [
        r["sample_id"] for r in rerun_rows
    ]:
        raise ValueError("Both sides must cover the same samples of one market panel")
    if {r["split"] for r in locked_rows} != {SPLIT}:
        raise ValueError("The runtime diagnostic reads validation runs only")
    rows = [
        {**{k: v[k] for k in ("sample_id", "month", "split", "label")},
         "locked": m["arms"], "rerun": v["arms"]}
        for m, v in zip(locked_rows, rerun_rows, strict=True)
    ]  # fmt: skip
    arms = {}
    for arm in ARMS:
        pairs = [(r["locked"][arm]["direction"], r["rerun"][arm]["direction"]) for r in rows]
        arms[arm] = {
            "samples": len(pairs),
            "same_direction": sum(a == b for a, b in pairs),
            "both_answered": sum(a in fe.CLASSES and b in fe.CLASSES for a, b in pairs),
            "locked": dict(sorted(Counter(a for a, _ in pairs).items())),
            "rerun": dict(sorted(Counter(b for _, b in pairs).items())),
        }
    endpoints = {
        arm: fe.bootstrap(rows, lambda rs, arm=arm: difference(rs, arm),
                          resamples=resamples, seed=seed)
        for arm in COMPARED
    }  # fmt: skip
    result = {
        "protocol": PROTOCOL,
        "locked_runs": list(locked_runs),
        "rerun_runs": list(rerun_runs),
        "ollama_versions": versions,
        "samples": len(rows),
        "months": len({r["month"] for r in rows}),
        "arms": arms,
        "macro_f1_rerun_minus_locked": endpoints,
        "holm_adjusted_p": fe.holm({k: v.get("p_value") for k, v in endpoints.items()}),
        "statistics": {"resamples": resamples, "seed": seed, "unit": "decision month block"},
        "development_diagnostic_only": True,
    }
    folder = transport.new_folder(root, COMPARISONS)
    transport.dump(folder / "comparison.json", result)
    seals = {r: fe.sealed_run(root, r)[1] for r in [*locked_runs, *rerun_runs]}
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
    group.add_argument("--run", action="store_true", help="one validation run on --ollama-url")
    group.add_argument("--replay", type=Path)
    group.add_argument("--compare", action="store_true")
    cli.add_argument("--months", default="")
    cli.add_argument("--ollama-url", help="the loopback Ollama server that answers the run")
    cli.add_argument("--locked-runs", default="", help="locked validation runs (--compare)")
    cli.add_argument("--runs", default="", help="reruns of the same samples (--compare)")
    cli.add_argument("--resamples", type=int, default=2000)
    args = cli.parse_args()
    split = lambda s: [x for x in s.split(",") if x] or None  # noqa: E731
    if args.replay:
        out = {"path": str(args.replay), **fp.replay(args.root, args.replay)}
    elif args.compare:
        folder, result = compare(args.root, split(args.locked_runs) or [], split(args.runs) or [],
                                 resamples=args.resamples)  # fmt: skip
        out = {"path": str(folder), **result}
    else:
        folder, summary = build(args.root, months=split(args.months), base_url=args.ollama_url)
        out = {"path": str(folder), **summary}
    print(json.dumps(out, ensure_ascii=False))


if __name__ == "__main__":
    main()
