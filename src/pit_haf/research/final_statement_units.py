"""Exploratory change of the statement lines HAF reads: billions of dong, validation only.

The statement tool shows amounts in full (11.793.095.479.543 VND) and the model shortens them
itself, sometimes a thousand times too small (docs/research/74). The changed line gives the same
amount in tỷ đồng (11.793 tỷ đồng), so there is nothing left to convert. Name, year, line code,
label and every other part of the pipeline stay frozen.

Only samples whose evidence has a statement line can differ, so only those run. Two models:

- ``main``: its validation runs came from another Ollama version, so ``--side base`` runs the frozen
  HAF again on the registered version, and ``--side fixed`` builds on that run;
- ``instruct``: its validation runs already have the registered version and serve as the base side.

A request the change does not reach reuses the base side's stored response.

Steps, each a sealed run: ``--build``, ``--replay``, ``--sheet`` blind claims that cite a statement
line, ``--labels`` two independent labellings and a third where they differ, ``--evaluate``.
The test split is refused: this variant has no test run.
"""

import argparse
import json
import random
import re
import tempfile
from collections import Counter
from contextlib import contextmanager
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

from pit_haf.data.hub import file_sha
from pit_haf.research import final_citation_repair as cr
from pit_haf.research import final_claim_check as cc
from pit_haf.research import final_claim_labels as cl
from pit_haf.research import final_claim_replication as rp
from pit_haf.research import final_evaluation as fe
from pit_haf.research import final_evidence as ev
from pit_haf.research import final_market as transport
from pit_haf.research import final_number_format as nf
from pit_haf.research import final_pipeline as fp
from pit_haf.research import final_pipeline_instruct as ins
from pit_haf.research import final_price_line as pl
from pit_haf.research import final_prompts as prompts
from pit_haf.research import structured_coverage as archive
from pit_haf.research.calendar_audit import output_base

PROFILES = {
    "main": ("configs/final_statement_units_main_v1_0.json", fp.PROFILE, fp.Plan),
    "instruct": ("configs/final_statement_units_instruct_v1_0.json", ins.PROFILE, ins.Plan),
}
NAMESPACE = "final-statement-units"
ARM = "HAF_pit_hierarchical"
SIDES = ("fixed", "base")
KINDS = ("specialist", "final")
SEED = 20261227
SERVER_VERSION = "0.40.24"
VARIANT = "statement-units-v1"
PER_BILLION = {"VND": 10**9, "triệu đồng": 1000, "triệu VND": 1000}
decode = transport.decode
dump = transport.dump
frozen_items = fp.statement_items


def billions(value, unit):
    """A statement amount as 11.793 tỷ đồng; brackets mean a negative amount."""
    digits = re.fullmatch(r"(\(|-)?(\d{1,3}(?:\.\d{3})*)\)?", value)
    if digits is None or unit not in PER_BILLION:
        raise ValueError(f"Unknown statement amount: {value} {unit}")
    amount = Decimal(digits[2].replace(".", "")) / PER_BILLION[unit]
    step = Decimal("0.1") if amount < 100 else Decimal(1)
    text = f"{amount.quantize(step, ROUND_HALF_UP):,}".translate(str.maketrans(",.", ".,"))
    return f"{'-' if digits[1] else ''}{text} tỷ đồng"


def statement_items(lines):
    """The frozen items with only the amount and its unit rewritten."""
    items = frozen_items(lines)
    for item in items:
        line = lines["lines"][item["source"]["concept"]]
        old = f": {line['value']} {line['unit'] or ''} (mã "
        if item["text"].count(old) != 1:
            raise ValueError("The frozen statement line has another form")
        item["text"] = item["text"].replace(old, f": {billions(line['value'], line['unit'])} (mã ")
    return items


@contextmanager
def active(side):
    """The statement line of this side inside the pipeline for the duration of the block."""
    if fp.statement_items is not frozen_items:
        raise ValueError("The statement line is already replaced")
    fp.statement_items = {"fixed": statement_items, "base": frozen_items}[side]
    try:
        yield
    finally:
        fp.statement_items = frozen_items


def load_plan(root, model):
    """The model's frozen config with HAF alone; nothing else may differ."""
    own, frozen, schema = PROFILES[model]
    raw = (root / own).read_bytes()
    plan, base = schema.model_validate_json(raw), schema.model_validate_json((root / frozen).read_bytes())  # fmt: skip
    skip = {"arms", "test_split"}
    if plan.arms != [ARM] or plan.model_dump(exclude=skip) != base.model_dump(exclude=skip):
        raise ValueError("The config may differ from the frozen config only in its arm list")
    return raw, plan


def model_of(plan_bytes):
    name = decode(plan_bytes)["model"]["name"]
    return {"qwen3:4b": "main", "qwen3:4b-instruct-2507-q4_K_M": "instruct"}[name]


def variant(folder):
    path = folder / "variant.json"
    return decode(path.read_bytes()) if path.exists() else {"variant": "main"}


def with_statement(inputs, plan, sample):
    docs = ev.admitted(inputs.pool, sample["ticker"], sample["decision_at"], plan.gate)
    return ev.statement_lines(inputs.tool, [d for d in docs if d["family"] == "report"]) is not None  # fmt: skip


def chosen(inputs, plan, selection):
    wanted = set(selection["sample_ids"])
    rows = fp.select(inputs, selection["split"], selection["months"])
    return [s for s in rows if s["sample_id"] in wanted and with_statement(inputs, plan, s)]


def source_run(root, run_id, side):
    """The sealed run this side starts from: whose samples, and for ``fixed`` whose responses."""
    folder, seal = fe.sealed_run(root, run_id)
    model, made = model_of((folder / "plan.json").read_bytes()), variant(folder)
    allowed = {("main", "base"): "main", ("main", "fixed"): VARIANT, ("instruct", "fixed"): "instruct"}  # fmt: skip
    if allowed.get((model, side)) != made["variant"] or made.get("side", "base") != "base":
        raise ValueError(f"{run_id} cannot be the source of the {side} side")
    selection = decode((folder / "manifest.json").read_bytes())["selection"]
    if selection["split"] != "validation":
        raise ValueError("This variant runs on validation only")
    version = decode((folder / "model/inspection.json").read_bytes())["server_version"]
    if side == "fixed" and version != SERVER_VERSION:
        raise ValueError("The base side used another Ollama version: " + run_id)
    return folder, seal, model, selection


def build(root, source_id, side, base_url, adapter=None):
    """HAF on the samples of one source run that have a statement line."""
    root = root.resolve()
    source, seal, model, selection = source_run(root, source_id, side)
    raw, plan = load_plan(root, model)
    test_fixture = adapter is not None
    with active(side):
        fp.runnable(plan)
        inputs = fp.Inputs(root, plan)
        samples = chosen(inputs, plan, selection)
        adapter = adapter or ins.model_adapter(plan, base_url)
        folder = transport.new_folder(root, fp.NAMESPACE)
        (folder / "plan.json").write_bytes(raw)
        seen = adapter.inspect(folder / "model")
        if (seen["digest"].removeprefix("sha256:"), seen["server_version"]) != (
            plan.model.digest, SERVER_VERSION):  # fmt: skip
            raise ValueError("The local server has another model or version than registered")
        caller = pl.ReusingCaller(plan, folder, adapter, source if side == "fixed" else folder / "none")  # fmt: skip
        summary = fp.execute(folder, plan, inputs, caller, samples, plan.arms)
        dump(folder / "summary.json", summary)
        for name, path in fp.code_paths().items():
            (folder / name).parent.mkdir(exist_ok=True)
            (folder / name).write_bytes(path.read_bytes())
        (folder / "code" / Path(__file__).name).write_bytes(Path(__file__).read_bytes())
        (folder / "prompts.json").write_bytes(
            (json.dumps(prompts.texts(), ensure_ascii=False, indent=2) + "\n").encode()
        )
        dump(folder / "variant.json", {"variant": VARIANT, "side": side, "model": model,
                                       "runner_sha256": file_sha(Path(__file__)),
                                       "source_run": source_id, "source_seal_sha256": seal,
                                       "calls_reused": sorted(caller.reused)})  # fmt: skip
        used = {**selection, "arms": plan.arms, "sample_ids": [s["sample_id"] for s in samples]}
        dump(folder / "manifest.json", fp.manifest_for(raw, plan, used, test_fixture))
    archive.seal(folder)
    return folder, {**summary, "calls_reused": len(caller.reused)}


def replay(root, run_id):
    """Every sample again from the run's stored responses, without the model."""
    root = root.resolve()
    folder, _ = fe.sealed_run(root, run_id)
    made = variant(folder)
    if made["variant"] != VARIANT:
        raise ValueError("Not a run of this variant: " + run_id)
    raw, plan = load_plan(root, made["model"])
    if (folder / "plan.json").read_bytes() != raw:
        raise ValueError("The run used another config")
    selection = decode((folder / "manifest.json").read_bytes())["selection"]
    with active(made["side"]), tempfile.TemporaryDirectory() as scratch:
        inputs, scratch = fp.Inputs(root, plan), Path(scratch)
        samples = chosen(inputs, plan, selection)
        if [s["sample_id"] for s in samples] != selection["sample_ids"]:
            raise ValueError("The run's samples differ from the panel's")
        caller = fp.Caller(plan, scratch, replay_from=folder)
        summary = fp.execute(scratch, plan, inputs, caller, samples, plan.arms)
        for path in sorted((folder / "samples").glob("*.json")):
            if (scratch / "samples" / path.name).read_bytes() != path.read_bytes():
                raise ValueError("Recomputed sample differs: " + path.name)
    if summary != decode((folder / "summary.json").read_bytes()):
        raise ValueError("Recomputed run summary differs")
    return summary


def statement_claims(folder, result):
    """Claims of the fundamental specialist and of the final answer that cite a statement line."""
    found = []

    def keep(kind, text, evidence, lines):
        cited = cr.clean(evidence, lines)
        if any(c in lines and c.startswith("F") for c in cited):
            shown = [f"[{c}] {lines.get(c, '(ID không có trong bằng chứng)')}" for c in cited]
            english = nf.rewrite(text, [lines[c] for c in cited if c in lines]) != text
            found.append({"kind": kind, "claim": text, "cited": "\n".join(shown), "english": english})  # fmt: skip

    for call in result["calls"]:
        if call["arm"] != ARM or call["schema"] != "Findings":
            continue
        stored = folder / "calls" / call["key"]
        text = decode((stored / "attempt-01/request.json").read_bytes())["messages"][-1]["content"]
        lines = cl.evidence_lines(text)
        output = decode((stored / "result.json").read_bytes())["output"]
        for claim in (output or {}).get("claims", []):
            keep("specialist", claim["text"], claim["evidence"], lines)
    lines = cl.evidence_lines(cl.decision_request(folder, result, ARM))
    for claim in result["arms"][ARM].get("claims", []):
        keep("final", claim["text"], claim["evidence"], lines)
    return found


def load_results(folder):
    paths = sorted((folder / "samples").glob("*.json"))
    return {r["sample_id"]: r for r in (decode(p.read_bytes()) for p in paths)}


def sides(root, fixed_runs):
    """{(model, side, sample_id): (folder, result)} with both sides on the same samples."""
    results, seals = {}, {}
    for run_id in fixed_runs:
        folder, seals[run_id] = fe.sealed_run(root, run_id)
        made = variant(folder)
        if (made["variant"], made.get("side")) != (VARIANT, "fixed"):
            raise ValueError("Not a changed-line run of this variant: " + run_id)
        source, seal, model, _ = source_run(root, made["source_run"], "fixed")
        if seal != made["source_seal_sha256"]:
            raise ValueError("The base side changed: " + made["source_run"])
        seals[made["source_run"]] = seal
        fixed, base = load_results(folder), load_results(source)
        for sample_id, result in fixed.items():
            if (model, "fixed", sample_id) in results:
                raise ValueError("A sample appears twice: " + sample_id)
            results[model, "fixed", sample_id] = (folder, result)
            results[model, "base", sample_id] = (source, base[sample_id])
    return results, seals


def sheet_items(results):
    """One blind item per (sample, claim, evidence); ``uses`` says where it was said."""
    merged = {}
    for (model, side, sample_id), (folder, result) in results.items():
        for found in statement_claims(folder, result):
            item = merged.setdefault((sample_id, found["claim"], found["cited"]), {
                "sample_id": sample_id, "ticker": result["ticker"],
                "decision_at": result["decision_at"], "claim": found["claim"],
                "cited_evidence": found["cited"], "english": found["english"], "uses": []})  # fmt: skip
            item["uses"].append([model, side, found["kind"]])
    items = [merged[k] for k in sorted(merged)]
    random.Random(SEED).shuffle(items)
    return [{**i, "item_id": f"U{n:03d}"} for n, i in enumerate(items, 1)]


def opened(root, run_id, step):
    folder = output_base(root, NAMESPACE) / run_id
    if not transport.RUN.fullmatch(run_id) or folder.resolve() != folder:
        raise ValueError("Invalid statement unit run")
    if decode((folder / "integrity.json").read_bytes())["files"] != archive.files(folder):
        raise ValueError("Statement unit files differ from their seal")
    manifest = decode((folder / "manifest.json").read_bytes())
    if manifest["step"] != step:
        raise ValueError("The run is another step")
    return folder, manifest


def close(folder, step, **facts):
    dump(folder / "manifest.json", {"step": step, "code_sha256": file_sha(Path(__file__)),
                                    "status": cc.STATUS, **facts})  # fmt: skip
    archive.seal(folder)


def sheet(root, fixed_runs):
    root = root.resolve()
    results, seals = sides(root, fixed_runs)
    items = sheet_items(results)
    samples = {f"{m}:{s}": sum(k[:2] == (m, s) for k in results) for m in PROFILES for s in SIDES}
    out = transport.new_folder(root, NAMESPACE)
    (out / "sheet.csv").write_bytes(cl.sheet_csv(items))
    dump(out / "key.json", {i["item_id"]: {k: i[k] for k in ("sample_id", "ticker", "english", "uses")} for i in items})  # fmt: skip
    dump(out / "samples.json", samples)
    close(out, "sheet", runs=dict(sorted(seals.items())), fixed_runs=list(fixed_runs))
    return out, {"items": len(items), "samples": samples}


def labels(root, sheet_run, first_path, second_path, third_path=None):
    root = root.resolve()
    folder, _ = opened(root, sheet_run, "sheet")
    key, allowed = decode((folder / "key.json").read_bytes()), cl.load(root)[0].labels
    files = {"first": Path(first_path).read_bytes(), "second": Path(second_path).read_bytes()}
    first, second = (cl.read_labels(files[n], key, allowed) for n in ("first", "second"))
    third = {}
    if third_path is not None:
        files["third"] = Path(third_path).read_bytes()
        third = cl.read_labels(files["third"], [k for k in key if first[k] != second[k]], allowed)
    final = rp.combine(first, second, third)
    out = transport.new_folder(root, NAMESPACE)
    for name, content in files.items():
        (out / f"{name}.csv").write_bytes(content)
    dump(out / "labels.json", dict(sorted(final.items())))
    result = {"label_counts": dict(sorted(Counter(final.values()).items())),
              "third_labels": len(third), "agreement": rp.agreement(first, second)}  # fmt: skip
    dump(out / "result.json", result)
    close(out, "labels", sheet_run=sheet_run, sheet_seal_sha256=file_sha(folder / "integrity.json"))
    return out, result


def share(rows, side):
    own = [r["unsupported"] for r in rows if r["side"] == side]
    return sum(own) / len(own) if own else None


def difference(rows):
    fixed, base = (share(rows, s) for s in SIDES)
    return None if fixed is None or base is None else fixed - base


def verdict(interval, supported):
    """``supported``: number of supported claims per side; fewer of them means the lines went unused."""
    if interval["high"] is not None and interval["high"] < 0:
        return "useful" if supported["fixed"] >= supported["base"] else "better_but_used_less"
    if interval["low"] is not None and interval["low"] > 0:
        return "harmful"
    return "inconclusive"


def analyse(rows, *, resamples=2000, seed=20261127):
    """rows: one per use of a claim: sample_id, month, ticker, model, side, kind, english, unsupported."""
    boot = {"resamples": resamples, "seed": seed}

    def count(**where):
        own = [r for r in rows if all(r[k] == v for k, v in where.items())]
        return {"claims": len(own), "unsupported": sum(r["unsupported"] for r in own),
                "contradicted": sum(r["label"] == "contradicted" for r in own),
                "english_thousands": sum(r["english"] for r in own),
                "distinct_texts": len({r["claim"] for r in own})}  # fmt: skip

    total = {s: count(side=s) for s in SIDES}
    supported = {s: total[s]["claims"] - total[s]["unsupported"] for s in SIDES}
    primary = fe.bootstrap(rows, difference, **boot)
    return {
        "counts": {**total, **{f"{m}:{k}:{s}": count(model=m, kind=k, side=s)
                               for m in PROFILES for k in KINDS for s in SIDES}},
        "supported_claims": supported,
        "fixed_minus_base": primary,
        "conclusion": verdict(primary, supported),
        "fixed_minus_base_by_company": fe.bootstrap([{**r, "month": r["ticker"]} for r in rows], difference, **boot),
        "fixed_minus_base_per_model": {m: fe.bootstrap([r for r in rows if r["model"] == m], difference, **boot)
                                       for m in PROFILES},
    }  # fmt: skip


def directions(results):
    """What HAF answered on each side; description only, never a reason to adopt the change."""
    out = {}
    for model in PROFILES:
        given = {s: {k[2]: r["arms"][ARM]["direction"] for k, (_, r) in results.items() if k[:2] == (model, s)}
                 for s in SIDES}  # fmt: skip
        out[model] = {**{s: dict(sorted(Counter(given[s].values()).items())) for s in SIDES},
                      "changed": sum(given["fixed"][k] != v for k, v in given["base"].items())}  # fmt: skip
    return out


def runtime(root, base_runs):
    """Main model, frozen lines: the registered Ollama version against the stored runs' version."""
    same, changed, asked, matched = Counter(), 0, 0, 0
    for run_id in base_runs:
        folder, _ = fe.sealed_run(root, run_id)
        made = variant(folder)
        if made["variant"] != VARIANT:
            continue
        source, _ = fe.sealed_run(root, made["source_run"])
        stored = load_results(source)
        for sample_id, result in load_results(folder).items():
            pair = result["arms"][ARM]["direction"], stored[sample_id]["arms"][ARM]["direction"]
            same["samples"] += 1
            changed += pair[0] != pair[1]
        for call in sorted((folder / "calls").iterdir()):
            other = source / "calls" / call.name / "result.json"
            asked += 1
            if other.exists():
                matched += 1
                same["identical_answers"] += (
                    decode((call / "result.json").read_bytes())["output"]
                    == decode(other.read_bytes())["output"]
                )
    return {"samples": same["samples"], "directions_changed": changed, "calls": asked,
            "same_request_in_stored_run": matched, "identical_answers": same["identical_answers"]}  # fmt: skip


def evaluate(root, labels_run):
    root = root.resolve()
    label_folder, manifest = opened(root, labels_run, "labels")
    sheet_folder, made = opened(root, manifest["sheet_run"], "sheet")
    if file_sha(sheet_folder / "integrity.json") != manifest["sheet_seal_sha256"]:
        raise ValueError("The labels belong to another sheet")
    given = decode((label_folder / "labels.json").read_bytes())
    key = decode((sheet_folder / "key.json").read_bytes())
    claims = {i["item_id"]: i["claim"] for i in cc.sheet_items(sheet_folder)}
    months = {s["sample_id"]: s["month"] for s in cl.panel_samples(root, cl.load(root)[0])}
    rows = [
        {"item_id": name, "sample_id": e["sample_id"], "month": months[e["sample_id"]],
         "ticker": e["ticker"], "claim": claims[name], "model": model, "side": side, "kind": kind,
         "english": e["english"], "label": given[name], "unsupported": given[name] in cc.UNSUPPORTED}
        for name, e in key.items() if given[name] != "not_factual"
        for model, side, kind in e["uses"]
    ]  # fmt: skip
    results, _ = sides(root, made["fixed_runs"])
    result = {"label_source": "AI labels by Claude agents, not human labels", "labels_run": labels_run,
              "labelling": decode((label_folder / "result.json").read_bytes()), **analyse(rows),
              "samples": decode((sheet_folder / "samples.json").read_bytes()),
              "directions": directions(results),
              "runtime_main": runtime(root, [r for r in made["runs"] if r not in made["fixed_runs"]])}  # fmt: skip
    out = transport.new_folder(root, NAMESPACE)
    dump(out / "evaluation.json", result)
    dump(out / "rows.json", rows)
    close(out, "evaluation", labels_run=labels_run,
          labels_seal_sha256=file_sha(label_folder / "integrity.json"))  # fmt: skip
    return out, result


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--root", type=Path, default=Path("."))
    cli.add_argument("--ollama-url", default="http://127.0.0.1:11435")
    step = cli.add_mutually_exclusive_group(required=True)
    step.add_argument("--build", metavar="SOURCE_RUN")
    step.add_argument("--replay", metavar="RUN")
    step.add_argument("--sheet", metavar="RUNS", help="comma-separated runs of the fixed side")
    step.add_argument("--labels", metavar="SHEET_RUN")
    step.add_argument("--evaluate", metavar="LABELS_RUN")
    cli.add_argument("--side", choices=SIDES, help="for --build")
    for name in ("--first", "--second", "--third"):
        cli.add_argument(name, type=Path)
    args = cli.parse_args()
    if args.build:
        if args.side is None:
            cli.error("--build needs --side")
        folder, result = build(args.root, args.build, args.side, args.ollama_url)
    elif args.replay:
        folder, result = args.replay, replay(args.root, args.replay)
    elif args.sheet:
        folder, result = sheet(args.root, [r for r in args.sheet.split(",") if r])
    elif args.labels:
        if args.first is None or args.second is None:
            cli.error("--labels needs --first and --second")
        folder, result = labels(args.root, args.labels, args.first, args.second, args.third)
    else:
        folder, result = evaluate(args.root, args.evaluate)
    print(json.dumps({"path": str(folder), **result}, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
