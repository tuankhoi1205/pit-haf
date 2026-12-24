"""Exploratory correction of the pipeline's digit check, computed from stored runs only.

The frozen check looks for a claim's numbers in the text of the cited passages. It leaves out the
header the model also read (document kind, year and page; date a news item became available), so a
claim that names the report's year is flagged. The corrected check looks in the whole cited line as
the model received it. The frozen flags, and every result that uses them, stay as they are.

``--runs`` compares the two on every arm of sealed runs; ``--sheets`` compares them with the AI
labels of docs 71 and 72. No model is called.
"""

import argparse
import json
import re
from pathlib import Path

from pit_haf.data.hub import file_sha
from pit_haf.research import final_claim_check as cc
from pit_haf.research import final_claim_labels as cl
from pit_haf.research import final_claim_replication as rp
from pit_haf.research import final_evaluation as fe
from pit_haf.research import final_market as transport
from pit_haf.research import structured_coverage as archive

NAMESPACE = "final-number-checks"
decode = transport.decode
dump = transport.dump


def missing(claim, cited_lines):
    """Numbers of three digits or more that the cited lines, headers included, do not hold."""
    digits = re.sub(r"\D", "", " ".join(cited_lines))
    numbers = re.findall(r"\d[\d.,]*\d|\d", claim)
    plain = [(n, re.sub(r"\D", "", n)) for n in numbers]
    return [n for n, d in plain if len(d) >= 3 and d not in digits]


def arm_flags(folder, result, arm):
    """(frozen flag, corrected flag) of every final claim of one arm on one sample."""
    lines = cl.evidence_lines(cl.decision_request(folder, result, arm))
    return [
        (bool(c["numbers_not_in_cited_evidence"]),
         bool(missing(c["text"], [lines[e] for e in c["evidence"] if e in lines])))
        for c in result["arms"][arm].get("claims", [])
    ]  # fmt: skip


def run_rates(root, run_ids):
    flags, seals = {}, {}
    for run_id in run_ids:
        folder, seals[run_id] = fe.sealed_run(root, run_id)
        for path in sorted((folder / "samples").glob("*.json")):
            result = decode(path.read_bytes())
            for arm, out in result["arms"].items():
                if "claims" in out:
                    flags.setdefault(arm, []).extend(arm_flags(folder, result, arm))
    table = {
        arm: {"claims": len(f), "frozen_flagged": sum(a for a, _ in f), "corrected_flagged": sum(b for _, b in f),
              "newly_flagged": sum(b and not a for a, b in f)}
        for arm, f in sorted(flags.items())
    }  # fmt: skip
    return table, seals


def sheet_table(items, rows):
    """Both checks against the labels of one sheet; ``rows`` carry the frozen flag as ``digits``."""
    cited = {i["item_id"]: (i["claim"], i["cited_evidence"].splitlines()) for i in items}
    own = [{**r, "flags": {"frozen": r["flags"]["digits"], "model": r["flags"]["model"],
                           "corrected": bool(missing(*cited[r["item_id"]]))}} for r in rows]  # fmt: skip
    return {n: cc.detection(own, n) for n in ("frozen", "corrected", "model")}


def sheets(root, first_evaluation, second_evaluation):
    """The RQ3 sheet (doc 71) and the replication sheet (doc 72)."""
    plan, _ = rp.load(root)
    if first_evaluation != plan.first_evaluation.run:
        raise ValueError("Not the evaluation pinned by the replication")
    first = cc.pinned(root, plan.first_evaluation)
    second, manifest = rp.opened(root, second_evaluation, "evaluation")
    made = cc.finished(root, manifest["read_run"], rp.STEP, (second / "plan.json").read_bytes())
    return {
        "doc_71": sheet_table(cc.sheet_items(cc.pinned(root, plan.first_sheet)),
                              decode((first / "rows.json").read_bytes())),
        "doc_72": sheet_table(made[1], decode((second / "rows.json").read_bytes())),
    }  # fmt: skip


def record(root, name, result, **facts):
    folder = transport.new_folder(root, NAMESPACE)
    dump(folder / f"{name}.json", result)
    dump(folder / "manifest.json", {"code_sha256": file_sha(Path(__file__)), "status": cc.STATUS, **facts})  # fmt: skip
    archive.seal(folder)
    return folder


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--root", type=Path, default=Path("."))
    step = cli.add_mutually_exclusive_group(required=True)
    step.add_argument("--runs", help="comma-separated sealed runs")
    step.add_argument("--sheets", nargs=2, metavar=("DOC71_EVALUATION", "DOC72_EVALUATION"))
    args = cli.parse_args()
    root = args.root.resolve()
    if args.runs:
        result, seals = run_rates(root, [r for r in args.runs.split(",") if r])
        folder = record(root, "rates", result, runs=seals)
    else:
        result = sheets(root, *args.sheets)
        folder = record(root, "sheets", result, evaluations=args.sheets)
    print(json.dumps({"path": str(folder), **result}, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
