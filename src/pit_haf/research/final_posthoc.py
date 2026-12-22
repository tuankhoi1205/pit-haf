"""Post-hoc analysis of sealed final runs: exploratory, chosen after the test results were seen.

Nothing here is a registered endpoint. The analyses were picked after the main v1.4 test
evaluation had been read, to describe how the arms behaved, and they never replace or adjust
the locked results of ``final_evaluation`` / ``final_evaluation_v11``:

- the share of UP among an arm's answers against the share of UP labels on the same samples,
  with a month-block bootstrap interval for the difference;
- the same shares per ticker and per decision month;
- confusion counts with ABSTAIN kept as a predicted class;
- accuracy for each stated confidence value;
- agreement between arms on samples both answered;
- abstention counts by reason.

It reads sealed runs only (the same seal check as the evaluators) and writes a sealed output.
"""

import argparse
import hashlib
import json
from collections import Counter, defaultdict
from itertools import combinations
from pathlib import Path

from pit_haf.data.hub import file_sha
from pit_haf.research import final_evaluation as fe
from pit_haf.research import final_market as transport
from pit_haf.research import final_pipeline as fp
from pit_haf.research import structured_coverage as archive

NAMESPACE = "final-posthoc"
CLASSES = fe.CLASSES
STATUS = "exploratory_post_hoc_not_a_registered_endpoint"
decode = transport.decode


def load_rows(root, runs):
    """One row per labelled sample: ticker, month, split, label and each arm's output."""
    rows, panels = {}, set()
    for run_id in runs:
        folder, _ = fe.sealed_run(root, run_id)
        pin = fe.run_panel(folder)
        panels.add(pin.run)
        labels = {
            s["sample_id"]: s for s in decode((fp.sealed(root, pin) / "samples.json").read_bytes())
        }
        for path in sorted((folder / "samples").glob("*.json")):
            result = decode(path.read_bytes())
            if result["sample_id"] in rows:
                raise ValueError("A sample appears in two analysed runs")
            s = labels[result["sample_id"]]
            if s["label"] not in CLASSES:
                continue
            rows[s["sample_id"]] = {
                "sample_id": s["sample_id"], "ticker": s["ticker"], "month": s["month"],
                "split": s["split"], "label": s["label"], "run": run_id,
                "arms": {a: {k: o.get(k) for k in ("direction", "confidence", "abstain_reason")}
                         for a, o in result["arms"].items()},
            }  # fmt: skip
    if len(panels) != 1:
        raise ValueError("Analysed runs must share one market panel")
    return [rows[k] for k in sorted(rows)]


# --- UP share -------------------------------------------------------------------------------


def up_shares(rows, arm):
    """Predicted UP share among answered samples and label UP share on the same samples."""
    answered = [r for r in rows if r["arms"].get(arm, {}).get("direction") in CLASSES]
    if not answered:
        return {"answered": 0, "predicted_up_share": None, "label_up_share": None, "gap": None}
    predicted = sum(r["arms"][arm]["direction"] == "UP" for r in answered) / len(answered)
    labelled = sum(r["label"] == "UP" for r in answered) / len(answered)
    return {
        "answered": len(answered),
        "predicted_up_share": predicted,
        "label_up_share": labelled,
        "gap": predicted - labelled,
    }


def up_gap(rows, arm):
    return up_shares(rows, arm)["gap"]


def grouped(rows, arm, key):
    """UP shares and accuracy per value of key (ticker or month)."""
    groups = defaultdict(list)
    for r in rows:
        if arm in r["arms"]:
            groups[r[key]].append(r)
    out = {}
    for value in sorted(groups):
        subset = groups[value]
        shares = up_shares(subset, arm)
        pairs = [(r["arms"][arm]["direction"], r["label"]) for r in subset
                 if r["arms"][arm]["direction"] in CLASSES]  # fmt: skip
        out[value] = {
            "samples": len(subset),
            "label_up_share_all": sum(r["label"] == "UP" for r in subset) / len(subset),
            **shares,
            "accuracy": fe.classification(pairs)["accuracy"],
        }
    return out


# --- confusion, confidence, agreement, abstention ------------------------------------------


def confusion(rows, arm):
    counts = Counter(
        (
            r["arms"][arm]["direction"] if r["arms"][arm]["direction"] in CLASSES else "ABSTAIN",
            r["label"],
        )
        for r in rows
        if arm in r["arms"]
    )
    return {p: {y: counts[(p, y)] for y in CLASSES} for p in (*CLASSES, "ABSTAIN")}


def confidence_table(rows, arm):
    """Accuracy of answered samples for each stated confidence value (rounded to 3 places)."""
    groups = defaultdict(list)
    for r in rows:
        o = r["arms"].get(arm)
        if o is None or o["direction"] not in CLASSES or o.get("confidence") is None:
            continue
        groups[round(float(o["confidence"]), 3)].append(o["direction"] == r["label"])
    return {
        f"{c:.3f}": {"answered": len(v), "correct": sum(v), "accuracy": sum(v) / len(v)}
        for c, v in sorted(groups.items())
    }


def agreement(rows, left, right):
    """Same direction on samples both arms answered, with Cohen's kappa."""
    both = [
        (r["arms"][left]["direction"], r["arms"][right]["direction"])
        for r in rows
        if r["arms"].get(left, {}).get("direction") in CLASSES
        and r["arms"].get(right, {}).get("direction") in CLASSES
    ]
    if not both:
        return {"both_answered": 0, "agreement": None, "kappa": None}
    observed = sum(a == b for a, b in both) / len(both)
    pa = sum(a == "UP" for a, _ in both) / len(both)
    pb = sum(b == "UP" for _, b in both) / len(both)
    expected = pa * pb + (1 - pa) * (1 - pb)
    kappa = (observed - expected) / (1 - expected) if expected < 1 else None
    return {"both_answered": len(both), "agreement": observed, "kappa": kappa}


def abstentions(rows, arm):
    counts = Counter(
        r["arms"][arm].get("abstain_reason") or "unspecified"
        for r in rows
        if arm in r["arms"] and r["arms"][arm]["direction"] not in CLASSES
    )
    return dict(sorted(counts.items()))


# --- analysis -------------------------------------------------------------------------------


def analyse(rows, *, resamples, seed):
    out = {}
    for split in sorted({r["split"] for r in rows}):
        subset = [r for r in rows if r["split"] == split]
        arms = sorted({a for r in subset for a in r["arms"]})
        out[split] = {
            "samples": len(subset),
            "months": len({r["month"] for r in subset}),
            "label_up_share": sum(r["label"] == "UP" for r in subset) / len(subset),
            "arms": {
                a: {
                    "up_share": up_shares(subset, a),
                    "up_gap_bootstrap": fe.bootstrap(
                        subset, lambda rs, a=a: up_gap(rs, a), resamples=resamples, seed=seed
                    ),
                    "per_ticker": grouped(subset, a, "ticker"),
                    "per_month": grouped(subset, a, "month"),
                    "confusion": confusion(subset, a),
                    "confidence": confidence_table(subset, a),
                    "abstentions": abstentions(subset, a),
                }
                for a in arms
            },
            "agreement": {f"{x}|{y}": agreement(subset, x, y) for x, y in combinations(arms, 2)},
        }
    return out


def build(root, runs, *, resamples=2000, seed=20261127):
    root = root.resolve()
    rows = load_rows(root, runs)
    if any(r["split"] == "test" for r in rows) and not (root / fp.TEST_LOCK).exists():
        raise ValueError("Test outputs are analysed only under the test lock")
    result = {
        "status": STATUS,
        "note": "Chosen after the test results were seen; descriptive only, never a registered endpoint.",
        "runs": list(runs),
        "statistics": {"resamples": resamples, "seed": seed, "unit": "decision month block"},
        "splits": analyse(rows, resamples=resamples, seed=seed),
    }
    folder = transport.new_folder(root, NAMESPACE)
    transport.dump(folder / "analysis.json", result)
    (folder / "final_posthoc.py").write_bytes(Path(__file__).read_bytes())
    transport.dump(folder / "manifest.json", {
        "runs": {r: fe.sealed_run(root, r)[1] for r in runs},
        "code_sha256": file_sha(Path(__file__)),
        "result_sha256": hashlib.sha256(json.dumps(result, sort_keys=True).encode()).hexdigest(),
    })  # fmt: skip
    archive.seal(folder)
    return folder, result


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--root", type=Path, default=Path("."))
    cli.add_argument("--runs", required=True, help="comma-separated sealed final run IDs")
    cli.add_argument("--resamples", type=int, default=2000)
    args = cli.parse_args()
    folder, result = build(
        args.root, [r for r in args.runs.split(",") if r], resamples=args.resamples
    )
    brief = {
        s: {a: {k: v["up_share"][k] for k in ("answered", "predicted_up_share", "label_up_share")}
            | {"gap_low": v["up_gap_bootstrap"]["low"], "gap_high": v["up_gap_bootstrap"]["high"]}
            for a, v in split["arms"].items()}
        for s, split in result["splits"].items()
    }  # fmt: skip
    print(json.dumps({"path": str(folder), **brief}, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
