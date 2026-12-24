"""How much a plain rerun changes the answers; reads sealed runs and never calls the model.

Two sealed runs with the same config, prompt set, model digest, Ollama version, arms and samples
differ only in when they ran and in what the server had answered before them. For such a pair this
step counts, without reading any label:

- requests asked in both runs (a call's key is the hash of its request);
- of those, the answers with the same status and parsed output;
- samples answered the same from the first call to the last;
- samples whose final direction is the same, arm by arm, and each run's directions.

A later request carries the earlier answers of its sample, so one changed answer also changes the
requests after it. Runs of the test split are refused: reruns are measured on development and
validation only (docs/research/78).
"""

import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path

from pit_haf.data.hub import file_sha
from pit_haf.research import final_evaluation as fe
from pit_haf.research import final_market as transport
from pit_haf.research import structured_coverage as archive

NAMESPACE = "final-rerun-noise"
PROTOCOL = "final_rerun_noise_v1.0"
MUST_MATCH = ("plan_sha256", "prompt_sha256", "model_digest", "server_version", "split", "arms",
              "variant")  # fmt: skip
decode = transport.decode
dump = transport.dump


def facts(root, run_id):
    """A sealed run and what must be equal in a run that counts as its rerun."""
    folder, seal = fe.sealed_run(root, run_id)
    manifest = decode((folder / "manifest.json").read_bytes())
    seen = decode((folder / "model/inspection.json").read_bytes())
    made = folder / "variant.json"
    made = decode(made.read_bytes()) if made.exists() else {}
    return folder, seal, {
        "plan_sha256": file_sha(folder / "plan.json"),
        "prompt_sha256": manifest["prompt_sha256"],
        "model_digest": seen["digest"],
        "server_version": seen["server_version"],
        "split": manifest["selection"]["split"],
        "arms": list(manifest["selection"]["arms"]),
        "variant": [made.get("variant"), made.get("side")],
        "code_hashes": manifest.get("code_hashes"),
    }


def comparable(first, second):
    for name in MUST_MATCH:
        if first[name] != second[name]:
            raise ValueError("The two runs differ in " + name)
    if first["split"] == "test":
        raise ValueError("Reruns are not measured on the test split")


def results(folder):
    paths = sorted((folder / "samples").glob("*.json"))
    return {r["sample_id"]: r for r in (decode(p.read_bytes()) for p in paths)}


def answers(folder, rows):
    """Status and parsed output of every distinct request of the run's samples."""
    out = {}
    for row in rows.values():
        for call in row["calls"]:
            stored = decode((folder / "calls" / call["key"] / "result.json").read_bytes())
            out[call["key"]] = (call["schema"], stored["status"], stored["output"])
    return out


def pair(root, first_id, second_id):
    """One run against its rerun."""
    (first, _, known), (second, _, other) = facts(root, first_id), facts(root, second_id)
    comparable(known, other)
    rows, again = results(first), results(second)
    if not rows or set(rows) != set(again):
        raise ValueError("The two runs cover different samples")
    said, said_again = answers(first, rows), answers(second, again)
    same_request = sorted(set(said) & set(said_again))
    same_answer = {k for k in same_request if said[k] == said_again[k]}
    by_schema = {}
    for key in same_request:
        seen = by_schema.setdefault(said[key][0], {"same_request": 0, "same_answer": 0})
        seen["same_request"] += 1
        seen["same_answer"] += key in same_answer
    reproduced = sum(
        [c["key"] for c in rows[s]["calls"]] == [c["key"] for c in again[s]["calls"]]
        and all(c["key"] in same_answer for c in rows[s]["calls"])
        for s in rows
    )
    arms = {}
    for arm in known["arms"]:
        given = [(rows[s]["arms"][arm]["direction"], again[s]["arms"][arm]["direction"])
                 for s in sorted(rows)]  # fmt: skip
        arms[arm] = {
            "samples": len(given),
            "same_direction": sum(a == b for a, b in given),
            "first": dict(sorted(Counter(a for a, _ in given).items())),
            "second": dict(sorted(Counter(b for _, b in given).items())),
        }
    return {
        "first": first_id,
        "second": second_id,
        "split": known["split"],
        "server_version": known["server_version"],
        "same_code": known["code_hashes"] == other["code_hashes"],
        "samples": len(rows),
        "reproduced_samples": reproduced,
        "calls": {"first": len(said), "second": len(said_again),
                  "same_request": len(same_request), "same_answer": len(same_answer)},  # fmt: skip
        "by_schema": dict(sorted(by_schema.items())),
        "arms": arms,
    }


def total(rows):
    """Sums over pairs; an arm's directions are summed over the pairs that ran it."""
    calls, arms = Counter(), {}
    for row in rows:
        calls.update(row["calls"])
        for arm, seen in row["arms"].items():
            kept = arms.setdefault(arm, {"samples": 0, "same_direction": 0,
                                         "first": Counter(), "second": Counter()})  # fmt: skip
            kept["samples"] += seen["samples"]
            kept["same_direction"] += seen["same_direction"]
            kept["first"].update(seen["first"])
            kept["second"].update(seen["second"])
    for kept in arms.values():
        kept["first"], kept["second"] = (dict(sorted(kept[n].items())) for n in ("first", "second"))
    return {
        "pairs": len(rows),
        "samples": sum(r["samples"] for r in rows),
        "reproduced_samples": sum(r["reproduced_samples"] for r in rows),
        "calls": dict(calls),
        "arms": arms,
    }


def compare(root, pairs):
    """Every named pair, their sums, sealed with the seals of the runs that were read."""
    root = root.resolve()
    if not pairs or any(a == b for a, b in pairs):
        raise ValueError("Name at least one pair of two different runs")
    rows = [pair(root, a, b) for a, b in pairs]
    result = {"protocol": PROTOCOL, "labels_read": False, "pairs": rows, "total": total(rows)}
    folder = transport.new_folder(root, NAMESPACE)
    dump(folder / "comparison.json", result)
    seals = {r: fe.sealed_run(root, r)[1] for p in pairs for r in p}
    dump(folder / "manifest.json", {
        "runs": seals, "code_sha256": file_sha(Path(__file__)),
        "result_sha256": hashlib.sha256(json.dumps(result, sort_keys=True).encode()).hexdigest(),
    })  # fmt: skip
    archive.seal(folder)
    return folder, result


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--root", type=Path, default=Path("."))
    cli.add_argument("--pairs", required=True, help="FIRST:SECOND run IDs, comma-separated")
    args = cli.parse_args()
    pairs = [tuple(p.split(":")) for p in args.pairs.split(",") if p]
    if any(len(p) != 2 for p in pairs):
        raise SystemExit("Each pair is FIRST:SECOND")
    folder, result = compare(args.root, pairs)
    print(json.dumps({"path": str(folder), **result}, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
