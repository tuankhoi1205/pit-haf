"""Proposal P1 of doc 69: move the UP/DOWN threshold on the stated confidence (exploratory).

Every LLM arm answers UP far more often than the labels are UP (doc 68). P1 asks whether a
threshold learnt on validation, applied after the model has answered, removes that bias and
classifies better. It calls no model and changes no run: it reads sealed runs only.

- Each answered sample gets a score for UP: the stated confidence if the arm said UP, one minus
  it if the arm said DOWN. ABSTAIN stays ABSTAIN.
- On validation the threshold with the highest balanced accuracy is chosen among the observed
  scores (ties: the one closest to 0.5). The usual rule is "UP if the score is at least 0.5".
- On test the threshold is applied unchanged. The result compares the adjusted answers with the
  arm's own answers on the same answered samples: Macro-F1, balanced accuracy, MCC, UP share, and
  month-block bootstrap intervals of the two differences.
- The area under the ROC curve of the score shows whether the stated confidence ranks samples at
  all; near 0.5 means no threshold can help.

Chosen after the test results were read: descriptive only, never a registered endpoint.
"""

import argparse
import hashlib
import json
from pathlib import Path

from pit_haf.data.hub import file_sha
from pit_haf.research import final_evaluation as fe
from pit_haf.research import final_market as transport
from pit_haf.research import final_pipeline as fp
from pit_haf.research import final_posthoc as ph
from pit_haf.research import structured_coverage as archive

NAMESPACE = "final-debias"
STATUS = "exploratory_post_hoc_not_a_registered_endpoint"
CLASSES = fe.CLASSES


def score(output):
    """Score for UP of one answered output; None for ABSTAIN or a missing confidence."""
    direction, confidence = output.get("direction"), output.get("confidence")
    if direction not in CLASSES or confidence is None:
        return None
    return float(confidence) if direction == "UP" else 1.0 - float(confidence)


def scored(rows, arm):
    """(row, score) for every sample the arm answered with a confidence."""
    out = []
    for r in rows:
        o = r["arms"].get(arm)
        s = None if o is None else score(o)
        if s is not None:
            out.append((r, s))
    return out


def auc(pairs):
    """Area under the ROC curve of score for label UP; ties count one half."""
    up = [s for s, y in pairs if y == "UP"]
    down = [s for s, y in pairs if y == "DOWN"]
    if not up or not down:
        return None
    wins = sum((u > d) + 0.5 * (u == d) for u in up for d in down)
    return wins / (len(up) * len(down))


def predict(s, threshold):
    return "UP" if s >= threshold else "DOWN"


def balanced_accuracy(pairs, threshold):
    return fe.classification([(predict(s, threshold), y) for s, y in pairs])["balanced_accuracy"]


def choose_threshold(pairs):
    """Observed score (or one above all) with the best balanced accuracy; ties nearest 0.5."""
    if not pairs:
        return None
    candidates = sorted({s for s, _ in pairs}) + [1.0 + 1e-9]
    return max(candidates, key=lambda t: (balanced_accuracy(pairs, t) or 0.0, -abs(t - 0.5)))


def side(pairs, threshold):
    predicted = [(predict(s, threshold), y) for s, y in pairs]
    m = fe.classification(predicted)
    return {
        "n": m["n"],
        "macro_f1": m["macro_f1"],
        "balanced_accuracy": m["balanced_accuracy"],
        "mcc": m["mcc"],
        "up_share": sum(p == "UP" for p, _ in predicted) / len(predicted) if predicted else None,
    }


def difference(metric, threshold):
    def statistic(rows):
        pairs = [(r["_score"], r["label"]) for r in rows]
        adjusted, raw = side(pairs, threshold)[metric], side(pairs, 0.5)[metric]
        return None if adjusted is None or raw is None else adjusted - raw

    return statistic


def analyse(validation, test, arm, *, resamples, seed):
    val = scored(validation, arm)
    tst = scored(test, arm)
    val_pairs = [(s, r["label"]) for r, s in val]
    tst_pairs = [(s, r["label"]) for r, s in tst]
    threshold = choose_threshold(val_pairs)
    result = {
        "validation": {"answered": len(val_pairs), "auc": auc(val_pairs), "threshold": threshold},
        "test": {"answered": len(tst_pairs), "auc": auc(tst_pairs)},
    }
    if threshold is None or not tst_pairs:
        return result
    rows = [{"month": r["month"], "label": r["label"], "_score": s} for r, s in tst]
    result["test"] |= {
        "raw": side(tst_pairs, 0.5),
        "adjusted": side(tst_pairs, threshold),
        "macro_f1_adjusted_minus_raw": fe.bootstrap(
            rows, difference("macro_f1", threshold), resamples=resamples, seed=seed
        ),
        "balanced_accuracy_adjusted_minus_raw": fe.bootstrap(
            rows, difference("balanced_accuracy", threshold), resamples=resamples, seed=seed
        ),
    }
    return result


def build(root, validation_runs, test_runs, *, resamples=2000, seed=20261127):
    root = root.resolve()
    validation = ph.load_rows(root, validation_runs)
    test = ph.load_rows(root, test_runs)
    if {r["split"] for r in validation} != {"validation"}:
        raise ValueError("The threshold is learnt on validation runs only")
    if {r["split"] for r in test} != {"test"}:
        raise ValueError("The threshold is applied to test runs only")
    if not (root / fp.TEST_LOCK).exists():
        raise ValueError("Test outputs are analysed only under the test lock")
    arms = [a for a in fp.LLM_ARMS if any(a in r["arms"] for r in test)]
    result = {
        "status": STATUS,
        "note": "Proposal P1 of doc 69, chosen after the test results were seen; descriptive only.",
        "validation_runs": list(validation_runs),
        "test_runs": list(test_runs),
        "statistics": {"resamples": resamples, "seed": seed, "unit": "decision month block"},
        "arms": {a: analyse(validation, test, a, resamples=resamples, seed=seed) for a in arms},
    }
    folder = transport.new_folder(root, NAMESPACE)
    transport.dump(folder / "analysis.json", result)
    (folder / "final_debias.py").write_bytes(Path(__file__).read_bytes())
    runs = [*validation_runs, *test_runs]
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
    cli.add_argument("--validation-runs", required=True, help="comma-separated sealed run IDs")
    cli.add_argument("--test-runs", required=True, help="comma-separated sealed run IDs")
    cli.add_argument("--resamples", type=int, default=2000)
    args = cli.parse_args()
    folder, result = build(
        args.root,
        [r for r in args.validation_runs.split(",") if r],
        [r for r in args.test_runs.split(",") if r],
        resamples=args.resamples,
    )
    print(json.dumps({"path": str(folder), "arms": result["arms"]}, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
