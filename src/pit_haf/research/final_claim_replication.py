"""Replication of the claim support check of doc 71 on new claims.

The first result came from the same 98 claims that suggested the idea. Here the prompt it chose is
kept word for word and measured once on new claims. The order is enforced:

- ``--sheet``: a blind sheet of the HAF and A5 claims of every test sample the first sheet did not
  use, without claims whose text or evidence passage the first sheet already held.
- ``--labels <sheet run>``: two independent blind labellings, and a third one of the items they
  disagree on. The labels are sealed before the model reads anything.
- ``--read <labels run>``: the frozen prompt reads every item once. It never sees a label.
- ``--evaluate <read run>``: the analysis of doc 71, unchanged, on the new claims.

The labellers are Claude agents: AI labels, not human labels. Exploratory, never a registered
endpoint.
"""

import argparse
import hashlib
import json
from pathlib import Path
from typing import Literal

from pit_haf.backtest.contracts import Contract
from pit_haf.data.hub import file_sha
from pit_haf.research import final_claim_check as cc
from pit_haf.research import final_claim_labels as cl
from pit_haf.research import final_market as transport
from pit_haf.research import final_pipeline as fp
from pit_haf.research import structured_coverage as archive
from pit_haf.research.calendar_audit import output_base

PROFILE = "configs/final_claim_replication_v1_0.json"
NAMESPACE = "final-claim-replications"
STEP = "replication"
decode = transport.decode
dump = transport.dump


class Plan(Contract):
    protocol: Literal["final_claim_replication_v1.0"]
    check_config: str
    check_config_sha256: str
    prompt: Literal["direct", "parts"]
    prompt_sha256: str
    first_sheet: fp.Pin
    first_evaluation: fp.Pin
    label_source: str
    model: cc.CheckModel
    seed: int
    statistics: cc.Statistics


def load(root, raw=None):
    raw = raw if raw is not None else (root / PROFILE).read_bytes()
    plan = Plan.model_validate_json(raw)
    if file_sha(root / plan.check_config) != plan.check_config_sha256:
        raise ValueError("The first check's config differs")
    first = cc.load(root)[0]
    if cc.prompt_sha() != plan.prompt_sha256 or first.model != plan.model:
        raise ValueError("The replication must keep the first check's prompt and model")
    return plan, raw


def other_samples(panel_samples, used):
    """Every test sample with a label that the first sheet did not use."""
    return sorted(
        s["sample_id"]
        for s in panel_samples
        if s["split"] == "test"
        and s["label_status"] == "available"
        and s["sample_id"] not in set(used)
    )


def passages(item):
    lines = cl.evidence_lines("BẰNG CHỨNG:\n" + item["cited_evidence"]).values()
    return {(item["ticker"], line) for line in lines}


def fresh(items, first_items):
    """Items whose claim and passages the first sheet never held, each repeated claim once.

    Monthly samples of a company retrieve many of the same passages, so another sample is not
    enough to make a claim new.
    """
    claims = {(i["ticker"], i["claim"]) for i in first_items}
    known = set().union(*(passages(i) for i in first_items))
    kept, seen, repeated = [], 0, 0
    for item in items:
        name = (item["ticker"], item["claim"])
        if name in claims:
            repeated += 1
        elif passages(item) & known:
            seen += 1
        else:
            kept.append(item)
            claims.add(name)
    return kept, {"claims_repeated": repeated, "passages_seen": seen}


def opened(root, run_id, step):
    folder = output_base(root, NAMESPACE) / run_id
    if not transport.RUN.fullmatch(run_id) or folder.resolve() != folder:
        raise ValueError("Invalid replication run")
    if decode((folder / "integrity.json").read_bytes())["files"] != archive.files(folder):
        raise ValueError("Replication files differ from their seal")
    manifest = decode((folder / "manifest.json").read_bytes())
    if manifest["step"] != step:
        raise ValueError("The run is another step")
    return folder, manifest


def close(folder, step, raw, **facts):
    (folder / "plan.json").write_bytes(raw)
    dump(folder / "manifest.json", {"step": step, "plan_sha256": hashlib.sha256(raw).hexdigest(),
                                    "code_sha256": file_sha(Path(__file__)), "status": cc.STATUS,
                                    **facts})  # fmt: skip
    archive.seal(folder)


def sheet(root):
    root = root.resolve()
    plan, raw = load(root)
    first_plan, _ = cl.load(root)
    first = cc.pinned(root, plan.first_sheet)
    runs = decode((first / "manifest.json").read_bytes())["runs"]
    samples = other_samples(cl.panel_samples(root, first_plan), first_plan.sample_ids)
    own = first_plan.model_copy(update={"sample_ids": samples, "seed": plan.seed})
    results, folders, seals = cl.run_results(root, own, list(runs))
    if seals != runs:
        raise ValueError("A test run has another seal than when the first sheet was made")
    found = cl.items_for(results, own, folders)
    kept, dropped = fresh(found, cc.sheet_items(first))
    items = [{**i, "item_id": f"N{n:03d}"} for n, i in enumerate(kept, 1)]
    out = transport.new_folder(root, NAMESPACE)
    (out / "sheet.csv").write_bytes(cl.sheet_csv(items))
    key = {i["item_id"]: {"sample_id": i["sample_id"], "arms": i["arms"]} for i in items}
    dump(out / "key.json", key)
    counts = {"samples": len(samples), "claims": len(found), **dropped, "items": len(items),
              "samples_with_items": len({i["sample_id"] for i in items})}  # fmt: skip
    close(out, "sheet", raw, runs=runs, counts=counts)
    return out, counts


def combine(first, second, third):
    """The shared label; where the two differ, the label of the third agent."""
    disputed = {k for k in first if first[k] != second[k]}
    if set(third) != disputed:
        raise ValueError("A third label is needed for exactly: " + ", ".join(sorted(disputed)))
    return {k: third.get(k, v) for k, v in first.items()}


def agreement(first, second):
    """Raw agreement on the four labels, and on 'lacks support' with Cohen's kappa."""
    n = len(first)
    pairs = [(first[k] in cc.UNSUPPORTED, second[k] in cc.UNSUPPORTED) for k in first]
    same = sum(a == b for a, b in pairs) / n
    a, b = (sum(p[i] for p in pairs) / n for i in (0, 1))
    chance = a * b + (1 - a) * (1 - b)
    return {
        "items": n,
        "four_labels": sum(first[k] == second[k] for k in first) / n,
        "lacks_support": same,
        "lacks_support_kappa": (same - chance) / (1 - chance) if chance < 1 else None,
    }


def labels(root, sheet_run, first_path, second_path, third_path=None):
    root = root.resolve()
    _, raw = load(root)
    folder, _ = opened(root, sheet_run, "sheet")
    key = decode((folder / "key.json").read_bytes())
    allowed = cl.load(root)[0].labels
    files = {"first": Path(first_path).read_bytes(), "second": Path(second_path).read_bytes()}
    first, second = (cl.read_labels(files[n], key, allowed) for n in ("first", "second"))
    third = {}
    if third_path is not None:
        files["third"] = Path(third_path).read_bytes()
        disputed = [k for k in key if first[k] != second[k]]
        third = cl.read_labels(files["third"], disputed, allowed)
    final = combine(first, second, third)
    out = transport.new_folder(root, NAMESPACE)
    for name, content in files.items():
        (out / f"{name}.csv").write_bytes(content)
    dump(out / "labels.json", dict(sorted(final.items())))
    result = {"label_counts": dict(sorted(cl._count(final.values()).items())),
              "third_labels": len(third), "agreement": agreement(first, second)}  # fmt: skip
    dump(out / "result.json", result)
    close(out, "labels", raw, sheet_run=sheet_run,
          sheet_seal_sha256=file_sha(folder / "integrity.json"))  # fmt: skip
    return out, result


def labelled_sheet(root, labels_run):
    folder, manifest = opened(root, labels_run, "labels")
    sheet_folder, _ = opened(root, manifest["sheet_run"], "sheet")
    if file_sha(sheet_folder / "integrity.json") != manifest["sheet_seal_sha256"]:
        raise ValueError("The labels belong to another sheet")
    return folder, sheet_folder


def read(root, labels_run, base_url, adapter=None):
    root = root.resolve()
    plan, raw = load(root)
    folder, sheet_folder = labelled_sheet(root, labels_run)
    for path in sorted(output_base(root, cc.NAMESPACE).glob("*/manifest.json")):
        if decode(path.read_bytes())["step"] == STEP:
            raise ValueError("The new claims are read once; a sealed run exists: " + path.parent.name)  # fmt: skip
    return cc.execute(root, STEP, cc.sheet_items(sheet_folder), [plan.prompt], plan, raw, base_url, adapter,
                      {"prompt": plan.prompt, "labels_run": labels_run,
                       "labels_seal_sha256": file_sha(folder / "integrity.json"),
                       "replication_code_sha256": file_sha(Path(__file__))})  # fmt: skip


def evaluate(root, read_run):
    root = root.resolve()
    plan, raw = load(root)
    folder, items, answers, made = cc.finished(root, read_run, STEP, raw)
    answers = answers[plan.prompt]
    label_folder, sheet_folder = labelled_sheet(root, made["labels_run"])
    if file_sha(label_folder / "integrity.json") != made["labels_seal_sha256"]:
        raise ValueError("The labels changed after the model read the sheet")
    earlier = decode((cc.pinned(root, plan.first_evaluation) / "evaluation.json").read_bytes())
    given = decode((label_folder / "labels.json").read_bytes())
    allowed = cl.load(root)[0].labels
    first, second = (cl.read_labels((label_folder / f"{n}.csv").read_bytes(), given, allowed)
                     for n in ("first", "second"))  # fmt: skip
    key = decode((sheet_folder / "key.json").read_bytes())
    months = {s["sample_id"]: s["month"] for s in cl.panel_samples(root, cl.load(root)[0])}
    digits = cc.digit_flags(root, sheet_folder, items)
    rows = []
    for item in items:
        name = item["item_id"]
        if given[name] == "not_factual":
            continue
        model = cc.flagged(answers[name])
        rows.append({"item_id": name, "month": months[key[name]["sample_id"]], "label": given[name],
                     "arms": key[name]["arms"], "undisputed": first[name] == second[name],
                     "verdict": answers[name] and answers[name]["verdict"],
                     "unsupported": given[name] in cc.UNSUPPORTED,
                     "flags": {"model": model, "digits": digits[name], "either": model or digits[name]}})  # fmt: skip
    boot = plan.statistics.model_dump()
    result = {
        "status": cc.STATUS,
        "label_source": plan.label_source,
        "read_run": read_run,
        "failed_calls": made["failed_calls"],
        "label_to_verdict": dict(sorted(cl._count(f"{r['label']} -> {r['verdict']}" for r in rows).items())),
        "labelling": decode((label_folder / "result.json").read_bytes()),
        **cc.analyse(rows, **boot),
        "undisputed_only": cc.analyse([r for r in rows if r["undisputed"]], **boot),
        "first_check": {k: earlier[k] for k in ("model_youden", "model_minus_digits_youden")},
    }  # fmt: skip
    out = transport.new_folder(root, NAMESPACE)
    dump(out / "evaluation.json", result)
    dump(out / "rows.json", rows)
    close(out, "evaluation", raw, read_run=read_run, read_seal_sha256=file_sha(folder / "integrity.json"))  # fmt: skip
    return out, result


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--root", type=Path, default=Path("."))
    cli.add_argument("--ollama-url", default="http://127.0.0.1:11435")
    step = cli.add_mutually_exclusive_group(required=True)
    step.add_argument("--sheet", action="store_true")
    step.add_argument("--labels", metavar="SHEET_RUN")
    step.add_argument("--read", metavar="LABELS_RUN")
    step.add_argument("--evaluate", metavar="READ_RUN")
    for name in ("--first", "--second", "--third"):
        cli.add_argument(name, type=Path)
    args = cli.parse_args()
    if args.sheet:
        folder, result = sheet(args.root)
    elif args.labels:
        if args.first is None or args.second is None:
            cli.error("--labels needs --first and --second")
        folder, result = labels(args.root, args.labels, args.first, args.second, args.third)
    elif args.read:
        folder, result = read(args.root, args.read, args.ollama_url)
    else:
        folder, result = evaluate(args.root, args.evaluate)
    print(json.dumps({"path": str(folder), **result}, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
