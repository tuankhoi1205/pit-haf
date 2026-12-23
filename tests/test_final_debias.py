import pytest

from pit_haf.research import final_debias as db


def row(month, label, direction, confidence, split="test"):
    return {
        "sample_id": f"{month}-{label}-{direction}-{confidence}",
        "month": month,
        "split": split,
        "label": label,
        "arms": {"X": {"direction": direction, "confidence": confidence, "abstain_reason": "none"}},
    }


def test_score_is_the_probability_of_up_and_skips_abstain():
    assert db.score({"direction": "UP", "confidence": 0.8}) == pytest.approx(0.8)
    assert db.score({"direction": "DOWN", "confidence": 0.8}) == pytest.approx(0.2)
    assert db.score({"direction": "ABSTAIN", "confidence": 0.5}) is None
    assert db.score({"direction": "UP", "confidence": None}) is None


def test_auc_counts_ties_as_half():
    assert db.auc([(0.9, "UP"), (0.1, "DOWN")]) == 1.0
    assert db.auc([(0.6, "UP"), (0.6, "DOWN")]) == 0.5
    assert db.auc([(0.6, "UP")]) is None


def test_threshold_moves_up_when_every_answer_is_up():
    # Stated confidence ranks the samples, but every answer is UP: a higher threshold fixes it.
    pairs = [(0.9, "UP"), (0.85, "UP"), (0.7, "DOWN"), (0.6, "DOWN")]
    assert db.balanced_accuracy(pairs, 0.5) == 0.5
    assert db.choose_threshold(pairs) == 0.85
    assert db.balanced_accuracy(pairs, 0.85) == 1.0


def test_threshold_prefers_the_usual_rule_on_a_tie():
    # All UP (threshold 0.6) and all DOWN (above every score) both give 0.5: keep the nearer one.
    flat = [(0.6, "UP"), (0.6, "DOWN")]
    assert db.choose_threshold(flat) == 0.6
    assert db.choose_threshold([]) is None


def test_analyse_learns_on_validation_and_reports_test_differences():
    validation = [
        row("2024-07", "UP", "UP", 0.9, "validation"),
        row("2024-07", "DOWN", "UP", 0.6, "validation"),
        row("2024-08", "UP", "UP", 0.85, "validation"),
        row("2024-08", "DOWN", "UP", 0.7, "validation"),
    ]
    test = [
        row("2025-01", "UP", "UP", 0.95),
        row("2025-01", "DOWN", "UP", 0.65),
        row("2025-02", "UP", "UP", 0.9),
        row("2025-02", "DOWN", "ABSTAIN", 0.5),
    ]
    out = db.analyse(validation, test, "X", resamples=50, seed=1)
    assert out["validation"]["threshold"] == 0.85
    assert out["test"]["answered"] == 3
    assert out["test"]["raw"]["up_share"] == 1.0
    assert out["test"]["adjusted"]["balanced_accuracy"] == 1.0
    diff = out["test"]["balanced_accuracy_adjusted_minus_raw"]
    assert diff["estimate"] == pytest.approx(0.5) and diff["blocks"] == 2
