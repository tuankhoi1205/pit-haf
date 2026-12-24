"""Exploratory clean-up and repair of citations, computed from stored runs without any model call.

Two faults make a claim look unsupported although the model read the right line:

- the ID is written in another form (``/R2``, ``R2:5``), so the frozen check calls it invalid;
- the claim's numbers stand in another line of the evidence than the one it cites.

``clean`` reads the ID out of the string. ``repair`` adds the smallest set of other lines that hold
the claim's missing numbers, and only when exactly one such set exists; otherwise the claim keeps
its citations and its flag. A repair never removes a citation and never touches the claim's text.
Whether a repaired claim is really supported is a question of meaning, so the repaired claims are
labelled blind, with the evidence before and after.

Steps, each a sealed run: ``--sheet`` counts and the blind items, ``--labels`` two independent
labellings and a third where they differ, ``--evaluate``. The frozen flags and results stay.
"""

import argparse
import json
import random
import re
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from itertools import combinations
from pathlib import Path

from pit_haf.data.hub import file_sha
from pit_haf.research import final_claim_check as cc
from pit_haf.research import final_claim_labels as cl
from pit_haf.research import final_claim_replication as rp
from pit_haf.research import final_evaluation as fe
from pit_haf.research import final_market as transport
from pit_haf.research import final_number_check as nc
from pit_haf.research import structured_coverage as archive
from pit_haf.research.calendar_audit import output_base

NAMESPACE = "final-citation-repairs"
LABELLED_ARMS = ("HAF_pit_hierarchical", "L2_pit_single_agent")
VERSIONS = ("before", "after")
MAX_ADDED = 2
SEED = 20261225
# Share of claims without support among all new claims of doc 72 (54 of 157).
USUAL_UNSUPPORTED = 54 / 157
ID = re.compile(r"(?<![A-Za-z0-9])([RNF]\d{1,2}|T)(?![A-Za-z0-9])")
NUMBER = re.compile(r"\d[\d.,]*\d|\d")
decode = transport.decode
dump = transport.dump


def clean(evidence, lines):
    """The shown IDs named by the citation strings; a string that names none stays as written."""
    found = []
    for text in evidence:
        found += [i for i in ID.findall(text) if i in lines] or [text]
    return list(dict.fromkeys(found))


def valid(cited, lines):
    return bool(cited) and all(c in lines for c in cited)


def holds(number, line):
    """The line has a number that starts with these digits: 27.589 tỷ is in 27.589.123 triệu."""
    digits = re.sub(r"\D", "", number)
    return any(re.sub(r"\D", "", n).startswith(digits) for n in NUMBER.findall(line))


def repair(claim, cited, lines):
    """(citations, outcome) for one claim with cleaned citations."""
    missing = nc.missing(claim, [lines[c] for c in cited if c in lines])
    if not missing:
        return cited, "no_missing_number"
    others = [i for i in lines if i not in cited]
    for size in range(1, MAX_ADDED + 1):
        sets = [s for s in combinations(others, size)
                if all(any(holds(n, lines[i]) for i in s) for n in missing)]  # fmt: skip
        if len(sets) == 1:
            return [*cited, *sets[0]], "repaired"
        if sets:
            return cited, "several_lines_fit"
    return cited, "no_line_fits"


def flagged(claim, ids, lines):
    return bool(nc.missing(claim, [lines[i] for i in ids if i in lines]))


def arm_claims(folder, result, arm):
    lines = cl.evidence_lines(cl.decision_request(folder, result, arm))
    for n, claim in enumerate(result["arms"][arm].get("claims", [])):
        said, cited = claim["text"], clean(claim["evidence"], lines)
        after, outcome = repair(said, cited, lines)
        yield {
            "claim": said, "place": n, "lines": lines, "written": claim["evidence"], "before": cited,
            "after": after, "outcome": outcome, "malformed": cited != list(dict.fromkeys(claim["evidence"])),
            "valid": {"frozen": claim["citation_valid"], "cleaned": valid(cited, lines)},
            "flagged": {"frozen": bool(claim["numbers_not_in_cited_evidence"]),
                        "header_read": flagged(said, claim["evidence"], lines),
                        "cleaned": flagged(said, cited, lines), "repaired": flagged(said, after, lines)},
        }  # fmt: skip


def variant(folder):
    path = folder / "variant.json"
    return decode(path.read_bytes())["variant"] if path.exists() else "main"


def read_runs(root, run_ids):
    """Every claim of every arm with its variant, plus the seals of the runs."""
    with ThreadPoolExecutor(6) as pool:
        opened_runs = list(pool.map(lambda r: fe.sealed_run(root, r), run_ids))
    claims = []
    for folder, _ in opened_runs:
        for path in sorted((folder / "samples").glob("*.json")):
            result = decode(path.read_bytes())
            facts = {"variant": variant(folder), "sample_id": result["sample_id"],
                     "ticker": result["ticker"], "decision_at": result["decision_at"]}  # fmt: skip
            for arm, out in result["arms"].items():
                if "claims" in out:
                    claims += [{**facts, "arm": arm, **c} for c in arm_claims(folder, result, arm)]
    return claims, {r: seal for r, (_, seal) in zip(run_ids, opened_runs, strict=True)}


def table(claims):
    out = {}
    for name in sorted({(c["variant"], c["arm"]) for c in claims}):
        own = [c for c in claims if (c["variant"], c["arm"]) == name]
        out[":".join(name)] = {
            "claims": len(own),
            "malformed_ids": sum(c["malformed"] for c in own),
            "citation_valid": {k: sum(c["valid"][k] for c in own) for k in own[0]["valid"]},
            "number_flagged": {k: sum(c["flagged"][k] for c in own) for k in own[0]["flagged"]},
            "outcomes": dict(sorted(Counter(c["outcome"] for c in own).items())),
        }
    return out


def id_check(claims):
    """Does the cleaned ID name the line the claim speaks of? Only claims with malformed IDs and
    numbers of three digits or more can tell. The comparison is every other line of the block."""
    own = [c for c in claims if c["malformed"] and nc.missing(c["claim"], [])]
    named = sum(not c["flagged"]["cleaned"] for c in own)
    other = [not nc.missing(c["claim"], [line]) for c in own
             for i, line in c["lines"].items() if i not in c["before"]]  # fmt: skip
    return {"claims": len(own), "numbers_in_the_cleaned_line": named,
            "share": named / len(own) if own else None,
            "share_over_other_lines": sum(other) / len(other) if other else None}  # fmt: skip


def cited_text(ids, lines):
    return "\n".join(f"[{i}] {lines.get(i, '(ID không có trong bằng chứng)')}" for i in ids)


def sheet_items(claims):
    """Two blind items per repaired claim of the labelled arms, one with each evidence."""
    merged = {}
    for c in claims:
        if c["outcome"] != "repaired" or c["arm"] not in LABELLED_ARMS:
            continue
        for version in VERSIONS:
            text = cited_text(c[version], c["lines"])
            item = merged.setdefault((c["sample_id"], c["claim"], text), {
                **{k: c[k] for k in ("sample_id", "ticker", "decision_at", "claim")},
                "cited_evidence": text, "uses": []})  # fmt: skip
            item["uses"].append([c["variant"], c["arm"], c["place"], version])
    items = [merged[k] for k in sorted(merged)]
    random.Random(SEED).shuffle(items)
    return [{**i, "item_id": f"S{n:03d}"} for n, i in enumerate(items, 1)]


def halves(items):
    """Two parts for different labellers, so the two versions of a claim are read apart."""
    seen, parts = Counter(), ([], [])
    for item in items:
        name = (item["sample_id"], item["claim"])
        parts[(seen[name] + sum(map(ord, item["claim"]))) % 2].append(item["item_id"])
        seen[name] += 1
    return [sorted(p) for p in parts]


def opened(root, run_id, step):
    folder = output_base(root, NAMESPACE) / run_id
    if not transport.RUN.fullmatch(run_id) or folder.resolve() != folder:
        raise ValueError("Invalid citation repair run")
    if decode((folder / "integrity.json").read_bytes())["files"] != archive.files(folder):
        raise ValueError("Citation repair files differ from their seal")
    manifest = decode((folder / "manifest.json").read_bytes())
    if manifest["step"] != step:
        raise ValueError("The run is another step")
    return folder, manifest


def close(folder, step, **facts):
    dump(folder / "manifest.json", {"step": step, "code_sha256": file_sha(Path(__file__)),
                                    "status": cc.STATUS, **facts})  # fmt: skip
    archive.seal(folder)


def sheet(root, run_ids):
    root = root.resolve()
    claims, seals = read_runs(root, run_ids)
    items = sheet_items(claims)
    result = {"arms": table(claims), "malformed_id_check": id_check(claims), "items": len(items)}
    out = transport.new_folder(root, NAMESPACE)
    (out / "sheet.csv").write_bytes(cl.sheet_csv(items))
    dump(out / "key.json", {i["item_id"]: {"sample_id": i["sample_id"], "uses": i["uses"]} for i in items})  # fmt: skip
    dump(out / "parts.json", halves(items))
    dump(out / "result.json", result)
    close(out, "sheet", runs=seals)
    return out, result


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


def paired(key, given, months):
    """One row per repaired claim of one arm, with its label before and after the repair."""
    rows = {}
    for name, entry in key.items():
        for source, arm, place, version in entry["uses"]:
            rows.setdefault((entry["sample_id"], source, arm, place), {})[version] = given[name]
    return [
        {"sample_id": s, "month": months[s], "variant": source, "arm": arm, **row,
         "unsupported": {v: row[v] in cc.UNSUPPORTED for v in VERSIONS}}
        for (s, source, arm, _), row in sorted(rows.items())
        if "not_factual" not in row.values()
    ]  # fmt: skip


def change(rows):
    if not rows:
        return None
    return sum(r["unsupported"]["after"] - r["unsupported"]["before"] for r in rows) / len(rows)


def verdict(interval, unsupported_after):
    if interval["high"] is None or interval["high"] >= 0:
        return "no_clear_gain"
    return "useful" if unsupported_after <= USUAL_UNSUPPORTED else "gain_but_weak_citations"


def analyse(rows, *, resamples=2000, seed=20261127):
    interval = fe.bootstrap(rows, change, resamples=resamples, seed=seed)
    n = len(rows)
    share = {v: sum(r["unsupported"][v] for r in rows) / n if n else None for v in VERSIONS}
    groups = {}
    for name in sorted({(r["variant"], r["arm"]) for r in rows}):
        own = [r for r in rows if (r["variant"], r["arm"]) == name]
        groups[":".join(name)] = {"claims": len(own), **{v: sum(r["unsupported"][v] for r in own) for v in VERSIONS}}  # fmt: skip
    return {
        "claims": n,
        "unsupported_share": share,
        "after_minus_before": interval,
        "conclusion": verdict(interval, share["after"]) if n else "no_claims",
        "labels": {
            f"{b} -> {a}": k
            for (b, a), k in sorted(Counter((r["before"], r["after"]) for r in rows).items())
        },  # fmt: skip
        "by_arm": groups,
    }


def evaluate(root, labels_run):
    root = root.resolve()
    label_folder, manifest = opened(root, labels_run, "labels")
    sheet_folder, _ = opened(root, manifest["sheet_run"], "sheet")
    if file_sha(sheet_folder / "integrity.json") != manifest["sheet_seal_sha256"]:
        raise ValueError("The labels belong to another sheet")
    given = decode((label_folder / "labels.json").read_bytes())
    key = decode((sheet_folder / "key.json").read_bytes())
    months = {s["sample_id"]: s["month"] for s in cl.panel_samples(root, cl.load(root)[0])}
    rows = paired(key, given, months)
    result = {"label_source": "AI labels by Claude agents, not human labels", "labels_run": labels_run,
              "labelling": decode((label_folder / "result.json").read_bytes()), **analyse(rows)}  # fmt: skip
    out = transport.new_folder(root, NAMESPACE)
    dump(out / "evaluation.json", result)
    dump(out / "rows.json", rows)
    close(out, "evaluation", labels_run=labels_run,
          labels_seal_sha256=file_sha(label_folder / "integrity.json"))  # fmt: skip
    return out, result


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--root", type=Path, default=Path("."))
    step = cli.add_mutually_exclusive_group(required=True)
    step.add_argument("--sheet", metavar="RUNS", help="comma-separated sealed runs")
    step.add_argument("--labels", metavar="SHEET_RUN")
    step.add_argument("--evaluate", metavar="LABELS_RUN")
    for name in ("--first", "--second", "--third"):
        cli.add_argument(name, type=Path)
    args = cli.parse_args()
    if args.sheet:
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
