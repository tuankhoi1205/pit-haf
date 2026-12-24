"""Exploratory fix of the price line that HAF reads, measured on validation only.

The technical specialist is asked to compare trend and volatility with VNINDEX, but the frozen
price line gives one unnamed VNINDEX number, its 20-session return. Labelling the claims of doc 72
showed that number read as VNINDEX's volatility. The fixed line keeps the ticker's part and gives
VNINDEX the same four named statistics, from the same bars up to the decision session.

Everything else is the Instruct variant: model, settings, prompts, retrieval and server version.
A request that the fix does not change (fundamental and news specialists) reuses the stored
response of the Instruct run, so the two sides differ only where the price line reaches.

Steps, each a sealed run: ``--build`` one month, ``--replay``, ``--sheet`` the blind claims of both
sides, ``--labels`` two independent labellings and a third where they differ, ``--evaluate``.
The test split is refused: this variant has no test run.
"""

import argparse
import json
import random
import re
import shutil
import tempfile
from contextlib import contextmanager
from pathlib import Path

from pit_haf.data.hub import file_sha
from pit_haf.research import final_claim_check as cc
from pit_haf.research import final_claim_labels as cl
from pit_haf.research import final_claim_replication as rp
from pit_haf.research import final_evaluation as fe
from pit_haf.research import final_evidence as ev
from pit_haf.research import final_market as transport
from pit_haf.research import final_pipeline as fp
from pit_haf.research import final_pipeline_instruct as ins
from pit_haf.research import final_pipeline_thinking as th
from pit_haf.research import final_prompts as prompts
from pit_haf.research import structured_coverage as archive
from pit_haf.research.calendar_audit import output_base

PROFILE = "configs/final_price_line_v1_0.json"
NAMESPACE = "final-price-line"
ARM = "HAF_pit_hierarchical"
INDEX = "VNINDEX"
SIDES = ("fixed", "base")
KINDS = ("specialist", "final")
SEED = 20261224
SERVER_VERSION = "0.40.24"
VARIANT = "price-line-v1"
decode = transport.decode
dump = transport.dump
frozen_summary, frozen_item = ev.price_summary, fp.technical_item


def price_summary(bars, ticker, index_code, decision_session):
    """The frozen summary plus the index's own 5/60-session returns and 20-session volatility."""
    summary = frozen_summary(bars, ticker, index_code, decision_session)
    if not summary["available"]:
        return summary
    index = {index_code: [{**r, "adjusted_close": r["close"]} for r in bars[index_code]]}
    own = frozen_summary(index, index_code, index_code, decision_session)
    names = {"vnindex_return_5": "return_5", "vnindex_return_60": "return_60",
             "vnindex_volatility_20": "volatility_20"}  # fmt: skip
    return {**summary, **{k: own.get(v) for k, v in names.items()}}


def technical_item(summary):
    items = frozen_item(summary)
    if not items:
        return items

    def pct(x):
        return "không đủ dữ liệu" if x is None else f"{x * 100:.2f}%"

    stock, tail = items[0]["text"].rsplit(f"; {INDEX} 20 phiên ", 1)
    if tail != pct(summary["vnindex_return_20"]):
        raise ValueError("The frozen price line has another form")
    text = (
        f"{stock}; {INDEX}: lợi suất 5 phiên {pct(summary['vnindex_return_5'])}, 20 phiên {tail}, "
        f"60 phiên {pct(summary['vnindex_return_60'])}, độ lệch chuẩn lợi suất ngày 20 phiên "
        f"{pct(summary['vnindex_volatility_20'])}"
    )
    return [{**items[0], "text": text}]


@contextmanager
def active():
    """The fixed price line inside the pipeline for the duration of the block."""
    if fp.technical_item is not frozen_item or ev.price_summary is not frozen_summary:
        raise ValueError("The price line is already replaced")
    fp.technical_item, ev.price_summary = technical_item, price_summary
    try:
        yield
    finally:
        fp.technical_item, ev.price_summary = frozen_item, frozen_summary


class ReusingCaller(fp.Caller):
    """Copies the base run's stored call when the request bytes are identical; else asks the model."""

    def __init__(self, plan, folder, adapter, base):
        super().__init__(plan, folder, adapter)
        self.base, self.reused = base, []

    def __call__(self, messages, schema):
        key = self.key(messages, schema)
        stored = self.base / "calls" / key
        if key not in self.results and (stored / "result.json").exists():
            shutil.copytree(stored, self.folder / "calls" / key)
            self.results[key] = decode((stored / "result.json").read_bytes())
            self.reused.append(key)
            return key, self.results[key], False
        return super().__call__(messages, schema)


def load_plan(root):
    """The Instruct config with HAF alone; nothing else may differ."""
    raw = (root / PROFILE).read_bytes()
    plan = ins.Plan.model_validate_json(raw)
    base = ins.Plan.model_validate_json((root / ins.PROFILE).read_bytes())
    skip = {"arms", "test_split"}
    if plan.arms != [ARM] or plan.model_dump(exclude=skip) != base.model_dump(exclude=skip):
        raise ValueError("The config may differ from the Instruct config only in its arm list")
    return raw, plan


def base_run(root, run_id):
    """A sealed Instruct run on the registered server version."""
    folder, seal = fe.sealed_run(root, run_id)
    if (folder / "plan.json").read_bytes() != (root / ins.PROFILE).read_bytes():
        raise ValueError("The base run is not an Instruct run: " + run_id)
    if th.run_version(root, run_id) != SERVER_VERSION:
        raise ValueError("The base run used another Ollama version: " + run_id)
    return folder, seal, decode((folder / "manifest.json").read_bytes())["selection"]


def build(root, base_id, base_url, adapter=None):
    """HAF with the fixed line on the samples of one Instruct run."""
    root = root.resolve()
    raw, plan = load_plan(root)
    base, seal, selection = base_run(root, base_id)
    if selection["split"] == "test":
        raise ValueError("This variant has no test run")
    test_fixture = adapter is not None
    with active():
        fp.runnable(plan)
        inputs = fp.Inputs(root, plan)
        adapter = adapter or ins.model_adapter(plan, base_url)
        folder = transport.new_folder(root, fp.NAMESPACE)
        (folder / "plan.json").write_bytes(raw)
        seen = adapter.inspect(folder / "model")
        if (seen["digest"].removeprefix("sha256:"), seen["server_version"]) != (
            plan.model.digest, SERVER_VERSION):  # fmt: skip
            raise ValueError("The local server has another model or version than the base run")
        samples = [s for s in fp.select(inputs, selection["split"], selection["months"])
                   if s["sample_id"] in set(selection["sample_ids"])]  # fmt: skip
        if [s["sample_id"] for s in samples] != selection["sample_ids"]:
            raise ValueError("The base run's samples differ from the panel's")
        caller = ReusingCaller(plan, folder, adapter, base)
        summary = fp.execute(folder, plan, inputs, caller, samples, plan.arms)
        dump(folder / "summary.json", summary)
        for name, path in fp.code_paths().items():
            (folder / name).parent.mkdir(exist_ok=True)
            (folder / name).write_bytes(path.read_bytes())
        (folder / "code" / Path(__file__).name).write_bytes(Path(__file__).read_bytes())
        (folder / "prompts.json").write_bytes(
            (json.dumps(prompts.texts(), ensure_ascii=False, indent=2) + "\n").encode()
        )
        dump(folder / "variant.json", {"variant": VARIANT, "runner_sha256": file_sha(Path(__file__)),
                                       "base_run": base_id, "base_seal_sha256": seal,
                                       "calls_reused_from_base": sorted(caller.reused)})  # fmt: skip
        dump(folder / "manifest.json", fp.manifest_for(raw, plan, {**selection, "arms": plan.arms}, test_fixture))  # fmt: skip
    archive.seal(folder)
    return folder, {**summary, "calls_reused_from_base": len(caller.reused)}


def replay(root, run_id):
    """Every sample again from the run's stored responses, without the model."""
    root = root.resolve()
    folder, _ = fe.sealed_run(root, run_id)
    raw, plan = load_plan(root)
    if (folder / "plan.json").read_bytes() != raw:
        raise ValueError("The run used another config")
    selection = decode((folder / "manifest.json").read_bytes())["selection"]
    with active():
        inputs = fp.Inputs(root, plan)
        samples = [s for s in fp.select(inputs, selection["split"], selection["months"])
                   if s["sample_id"] in set(selection["sample_ids"])]  # fmt: skip
        with tempfile.TemporaryDirectory() as scratch:
            scratch = Path(scratch)
            caller = fp.Caller(plan, scratch, replay_from=folder)
            summary = fp.execute(scratch, plan, inputs, caller, samples, plan.arms)
            for path in sorted((folder / "samples").glob("*.json")):
                if (scratch / "samples" / path.name).read_bytes() != path.read_bytes():
                    raise ValueError("Recomputed sample differs: " + path.name)
    if summary != decode((folder / "summary.json").read_bytes()):
        raise ValueError("Recomputed run summary differs")
    return summary


def price_claims(folder, result):
    """(kind, claim, cited evidence) of the technical specialist and of final claims citing [T]."""
    found = []
    for call in result["calls"]:
        if call["arm"] != ARM or call["schema"] != "Findings":
            continue
        stored = folder / "calls" / call["key"]
        text = decode((stored / "attempt-01/request.json").read_bytes())["messages"][-1]["content"]
        lines = cl.evidence_lines(text)
        output = decode((stored / "result.json").read_bytes())["output"]
        if set(lines) == {"T"} and output:
            found += [("specialist", c["text"], f"[T] {lines['T']}") for c in output["claims"]]
    lines = cl.evidence_lines(cl.decision_request(folder, result, ARM))
    for claim in result["arms"][ARM].get("claims", []):
        if "T" in claim["evidence"]:
            cited = [f"[{c}] {lines.get(c, '(ID không có trong bằng chứng)')}" for c in dict.fromkeys(claim["evidence"])]  # fmt: skip
            found.append(("final", claim["text"], "\n".join(cited)))
    return found


def sides(root, fixed_runs):
    """Results of both sides on the same samples, with the folders and seals they came from."""
    results, seals = {s: {} for s in SIDES}, {}
    for run_id in fixed_runs:
        folder, seals[run_id] = fe.sealed_run(root, run_id)
        variant = decode((folder / "variant.json").read_bytes())
        if variant["variant"] != VARIANT:
            raise ValueError("Not a run of this variant: " + run_id)
        base, seal, _ = base_run(root, variant["base_run"])
        if seal != variant["base_seal_sha256"]:
            raise ValueError("The base run changed: " + variant["base_run"])
        seals[variant["base_run"]] = seal
        for side, where in (("fixed", folder), ("base", base)):
            for path in sorted((where / "samples").glob("*.json")):
                result = decode(path.read_bytes())
                if result["sample_id"] in results[side]:
                    raise ValueError("A sample appears twice: " + result["sample_id"])
                results[side][result["sample_id"]] = (where, result)
    if set(results["fixed"]) != set(results["base"]):
        raise ValueError("The two sides cover other samples")
    return results, seals


def sheet_items(results):
    """One blind item per (sample, claim, evidence); ``uses`` says where it was said."""
    merged = {}
    for side in SIDES:
        for sample_id, (folder, result) in results[side].items():
            for kind, claim, cited in price_claims(folder, result):
                item = merged.setdefault((sample_id, claim, cited), {
                    "sample_id": sample_id, "ticker": result["ticker"],
                    "decision_at": result["decision_at"], "claim": claim, "cited_evidence": cited,
                    "uses": []})  # fmt: skip
                item["uses"].append([side, kind])
    items = [merged[k] for k in sorted(merged)]
    random.Random(SEED).shuffle(items)
    return [{**i, "item_id": f"P{n:03d}"} for n, i in enumerate(items, 1)]


def opened(root, run_id, step):
    folder = output_base(root, NAMESPACE) / run_id
    if not transport.RUN.fullmatch(run_id) or folder.resolve() != folder:
        raise ValueError("Invalid price line run")
    if decode((folder / "integrity.json").read_bytes())["files"] != archive.files(folder):
        raise ValueError("Price line files differ from their seal")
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
    out = transport.new_folder(root, NAMESPACE)
    (out / "sheet.csv").write_bytes(cl.sheet_csv(items))
    dump(out / "key.json", {i["item_id"]: {"sample_id": i["sample_id"], "uses": i["uses"]} for i in items})  # fmt: skip
    close(out, "sheet", runs=dict(sorted(seals.items())), fixed_runs=list(fixed_runs))
    return out, {"items": len(items)}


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
    result = {"label_counts": dict(sorted(cl._count(final.values()).items())),
              "third_labels": len(third), "agreement": rp.agreement(first, second)}  # fmt: skip
    dump(out / "result.json", result)
    close(out, "labels", sheet_run=sheet_run, sheet_seal_sha256=file_sha(folder / "integrity.json"))
    return out, result


def share(rows, side, kind):
    own = [r["unsupported"] for r in rows if (r["side"], r["kind"]) == (side, kind)]
    return sum(own) / len(own) if own else None


def difference(kind):
    def statistic(rows):
        fixed, base = (share(rows, s, kind) for s in SIDES)
        return None if fixed is None or base is None else fixed - base

    return statistic


def compares_volatility(text):
    return bool(re.search(r"độ lệch chuẩn|biến động", text, re.IGNORECASE)) and INDEX in text


def verdict(interval):
    if interval["high"] is not None and interval["high"] < 0:
        return "fewer_unsupported"
    if interval["low"] is not None and interval["low"] > 0:
        return "more_unsupported"
    return "inconclusive"


def analyse(rows, *, resamples=2000, seed=20261127):
    """rows: one per use of a claim, with sample_id, month, side, kind, volatility, unsupported."""
    boot = {"resamples": resamples, "seed": seed}
    counts = {}
    for kind in KINDS:
        for side in SIDES:
            own = [r for r in rows if (r["side"], r["kind"]) == (side, kind)]
            vol = [r for r in own if r["volatility"]]
            counts[f"{kind}:{side}"] = {
                "claims": len(own), "unsupported": sum(r["unsupported"] for r in own),
                "volatility_vs_index": len(vol),
                "volatility_vs_index_unsupported": sum(r["unsupported"] for r in vol)}  # fmt: skip
    primary = fe.bootstrap(rows, difference("specialist"), **boot)
    by_sample = [{**r, "month": r["sample_id"]} for r in rows]
    return {
        "counts": counts,
        "specialist_fixed_minus_base": primary,
        "conclusion": verdict(primary),
        "specialist_fixed_minus_base_by_sample": fe.bootstrap(by_sample, difference("specialist"), **boot),
        "final_fixed_minus_base": fe.bootstrap(rows, difference("final"), **boot),
    }  # fmt: skip


def directions(root, fixed_runs, base_runs):
    """HAF's classification on each side; description only, never a reason to adopt the fix."""
    out = {}
    for side, runs in (("fixed", fixed_runs), ("base", base_runs)):
        rows, _ = fe.joined_rows(root, runs)
        given = [r["arms"][ARM]["direction"] for r in rows]
        out[side] = {**fe.arm_metrics(rows, ARM), "directions": dict(sorted(cl._count(given).items()))}  # fmt: skip
    return out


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
        {"item_id": name, "sample_id": entry["sample_id"], "month": months[entry["sample_id"]],
         "side": side, "kind": kind, "volatility": compares_volatility(claims[name]),
         "label": given[name], "unsupported": given[name] in cc.UNSUPPORTED}
        for name, entry in key.items() if given[name] != "not_factual"
        for side, kind in entry["uses"]
    ]  # fmt: skip
    base_runs = [r for r in made["runs"] if r not in made["fixed_runs"]]
    result = {"label_source": "AI labels by Claude agents, not human labels", "labels_run": labels_run,
              "labelling": decode((label_folder / "result.json").read_bytes()), **analyse(rows),
              "directions": directions(root, made["fixed_runs"], base_runs)}  # fmt: skip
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
    step.add_argument("--build", metavar="INSTRUCT_RUN")
    step.add_argument("--replay", metavar="RUN")
    step.add_argument("--sheet", metavar="RUNS", help="comma-separated runs of this variant")
    step.add_argument("--labels", metavar="SHEET_RUN")
    step.add_argument("--evaluate", metavar="LABELS_RUN")
    for name in ("--first", "--second", "--third"):
        cli.add_argument(name, type=Path)
    args = cli.parse_args()
    if args.build:
        folder, result = build(args.root, args.build, args.ollama_url)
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
