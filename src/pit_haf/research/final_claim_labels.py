"""Human claim labels for RQ3: a pre-registered sample, blinded sheets and scoring.

The project owner is the only rater. This module never writes a label. It draws the test
samples before any test output exists (``--draw``), exports blinded sheets from the locked test
runs (``--export``), and scores the sheets the owner filled in (``--score``).

A sheet item is one final claim of HAF or A5 with the evidence lines it cites, copied from the
request the arm's decision call actually sent. Identical claims of the two arms on a sample are
one item, so labels stay blind to the arm. A fixed share of items is drawn for re-labelling
after a break; raw agreement is reported, not inter-rater agreement.
"""

import argparse
import csv
import hashlib
import io
import json
import math
import random
import re
from collections import defaultdict
from pathlib import Path
from typing import Literal

from pit_haf.backtest.contracts import Contract
from pit_haf.data.hub import file_sha
from pit_haf.research import final_evaluation as fe
from pit_haf.research import final_market as transport
from pit_haf.research import final_pipeline as fp
from pit_haf.research import structured_coverage as archive
from pit_haf.research.calendar_audit import output_base

PROFILE = "configs/final_claim_labels_v1_0.json"
SHEETS = "final-claim-sheets"
SCORES = "final-claim-scores"
COLUMNS = ["item_id", "ticker", "decision_at", "claim", "cited_evidence", "label", "note"]
decode = transport.decode
dump = transport.dump


class Plan(Contract):
    protocol: Literal["final_claim_labels_v1.0"]
    final_protocol: str
    final_protocol_sha256: str
    market_panel: fp.Pin
    split: Literal["test"]
    arms: list[str]
    samples: int
    seed: int
    relabel_share: float
    labels: list[str]
    unsupported: list[str]
    rubric: str
    blinding: str
    sample_ids: list[str]


def load(root, raw=None):
    raw = raw if raw is not None else (root / PROFILE).read_bytes()
    plan = Plan.model_validate_json(raw)
    if file_sha(root / plan.final_protocol) != plan.final_protocol_sha256:
        raise ValueError("Final protocol checksum differs")
    return plan, raw


def draw(panel_samples, split, n, seed):
    """Sample IDs drawn from the schedule only: split and label availability, never the label."""
    pool = sorted(
        s["sample_id"]
        for s in panel_samples
        if s["split"] == split and s["label_status"] == "available"
    )
    return sorted(random.Random(seed).sample(pool, n))


def panel_samples(root, plan):
    return decode((fp.sealed(root, plan.market_panel) / "samples.json").read_bytes())


def evidence_lines(request_text):
    """[ID] lines of the BẰNG CHỨNG block the model received."""
    block = request_text.rsplit("BẰNG CHỨNG:\n", 1)[-1].split("\n\nTrả JSON", 1)[0]
    lines = {}
    for line in block.splitlines():
        match = re.match(r"\[([A-Z]\d*)\] (.*)", line)
        if match:
            lines[match.group(1)] = match.group(2)
    return lines


def decision_request(folder, result, arm):
    log = [c for c in result["calls"] if c["arm"] == arm and c["schema"] == "Decision"]
    if not log:
        return ""
    request = decode(
        (folder / "calls" / log[-1]["key"] / "attempt-01" / "request.json").read_bytes()
    )
    return request["messages"][-1]["content"]


def items_for(results, plan, folders):
    """Blind items: one per distinct (sample, claim text, cited IDs) over the compared arms."""
    merged = {}
    for sample_id in plan.sample_ids:
        result = results[sample_id]
        for arm in plan.arms:
            out = result["arms"][arm]
            lines = evidence_lines(decision_request(folders[sample_id], result, arm))
            for claim in out.get("claims", []):
                key = (sample_id, claim["text"], tuple(claim["evidence"]))
                if key not in merged:
                    cited = [f"[{c}] {lines.get(c, '(ID không có trong bằng chứng)')}" for c in claim["evidence"]]  # fmt: skip
                    merged[key] = {"sample_id": sample_id, "ticker": result["ticker"],
                                   "decision_at": result["decision_at"], "claim": claim["text"],
                                   "cited_evidence": "\n".join(cited) or "(không trích bằng chứng)",
                                   "arms": []}  # fmt: skip
                merged[key]["arms"].append(arm)
    items = sorted(merged.values(), key=lambda i: (i["sample_id"], i["claim"], i["cited_evidence"]))
    random.Random(plan.seed).shuffle(items)
    for n, item in enumerate(items, 1):
        item["item_id"] = f"C{n:03d}"
    return items


def sheet_csv(items):
    stream = io.StringIO(newline="")
    writer = csv.DictWriter(stream, fieldnames=COLUMNS, lineterminator="\n")
    writer.writeheader()
    for item in items:
        writer.writerow({**{k: item.get(k, "") for k in COLUMNS}, "label": "", "note": ""})
    return ("﻿" + stream.getvalue()).encode()


def run_results(root, plan, run_ids):
    """Sample results of the locked test runs: main-config test runs, each sample in one run."""
    lock = decode((root / fp.TEST_LOCK).read_bytes())
    results, folders, seals = {}, {}, {}
    for run_id in run_ids:
        folder, seal = fe.sealed_run(root, run_id)
        manifest = decode((folder / "manifest.json").read_bytes())
        if manifest["selection"]["split"] != plan.split:
            raise ValueError("Claim sheets come only from a test run")
        if (manifest["plan_sha256"], manifest["prompt_sha256"]) != (
            lock.get("config_sha256"),
            lock.get("prompt_sha256"),
        ):
            raise ValueError(
                "A run uses another config or prompt set than the test lock: " + run_id
            )
        for path in sorted((folder / "samples").glob("*.json")):
            result = decode(path.read_bytes())
            if result["sample_id"] in results:
                raise ValueError("A sample appears in two test runs: " + result["sample_id"])
            results[result["sample_id"]] = result
            folders[result["sample_id"]] = folder
        seals[run_id] = seal
    missing = sorted(set(plan.sample_ids) - set(results))
    if missing:
        raise ValueError("The runs lack registered samples: " + ", ".join(missing))
    return results, folders, seals


def export(root, run_ids):
    """Blinded sheets from the test runs; the test split is run as one sealed run per month."""
    root = root.resolve()
    plan, raw = load(root)
    if not (root / fp.TEST_LOCK).exists():
        raise ValueError("Claim sheets come only from the locked test runs")
    if draw(panel_samples(root, plan), plan.split, plan.samples, plan.seed) != plan.sample_ids:
        raise ValueError("Registered sample differs from its draw")
    results, folders, seals = run_results(root, plan, run_ids)
    items = items_for(results, plan, folders)
    chosen = random.Random(plan.seed + 1).sample(items, math.ceil(plan.relabel_share * len(items)))
    random.Random(plan.seed + 2).shuffle(chosen)
    relabel = [
        {**i, "item_id": f"R{n:03d}", "original": i["item_id"]} for n, i in enumerate(chosen, 1)
    ]
    out = transport.new_folder(root, SHEETS)
    (out / "sheet.csv").write_bytes(sheet_csv(items))
    (out / "relabel_sheet.csv").write_bytes(sheet_csv(relabel))
    key = {i["item_id"]: {"sample_id": i["sample_id"], "arms": i["arms"]} for i in items}
    dump(out / "key.json", key)
    dump(out / "relabel_key.json", {i["item_id"]: i["original"] for i in relabel})
    (out / "plan.json").write_bytes(raw)
    dump(out / "manifest.json", {"runs": dict(sorted(seals.items())), "items": len(items),
                                 "relabel_items": len(relabel), "code_sha256": file_sha(Path(__file__))})  # fmt: skip
    archive.seal(out)
    return out, {"items": len(items), "relabel_items": len(relabel)}


def read_labels(raw, expected, allowed):
    rows = list(csv.DictReader(io.StringIO(raw.decode("utf-8-sig"))))
    labels = {r["item_id"].strip(): r["label"].strip() for r in rows}
    if set(labels) != set(expected):
        raise ValueError("A label file must hold exactly the sheet's items")
    bad = sorted(k for k, v in labels.items() if v not in allowed)
    if bad:
        raise ValueError("Missing or unknown labels: " + ", ".join(bad[:10]))
    return labels


def unsupported_rate(claims, arm, unsupported):
    factual = [c for c in claims if arm in c["arms"] and c["label"] != "not_factual"]
    return sum(c["label"] in unsupported for c in factual) / len(factual) if factual else None


def score_claims(plan, key, labels, months, second=None, originals=None, *, resamples, seed):
    """Unsupported-claim rate per arm and the HAF − A5 difference over month blocks."""
    claims = [{"item_id": k, "month": months[v["sample_id"]], "arms": v["arms"], "label": labels[k]}
              for k, v in sorted(key.items())]  # fmt: skip
    left, right = plan.arms

    def difference(rows):
        a, b = (unsupported_rate(rows, arm, plan.unsupported) for arm in (left, right))
        return None if a is None or b is None else a - b

    result = {
        "protocol": plan.protocol,
        "items": len(claims),
        "label_counts": dict(sorted(_count(c["label"] for c in claims).items())),
        "unsupported_rate": {arm: unsupported_rate(claims, arm, plan.unsupported) for arm in plan.arms},
        "RQ3": fe.bootstrap(claims, difference, resamples=resamples, seed=seed),
        "relabel_raw_agreement": None,
    }  # fmt: skip
    if second is not None:
        pairs = [(labels[originals[k]], v) for k, v in sorted(second.items())]
        result["relabel_raw_agreement"] = (
            sum(a == b for a, b in pairs) / len(pairs) if pairs else None
        )
        result["relabel_items"] = len(pairs)
    return result


def score(root, sheets_run, labels_path, relabel_path=None, *, resamples=2000, seed=20261127):
    root = root.resolve()
    folder = output_base(root, SHEETS) / sheets_run
    if not transport.RUN.fullmatch(sheets_run) or folder.resolve() != folder:
        raise ValueError("Invalid claim sheet run")
    if decode((folder / "integrity.json").read_bytes())["files"] != archive.files(folder):
        raise ValueError("Claim sheet files differ from their seal")
    plan = Plan.model_validate_json((folder / "plan.json").read_bytes())
    key = decode((folder / "key.json").read_bytes())
    raw_labels = Path(labels_path).read_bytes()
    labels = read_labels(raw_labels, key, plan.labels)
    months = {s["sample_id"]: s["month"] for s in panel_samples(root, plan)}
    second, originals, raw_relabel = None, None, None
    if relabel_path is not None:
        raw_relabel = Path(relabel_path).read_bytes()
        originals = decode((folder / "relabel_key.json").read_bytes())
        second = read_labels(raw_relabel, originals, plan.labels)
    result = {"sheets_run": sheets_run, **score_claims(plan, key, labels, months, second, originals,
                                                        resamples=resamples, seed=seed)}  # fmt: skip
    out = transport.new_folder(root, SCORES)
    (out / "labels.csv").write_bytes(raw_labels)
    if raw_relabel is not None:
        (out / "relabel_labels.csv").write_bytes(raw_relabel)
    dump(out / "result.json", result)
    dump(out / "manifest.json", {"sheets_run": sheets_run, "code_sha256": file_sha(Path(__file__)),
                                 "result_sha256": hashlib.sha256(json.dumps(result, sort_keys=True).encode()).hexdigest()})  # fmt: skip
    archive.seal(out)
    return out, result


def _count(values):
    out = defaultdict(int)
    for v in values:
        out[v] += 1
    return out


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--root", type=Path, default=Path("."))
    group = cli.add_mutually_exclusive_group(required=True)
    group.add_argument("--draw", action="store_true", help="print the registered draw")
    group.add_argument("--export", metavar="TEST_RUN_IDS", help="comma-separated test run IDs")
    group.add_argument("--score", metavar="SHEETS_RUN_ID")
    cli.add_argument("--labels", type=Path)
    cli.add_argument("--relabels", type=Path)
    args = cli.parse_args()
    root = args.root.resolve()
    if args.draw:
        plan, _ = load(root)
        ids = draw(panel_samples(root, plan), plan.split, plan.samples, plan.seed)
        print(json.dumps({"sample_ids": ids, "matches_config": ids == plan.sample_ids}, indent=2))
    elif args.export:
        folder, summary = export(root, [r for r in args.export.split(",") if r])
        print(json.dumps({"path": str(folder), **summary}))
    else:
        if args.labels is None:
            cli.error("--score needs --labels")
        folder, result = score(root, args.score, args.labels, args.relabels)
        print(json.dumps({"path": str(folder), "RQ3": result["RQ3"]}, ensure_ascii=False))


if __name__ == "__main__":
    main()
