"""Final evaluation: classification metrics, Holm, month-block bootstrap and the Q4 baseline."""

import random

import pytest

from pit_haf.research import final_evaluation as fe


def test_classification_matches_a_hand_computed_confusion_matrix():
    pairs = (
        [("UP", "UP")] * 3 + [("UP", "DOWN")] * 1 + [("DOWN", "DOWN")] * 4 + [("DOWN", "UP")] * 2
    )
    out = fe.classification(pairs)
    f1_up, f1_down = 2 * 3 / (6 + 1 + 2), 2 * 4 / (8 + 2 + 1)
    assert out["macro_f1"] == pytest.approx((f1_up + f1_down) / 2)
    assert out["balanced_accuracy"] == pytest.approx((3 / 5 + 4 / 5) / 2)
    assert out["mcc"] == pytest.approx((3 * 4 - 1 * 2) / ((4 * 5 * 5 * 6) ** 0.5))
    assert fe.classification([])["macro_f1"] is None


def test_holm_is_monotone_and_keeps_missing_values():
    adjusted = fe.holm({"RQ1": 0.01, "RQ2": 0.04, "RQ3": None})
    assert adjusted == {"RQ1": 0.02, "RQ2": 0.04, "RQ3": None}
    assert fe.holm({"a": 0.03, "b": 0.02, "c": 0.5}) == {"a": 0.06, "b": 0.06, "c": 0.5}


def row(month, label, left, right, exposure=None):
    arms = {"A": {"direction": left, "claims": []}, "B": {"direction": right, "claims": []}}
    if exposure is not None:
        arms["A"].update(future_or_unproven_shown=exposure, passages_shown=5)
        arms["B"].update(future_or_unproven_shown=0, passages_shown=5)
    return {"month": month, "label": label, "arms": arms}


def test_bootstrap_resamples_whole_months_deterministically():
    rows = [row(f"2023-{m:02d}", "UP", "UP", "DOWN", exposure=4) for m in range(1, 13)]
    stat = lambda rs: fe.exposure_difference(rs, "A", "B")  # noqa: E731
    first = fe.bootstrap(rows, stat, resamples=200, seed=7)
    assert first == fe.bootstrap(rows, stat, resamples=200, seed=7)
    assert first["estimate"] == pytest.approx(0.8) and first["conclusion"] == "difference"
    assert first["blocks"] == 12 and first["p_value"] == 0
    noisy = [
        row(f"2023-{m:02d}", random.Random(m).choice(["UP", "DOWN"]), "UP", "UP")
        for m in range(1, 13)
    ]
    out = fe.bootstrap(noisy, lambda rs: fe.common_answered_f1(rs, "A", "B"), resamples=100, seed=1)
    assert out["estimate"] == 0 and out["conclusion"] == "inconclusive"


def test_arm_metrics_count_coverage_failures_and_claim_checks():
    rows = [
        {"month": "m", "label": "UP", "arms": {"X": {"direction": "UP", "claims": [
            {"citation_valid": True, "numbers_not_in_cited_evidence": []},
            {"citation_valid": False, "numbers_not_in_cited_evidence": ["9.203"]}]}}},
        {"month": "m", "label": "DOWN", "arms": {"X": {"direction": "ABSTAIN", "abstain_reason": "model_failure", "claims": []}}},
    ]  # fmt: skip
    out = fe.arm_metrics(rows, "X")
    assert out["coverage"] == 0.5 and out["citation_validity"] == 0.5
    assert out["numeric_error_rate"] == 0.5 and out["model_failures"] == 1


def test_q4_fits_on_development_and_thresholds_on_validation():
    rng = random.Random(3)
    rows = []
    for split, n in [("development", 120), ("validation", 40), ("test", 30)]:
        for i in range(n):
            r20 = rng.uniform(-0.1, 0.1)
            label = "UP" if r20 + rng.gauss(0, 0.02) > 0 else "DOWN"
            rows.append({"sample_id": f"{split}{i}", "split": split, "label": label, "return_5": r20 / 4,
                         "return_20": r20, "return_60": rng.uniform(-0.2, 0.2), "volatility_20": 0.02})  # fmt: skip
    out = fe.q4(rows)
    assert out["fit_samples"] == 120 and out["threshold_samples"] == 40
    test = [r for r in rows if r["split"] == "test"]
    accuracy = sum(out["predictions"][r["sample_id"]] == r["label"] for r in test) / len(test)
    assert accuracy > 0.7 and out["weights"][2] > 0
    with pytest.raises(ValueError):
        fe.q4([r for r in rows if r["split"] != "validation"])


def test_statement_tool_summary_counts_resolved_lines_and_failed_identities():
    from pit_haf.research import final_statement_tool as tool

    rows = [
        {"status": "statement_block_located", "lines": {"total_assets": {"status": "resolved"},
         "net_revenue": {"status": "missing"}}, "identity_checks": [{"status": "passed"}]},
        {"status": "no_complete_statement_block", "lines": {}, "identity_checks": []},
    ]  # fmt: skip
    out = tool.summarize(rows)
    assert out["statuses"] == {"no_complete_statement_block": 1, "statement_block_located": 1}
    assert out["resolved_by_concept"] == {"net_revenue": 0, "total_assets": 1}
    assert out["failed_identities"] == 0 and out["generation_calls"] == 0
