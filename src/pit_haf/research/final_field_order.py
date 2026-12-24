"""Exploratory variant: the Instruct model writes each answer in the designed field order.

The frozen prompt set (``final_prompts`` v1.4) puts the reasoning fields of every answer before
its verdict field and relies on the schema order being the order the model writes in. That
holds for the main model. Every stored answer of the Instruct model instead has the keys of
each object in alphabetical order: a decision starts with ``abstain_reason`` and writes
``summary`` after ``direction``, a specialist writes ``stance`` before ``summary`` and the risk
step writes ``level`` before ``risks``. The main model on the same Ollama version keeps the
schema order, so the server version is not the cause; the server starts the two models with
different chat-template settings, and why that changes the order was not established.

This variant renames the top-level keys of the three affected schemas with a letter prefix
(``a_claims`` ... ``e_abstain_reason``), so that the alphabetical order is the designed order,
and names the same keys in the answer line of each prompt. Nothing else changes: the model, its
settings, the evidence, the retrieval, the arms and every other sentence are the Instruct
variant's. A claim keeps its two keys and a verdict item is already in order.

The pipeline still reads the usual field names: ``Restoring`` wraps the caller, so the model is
asked with the renamed schemas, stored responses keep what the model wrote, and each answer is
handed on with its usual keys. ``written`` counts, from the stored text of a run, how many
answers were written in the designed order.

The variant was designed after the 2025 test results were read, so it is exploratory. This
module refuses the test split.
"""

import argparse
import contextlib
import hashlib
import json
import re
import tempfile
from collections import Counter
from pathlib import Path
from typing import Literal

from pydantic import create_model

from pit_haf.data.hub import file_sha
from pit_haf.research import final_evaluation as fe
from pit_haf.research import final_market as transport
from pit_haf.research import final_pipeline as fp
from pit_haf.research import final_pipeline_instruct as ins
from pit_haf.research import final_pipeline_thinking as th
from pit_haf.research import final_prompts as base
from pit_haf.research import final_test_lock as main_lock
from pit_haf.research import structured_coverage as archive
from pit_haf.research.calendar_audit import output_base

PROFILE = "configs/final_field_order_v1_0.json"
PROMPT_VERSION = "final_prompts_v1.4-field-order-1"
BASE_VERSION = "final_prompts_v1.4"
COMPARISONS = "final-field-order-comparisons"
SIDES = ("ordered", "base")
PRIMARY = ("L2_pit_single_agent", "HAF_pit_hierarchical")
RENAMED = (base.Decision, base.Findings, base.Risk)
decode = transport.decode

# New key of every top-level field, in the designed order of the frozen schema.
KEYS = {
    schema.__name__: {name: f"{'abcdefgh'[i]}_{name}" for i, name in enumerate(schema.model_fields)}
    for schema in RENAMED
}


def renamed(schema):
    """The same fields and limits under keys whose alphabetical order is the designed order."""
    fields = {
        KEYS[schema.__name__][name]: (info.annotation, info)
        for name, info in schema.model_fields.items()
    }
    return create_model(schema.__name__, __base__=base.Strict, **fields)


SCHEMAS = {schema.__name__: renamed(schema) for schema in RENAMED}


def restore(name, output):
    """An answer of a renamed schema under the usual keys; other answers unchanged."""
    keys = KEYS.get(name)
    return output if keys is None else {old: output[new] for old, new in keys.items()}


def answer_line(text, name):
    """``text`` with the keys of schema ``name`` renamed in its closing 'Trả JSON' sentence."""
    head, mark, tail = text.rpartition("Trả JSON")
    if not mark:
        raise ValueError("Prompt text has no answer line")
    for old, new in KEYS[name].items():
        tail, count = re.subn(rf"\b{old}\b", new, tail)
        if count != 1:
            raise ValueError(f"Answer line names {old} {count} times")
    return head + mark + tail


CHANGED = {
    "PROMPT_VERSION": PROMPT_VERSION,
    "DECIDE": answer_line(base.DECIDE, "Decision"),
    "NO_EVIDENCE": answer_line(base.NO_EVIDENCE, "Decision"),
    "DECIDE_FROM_REPORT": answer_line(base.DECIDE_FROM_REPORT, "Decision"),
    "SYNTHESIS": answer_line(base.SYNTHESIS, "Decision"),
    "ANALYST": answer_line(base.ANALYST, "Findings"),
    "SPECIALIST": {role: answer_line(text, "Findings") for role, text in base.SPECIALIST.items()},
    "RISK": answer_line(base.RISK, "Risk"),
    **SCHEMAS,
}


@contextlib.contextmanager
def active():
    """The renamed schemas and answer lines in ``final_prompts`` for the length of the block.

    The pinned module file never changes; the frozen v1.4 values are put back afterwards, also
    after an error. A nested block inside an active one changes nothing.
    """
    if all(getattr(base, name) == value for name, value in CHANGED.items()):
        yield
        return
    if base.PROMPT_VERSION != BASE_VERSION:
        raise ValueError("The field order variant applies only on top of the frozen v1.4 set")
    saved = {name: getattr(base, name) for name in CHANGED}
    for name, value in CHANGED.items():
        setattr(base, name, value)
    try:
        yield
    finally:
        for name, value in saved.items():
            setattr(base, name, value)


class Restoring:
    """The pipeline's caller; answers of the renamed schemas come back under the usual keys."""

    def __init__(self, caller):
        self.caller = caller

    @property
    def results(self):
        return self.caller.results

    def __call__(self, messages, schema):
        key, result, reused = self.caller(messages, schema)
        if result["status"] == "schema_valid":
            result = {**result, "output": restore(schema.__name__, result["output"])}
        return key, result, reused


class Plan(ins.Plan):
    prompt_version: Literal["final_prompts_v1.4-field-order-1"]


def check(instruct, variant):
    """The variant config is the Instruct config with another prompt version, nothing else."""
    skip = {"test_split", "prompt_version"}
    if instruct.model_dump(exclude=skip) != variant.model_dump(exclude=skip):
        raise ValueError("The field order config differs from the Instruct config")


def prompt_sha():
    with active():
        return main_lock.prompt_sha()


def load_plan(root):
    raw = (root / PROFILE).read_bytes()
    plan = Plan.model_validate_json(raw)
    check(ins.Plan.model_validate_json((root / ins.PROFILE).read_bytes()), plan)
    return raw, plan


def written(folder, *, with_new_keys=True):
    """Per renamed schema: stored answers of a run and how many are in the designed order.

    Reads the text the model returned, not the parsed answer. ``with_new_keys=False`` reads a
    run of the frozen schemas, where the designed order is the schema's own field order.
    """
    seen, counts = set(), {name: Counter() for name in KEYS}
    for path in sorted((folder / "samples").glob("*.json")):
        for call in decode(path.read_bytes())["calls"]:
            name, key = call["schema"], call["key"]
            text = folder / "calls" / key / "attempt-01" / "content.txt"
            if name not in KEYS or call["status"] != "schema_valid" or key in seen:
                continue
            seen.add(key)
            if not text.exists():
                counts[name]["without_stored_text"] += 1
                continue
            body = text.read_text(encoding="utf-8")
            keys = list(KEYS[name].values() if with_new_keys else KEYS[name])
            places = [body.find(f'"{k}"') for k in keys]
            counts[name]["answers"] += 1
            counts[name]["designed_order"] += -1 not in places and places == sorted(places)
    return {name: dict(sorted(c.items())) for name, c in counts.items()}


def refuse_test(split):
    if split == "test":
        raise ValueError("The field order variant is not registered for the test split")


def build(root, split, *, months=None, tickers=None, limit=None, adapter=None, test_fixture=False,
          base_url=None):  # fmt: skip
    """``final_pipeline.build`` with this variant's plan, schemas and answer lines."""
    root = root.resolve()
    refuse_test(split)
    raw, plan = load_plan(root)
    if adapter is not None and not test_fixture:
        raise ValueError("An injected model adapter requires an explicit test fixture")
    with active():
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
        samples = fp.select(inputs, split, months, tickers, limit)
        selection = {"split": split, "months": months, "tickers": tickers, "limit": limit,
                     "arms": plan.arms, "sample_ids": [s["sample_id"] for s in samples]}  # fmt: skip
        caller = Restoring(fp.Caller(plan, folder, adapter))
        summary = fp.execute(folder, plan, inputs, caller, samples, plan.arms)
        fp.dump(folder / "summary.json", summary)
        for name, path in fp.code_paths().items():
            (folder / name).parent.mkdir(exist_ok=True)
            (folder / name).write_bytes(path.read_bytes())
        for module in (ins.__file__, __file__):
            (folder / "code" / Path(module).name).write_bytes(Path(module).read_bytes())
        (folder / "prompts.json").write_bytes(
            (json.dumps(base.texts(), ensure_ascii=False, indent=2) + "\n").encode()
        )
        fp.dump(folder / "variant.json", {"variant": "field-order-prefix", "keys": KEYS,
                                          "runner_sha256": file_sha(Path(__file__)),
                                          "base_config_sha256": file_sha(root / ins.PROFILE),
                                          "ollama_base_url": server,
                                          "written": written(folder)})  # fmt: skip
        fp.dump(folder / "manifest.json", fp.manifest_for(raw, plan, selection, test_fixture))
    archive.seal(folder)
    return folder, summary


def replay(root, folder, *, test_fixture=False):
    """Every sample of a sealed run again from its stored responses, without the model."""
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
    with active():
        if manifest != fp.manifest_for(raw, plan, selection, test_fixture):
            raise ValueError("Final run code, prompt or plan binding differs")
        inputs = fp.Inputs(root, plan)
        wanted = set(selection["sample_ids"])
        keep = ["sample_id", "ticker", "month", "split", "decision_session", "decision_at"]
        samples = [{k: s[k] for k in keep} for s in inputs.samples if s["sample_id"] in wanted]
        samples.sort(key=lambda s: (s["month"], s["ticker"]))
        scratch_base = output_base(root, fp.NAMESPACE + "-replay-tmp")
        scratch_base.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=scratch_base) as scratch:
            scratch = Path(scratch)
            caller = Restoring(fp.Caller(plan, scratch, replay_from=folder))
            summary = fp.execute(scratch, plan, inputs, caller, samples, selection["arms"])
            for path in sorted((scratch / "samples").glob("*.json")):
                if file_sha(path) != recorded.get("samples/" + path.name):
                    raise ValueError("Recomputed sample differs: " + path.name)
            if summary != decode((folder / "summary.json").read_bytes()):
                raise ValueError("Recomputed run summary differs")
    return summary


def answered(rows, side):
    return [
        r["arms"][side]["direction"] for r in rows if r["arms"][side]["direction"] in fe.CLASSES
    ]


def up_share(rows, side):
    directions = answered(rows, side)
    return directions.count("UP") / len(directions) if directions else None


def coverage(rows, side):
    return len(answered(rows, side)) / len(rows) if rows else None


def gap(measure):
    """Ordered minus base on one measure of a side; None when either side has no value."""

    def statistic(rows):
        values = [measure(rows, side) for side in SIDES]
        return None if None in values else values[0] - values[1]

    return statistic


def paired(metric):
    """Ordered minus base on one classification metric, on samples both sides answered."""

    def statistic(rows):
        both = [r for r in rows if all(r["arms"][s]["direction"] in fe.CLASSES for s in SIDES)]
        values = [
            fe.classification([(r["arms"][s]["direction"], r["label"]) for r in both])[metric]
            for s in SIDES
        ]
        return None if None in values else values[0] - values[1]

    return statistic


def side_summary(rows, side):
    outputs = [r["arms"][side] for r in rows]
    extra = {}
    if any("specialist_stances" in o for o in outputs):
        stances = Counter(s for o in outputs for s in (o.get("specialist_stances") or {}).values())
        extra = {"specialist_stances": dict(sorted(stances.items())),
                 "risk_levels": dict(sorted(Counter(str(o.get("risk_level")) for o in outputs).items()))}  # fmt: skip
    reasons = Counter(o.get("abstain_reason") for o in outputs if o["direction"] == "ABSTAIN")
    return {**fe.arm_metrics(rows, side), "up_share": up_share(rows, side),
            "abstain_reasons": dict(sorted(reasons.items())), **extra}  # fmt: skip


def compare(root, base_runs, variant_runs, *, resamples=2000, seed=20261127):
    """Field order runs against Instruct runs of the same samples, arm by arm, over month blocks."""
    root = root.resolve()
    _, base_prompt, base_plan = th.binding(root, base_runs, ins.Plan)
    _, prompt, plan = th.binding(root, variant_runs, Plan)
    check(base_plan, plan)
    if prompt != prompt_sha() or base_prompt != main_lock.prompt_sha():
        raise ValueError("Compared sides must carry the field order set and the frozen set")
    base_rows, base_panel = fe.joined_rows(root, base_runs)
    ordered_rows, panel = fe.joined_rows(root, variant_runs)
    if base_panel != panel or [r["sample_id"] for r in base_rows] != [
        r["sample_id"] for r in ordered_rows
    ]:
        raise ValueError("Compared sides must cover the same samples of one market panel")
    if any(r["split"] == "test" for r in base_rows):
        raise ValueError("The field order variant is not compared on the test split")
    tests = {
        "up_share": gap(up_share),
        "coverage": gap(coverage),
        "balanced_accuracy": paired("balanced_accuracy"),
        "macro_f1": paired("macro_f1"),
    }
    per_split = {}
    for split in sorted({r["split"] for r in base_rows}):
        arms = {}
        for arm in plan.arms:
            rows = [
                {**{k: o[k] for k in ("sample_id", "month", "split", "label")},
                 "arms": {"ordered": o["arms"][arm], "base": b["arms"][arm]}}
                for b, o in zip(base_rows, ordered_rows, strict=True)
                if b["split"] == split
            ]  # fmt: skip
            arms[arm] = {
                "samples": len(rows),
                "months": len({r["month"] for r in rows}),
                "labels_up_share": sum(r["label"] == "UP" for r in rows) / len(rows),
                "sides": {side: side_summary(rows, side) for side in SIDES},
                "ordered_minus_base": {
                    name: fe.bootstrap(rows, statistic, resamples=resamples, seed=seed)
                    for name, statistic in tests.items()
                },
                "same_direction_share": sum(
                    r["arms"]["ordered"]["direction"] == r["arms"]["base"]["direction"]
                    for r in rows
                )
                / len(rows),
            }
        family = {
            f"{arm}:{name}": arms[arm]["ordered_minus_base"][name]["p_value"]
            for arm in PRIMARY
            if arm in arms
            for name in ("up_share", "coverage")
        }
        per_split[split] = {"arms": arms, "decision_change_holm_p": fe.holm(family)}
    result = {
        "protocol": "final_field_order_comparison_v1.0",
        "base_runs": list(base_runs),
        "ordered_runs": list(variant_runs),
        "written": {
            "base": [written(fe.sealed_run(root, r)[0], with_new_keys=False) for r in base_runs],
            "ordered": [written(fe.sealed_run(root, r)[0]) for r in variant_runs],
        },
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
    group.add_argument("--split", choices=["development", "validation"])
    group.add_argument("--replay", type=Path)
    group.add_argument("--written", type=Path, help="count the written field order of a run")
    group.add_argument("--compare", action="store_true")
    cli.add_argument("--months", default="")
    cli.add_argument("--tickers", default="")
    cli.add_argument("--limit", type=int)
    cli.add_argument("--frozen-keys", action="store_true", help="--written on a frozen-set run")
    cli.add_argument("--runs", default="", help="comma-separated run IDs of this variant")
    cli.add_argument("--base-runs", default="", help="Instruct runs of the same samples")
    cli.add_argument("--resamples", type=int, default=2000)
    cli.add_argument("--ollama-url", help="another loopback Ollama server; requests are unchanged")
    args = cli.parse_args()
    split = lambda s: [x for x in s.split(",") if x] or None  # noqa: E731
    if args.replay:
        out = {"path": str(args.replay), **replay(args.root, args.replay)}
    elif args.written:
        out = {"path": str(args.written),
               "written": written(args.written, with_new_keys=not args.frozen_keys)}  # fmt: skip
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
