"""Final protocol evaluation: per-arm metrics, Q4 logistic baseline and month-block bootstrap.

Labels are read here and only here. Directions come from sealed final runs; the logistic
baseline Q4 is fitted on development samples and its threshold chosen on validation, both from
price features at the decision close. Confidence intervals resample whole decision months
(every ticker and arm of a month together); p-values over the primary endpoints are adjusted
with Holm. The test split is refused unless the protocol's test lock is in place.
"""

import argparse
import hashlib
import json
import math
import random
from collections import defaultdict
from pathlib import Path

import numpy as np

from pit_haf.data.hub import file_sha
from pit_haf.research import final_evidence as ev
from pit_haf.research import final_market as transport
from pit_haf.research import final_pipeline as fp
from pit_haf.research import final_protocol
from pit_haf.research import structured_coverage as archive
from pit_haf.research.calendar_audit import output_base

CLASSES = ("UP", "DOWN")
FEATURES = ("return_5", "return_20", "return_60", "volatility_20")


def f1(tp, fp, fn):
    return 0.0 if tp == 0 else 2 * tp / (2 * tp + fp + fn)


def classification(pairs):
    """Macro-F1, MCC and balanced accuracy on (prediction, label) pairs without ABSTAIN."""
    if not pairs:
        return {"n": 0, "macro_f1": None, "mcc": None, "balanced_accuracy": None, "accuracy": None}
    counts = defaultdict(int)
    for predicted, label in pairs:
        counts[(predicted, label)] += 1
    tp, tn = counts[("UP", "UP")], counts[("DOWN", "DOWN")]
    fp, fn = counts[("UP", "DOWN")], counts[("DOWN", "UP")]
    macro = (f1(tp, fp, fn) + f1(tn, fn, fp)) / 2
    denominator = math.sqrt((tp + fp) * (tp + fn) * (tn + fp) * (tn + fn))
    mcc = (tp * tn - fp * fn) / denominator if denominator else 0.0
    recall_up = tp / (tp + fn) if tp + fn else None
    recall_down = tn / (tn + fp) if tn + fp else None
    recalls = [r for r in (recall_up, recall_down) if r is not None]
    return {
        "n": len(pairs),
        "macro_f1": macro,
        "mcc": mcc,
        "balanced_accuracy": sum(recalls) / len(recalls) if recalls else None,
        "accuracy": (tp + tn) / len(pairs),
    }


def arm_metrics(rows, arm):
    """rows: dicts with label, month and per-arm outputs."""
    outputs = [(r, r["arms"][arm]) for r in rows if arm in r["arms"]]
    answered = [(o["direction"], r["label"]) for r, o in outputs if o["direction"] in CLASSES]
    claims = [c for _, o in outputs for c in o.get("claims", [])]
    shown = [(o.get("future_or_unproven_shown"), o.get("passages_shown")) for _, o in outputs]
    exposure_num = sum(a or 0 for a, b in shown if b is not None)
    exposure_den = sum(b or 0 for a, b in shown if b is not None)
    return {
        "samples": len(outputs),
        "coverage": len(answered) / len(outputs) if outputs else None,
        **classification(answered),
        "claims": len(claims),
        "citation_validity": sum(c["citation_valid"] for c in claims) / len(claims)
        if claims
        else None,
        "numeric_error_rate": (
            sum(bool(c["numbers_not_in_cited_evidence"]) for c in claims) / len(claims)
            if claims
            else None
        ),
        "future_exposure_rate": exposure_num / exposure_den if exposure_den else None,
        "model_failures": sum(o.get("abstain_reason") == "model_failure" for _, o in outputs),
    }


def common_answered_f1(rows, left, right):
    """Macro-F1 difference left - right on samples both arms answered."""
    both = [
        r
        for r in rows
        if r["arms"][left]["direction"] in CLASSES and r["arms"][right]["direction"] in CLASSES
    ]
    a = classification([(r["arms"][left]["direction"], r["label"]) for r in both])["macro_f1"]
    b = classification([(r["arms"][right]["direction"], r["label"]) for r in both])["macro_f1"]
    return None if a is None or b is None else a - b


def exposure_difference(rows, left, right):
    a = arm_metrics(rows, left)["future_exposure_rate"]
    b = arm_metrics(rows, right)["future_exposure_rate"]
    return None if a is None or b is None else a - b


def bootstrap(rows, statistic, *, resamples, seed):
    """Percentile 95% interval and a two-sided p-value for 'difference = 0' over month blocks."""
    months = defaultdict(list)
    for row in rows:
        months[row["month"]].append(row)
    keys = sorted(months)
    observed = statistic(rows)
    if observed is None or not keys:
        return {
            "estimate": observed,
            "low": None,
            "high": None,
            "p_value": None,
            "blocks": len(keys),
        }
    rng = random.Random(seed)
    draws = []
    for _ in range(resamples):
        sample = [r for k in (rng.choice(keys) for _ in keys) for r in months[k]]
        value = statistic(sample)
        if value is not None:
            draws.append(value)
    draws.sort()
    if not draws:
        return {
            "estimate": observed,
            "low": None,
            "high": None,
            "p_value": None,
            "blocks": len(keys),
        }
    low = draws[int(0.025 * (len(draws) - 1))]
    high = draws[int(math.ceil(0.975 * (len(draws) - 1)))]
    below = sum(d <= 0 for d in draws) / len(draws)
    above = sum(d >= 0 for d in draws) / len(draws)
    return {
        "estimate": observed,
        "low": low,
        "high": high,
        "p_value": min(1.0, 2 * min(below, above)),
        "blocks": len(keys),
        "valid_resamples": len(draws),
        "conclusion": "inconclusive" if low <= 0 <= high else "difference",
    }


def holm(p_values):
    """Holm step-down adjusted p-values, same keys as the input; None stays None."""
    present = sorted((p, k) for k, p in p_values.items() if p is not None)
    adjusted, running = {}, 0.0
    for rank, (p, key) in enumerate(present):
        running = max(running, min(1.0, (len(present) - rank) * p))
        adjusted[key] = running
    return {k: adjusted.get(k) for k in p_values}


def fit_logistic(x, y, *, l2=1e-3, steps=200):
    """Newton-Raphson logistic regression with an intercept and a small ridge term."""
    x = np.column_stack([np.ones(len(x)), np.asarray(x, dtype=float)])
    y = np.asarray(y, dtype=float)
    w = np.zeros(x.shape[1])
    for _ in range(steps):
        p = 1 / (1 + np.exp(-x @ w))
        gradient = x.T @ (p - y) + l2 * np.r_[0, w[1:]]
        hessian = x.T @ (x * (p * (1 - p))[:, None]) + l2 * np.diag(np.r_[0, np.ones(len(w) - 1)])
        step = np.linalg.solve(hessian, gradient)
        w -= step
        if np.max(np.abs(step)) < 1e-10:
            break
    return w


def standardize(train):
    mean = np.mean(train, axis=0)
    scale = np.std(train, axis=0)
    scale[scale == 0] = 1
    return mean, scale


def q4(feature_rows):
    """Fit on development, choose the threshold on validation (balanced accuracy), predict all.

    feature_rows: dicts with split, label (UP/DOWN) and the four price features.
    """
    usable = [r for r in feature_rows if all(r.get(f) is not None for f in FEATURES)]
    dev = [r for r in usable if r["split"] == "development"]
    val = [r for r in usable if r["split"] == "validation"]
    if len(dev) < 10 or not val:
        raise ValueError("Q4 needs development and validation samples with complete features")
    x_dev = np.array([[r[f] for f in FEATURES] for r in dev])
    mean, scale = standardize(x_dev)
    w = fit_logistic((x_dev - mean) / scale, [r["label"] == "UP" for r in dev])

    def prob(r):
        z = (np.array([r[f] for f in FEATURES]) - mean) / scale
        return float(1 / (1 + np.exp(-(w[0] + z @ w[1:]))))

    candidates = sorted({round(prob(r), 6) for r in val})
    best = (None, -1.0)
    for t in [0.5, *candidates]:
        score = classification([("UP" if prob(r) >= t else "DOWN", r["label"]) for r in val])[
            "balanced_accuracy"
        ]
        if score is not None and score > best[1] + 1e-12:
            best = (t, score)
    threshold = best[0]
    predictions = {r["sample_id"]: ("UP" if prob(r) >= threshold else "DOWN") for r in usable}
    return {
        "weights": [float(v) for v in w],
        "feature_mean": [float(v) for v in mean],
        "feature_scale": [float(v) for v in scale],
        "threshold": threshold,
        "validation_balanced_accuracy": best[1],
        "predictions": predictions,
        "fit_samples": len(dev),
        "threshold_samples": len(val),
    }


NAMESPACE = "final-evaluations"
ENDPOINTS = {
    "RQ1": ("D2_ungated_rag", "L1_naive_lexical_rag", "future_exposure_rate"),
    "RQ2": ("HAF_pit_hierarchical", "L2_pit_single_agent", "macro_f1_on_common_answered"),
    "RQ3": (
        "HAF_pit_hierarchical",
        "A5_no_verifier",
        "unsupported_claim_rate_human_labelled_subset",
    ),
}


def sealed_run(root, run_id):
    folder = output_base(root, fp.NAMESPACE) / run_id
    if not transport.RUN.fullmatch(run_id) or folder.resolve() != folder:
        raise ValueError("Invalid final run ID")
    if (folder / "INTERRUPTED.json").exists():
        raise ValueError("An interrupted run is never evaluated: " + run_id)
    if transport.decode((folder / "integrity.json").read_bytes())["files"] != archive.files(folder):
        raise ValueError("Final run archive hash differs: " + run_id)
    return folder, file_sha(folder / "integrity.json")


def run_panel(folder):
    """Market panel of a sealed run; a registered variant's plan has its own model schema."""
    plan = transport.decode((folder / "plan.json").read_bytes())
    return fp.Pin.model_validate(plan["market_panel"])


def joined_rows(root, runs):
    """One row per sample: label from the sealed panel, arm outputs from the named runs."""
    rows, panel_runs = {}, set()
    for run_id in runs:
        folder, _ = sealed_run(root, run_id)
        pin = run_panel(folder)
        panel_runs.add(pin.run)
        labels = {
            s["sample_id"]: s
            for s in transport.decode((fp.sealed(root, pin) / "samples.json").read_bytes())
        }
        for path in sorted((folder / "samples").glob("*.json")):
            result = transport.decode(path.read_bytes())
            if result["sample_id"] in rows:
                raise ValueError("A sample appears in two evaluated runs")
            sample = labels[result["sample_id"]]
            rows[result["sample_id"]] = {"sample_id": result["sample_id"], "month": sample["month"],
                                         "split": sample["split"], "label": sample["label"],
                                         "arms": result["arms"]}  # fmt: skip
    if len(panel_runs) != 1:
        raise ValueError("Evaluated runs must share one market panel")
    return [rows[k] for k in sorted(rows)], panel_runs.pop()


def q4_rows(root, panel_pin):
    panel = fp.sealed(root, panel_pin)
    bars = ev.load_bars((panel / "bars.csv").read_bytes())
    out = []
    for s in transport.decode((panel / "samples.json").read_bytes()):
        if s["label_status"] != "available":
            continue
        features = ev.price_summary(bars, s["ticker"], "VNINDEX", s["decision_session"])
        out.append({"sample_id": s["sample_id"], "split": s["split"], "label": s["label"],
                    **{f: features.get(f) for f in FEATURES}})  # fmt: skip
    return out


def evaluate(root, runs, *, resamples, seed):
    root = root.resolve()
    rows, panel_run = joined_rows(root, runs)
    splits = {r["split"] for r in rows}
    if "test" in splits and not (root / fp.TEST_LOCK).exists():
        raise ValueError("Test outputs are evaluated only under the test lock")
    protocol, _ = final_protocol.load(root)
    q4_model = q4(q4_rows(root, run_panel(sealed_run(root, runs[0])[0])))
    for r in rows:
        r["arms"]["Q4_logistic_price"] = {
            "direction": q4_model["predictions"].get(r["sample_id"], "ABSTAIN"),
            "claims": [],
        }
    arms = sorted({a for r in rows for a in r["arms"]})
    per_split = {}
    for split in sorted(splits):
        subset = [r for r in rows if r["split"] == split]
        per_split[split] = {
            "samples": len(subset),
            "months": len({r["month"] for r in subset}),
            "arms": {a: arm_metrics(subset, a) for a in arms if any(a in r["arms"] for r in subset)},
            "endpoints": {
                "RQ1": bootstrap(subset, lambda rs: exposure_difference(rs, "D2_ungated_rag", "L1_naive_lexical_rag"), resamples=resamples, seed=seed),
                "RQ2": bootstrap(subset, lambda rs: common_answered_f1(rs, "HAF_pit_hierarchical", "L2_pit_single_agent"), resamples=resamples, seed=seed),
                "RQ3": {"status": "pending_human_labels"},
            },
        }  # fmt: skip
        per_split[split]["holm_adjusted_p"] = holm(
            {k: v.get("p_value") for k, v in per_split[split]["endpoints"].items()}
        )
    return {
        "protocol": "final_evaluation_v1.0",
        "final_protocol": protocol.protocol,
        "runs": list(runs),
        "market_panel": panel_run,
        "q4": {k: v for k, v in q4_model.items() if k != "predictions"},
        "splits": per_split,
        "statistics": {"resamples": resamples, "seed": seed, "unit": "decision month block"},
        "development_diagnostic_only": "test" not in splits,
    }


def build(root, runs, *, resamples=2000, seed=20261127):
    root = root.resolve()
    result = evaluate(root, runs, resamples=resamples, seed=seed)
    folder = transport.new_folder(root, NAMESPACE)
    transport.dump(folder / "evaluation.json", result)
    seals = {r: sealed_run(root, r)[1] for r in runs}
    transport.dump(folder / "manifest.json", {"runs": seals, "code_sha256": file_sha(Path(__file__)),
                                               "result_sha256": hashlib.sha256(json.dumps(result, sort_keys=True).encode()).hexdigest()})  # fmt: skip
    (folder / "final_evaluation.py").write_bytes(Path(__file__).read_bytes())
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
    brief = {s: {"samples": v["samples"], "endpoints": {k: {x: e.get(x) for x in ["estimate", "low", "high", "conclusion", "status"]} for k, e in v["endpoints"].items()}} for s, v in result["splits"].items()}  # fmt: skip
    print(json.dumps({"path": str(folder), **brief}, ensure_ascii=False))


if __name__ == "__main__":
    main()
