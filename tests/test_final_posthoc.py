import pytest

from pit_haf.research import final_posthoc as ph


def row(month, ticker, label, **arms):
    return {
        "sample_id": f"{month}-{ticker}",
        "month": month,
        "ticker": ticker,
        "split": "test",
        "label": label,
        "arms": {
            a: {"direction": d, "confidence": c, "abstain_reason": r}
            for a, (d, c, r) in arms.items()
        },
    }


ROWS = [
    row("2025-01", "AAA", "UP", X=("UP", 0.75, "none"), Y=("UP", 0.6, "none")),
    row("2025-01", "BBB", "DOWN", X=("UP", 0.75, "none"), Y=("DOWN", 0.6, "none")),
    row("2025-02", "AAA", "DOWN", X=("UP", 0.6, "none"), Y=("ABSTAIN", 0.5, "missing_evidence")),
    row("2025-02", "BBB", "DOWN", X=("ABSTAIN", 0.5, "model_failure"), Y=("DOWN", 0.75, "none")),
]


def test_up_share_compares_answers_with_labels_on_the_same_samples():
    shares = ph.up_shares(ROWS, "X")
    assert shares["answered"] == 3
    assert shares["predicted_up_share"] == 1.0
    assert shares["label_up_share"] == pytest.approx(1 / 3)
    assert shares["gap"] == pytest.approx(2 / 3)
    assert ph.up_shares([], "X")["gap"] is None


def test_grouped_shares_per_ticker_keep_all_sample_label_share():
    per = ph.grouped(ROWS, "X", "ticker")
    assert per["AAA"]["samples"] == 2 and per["AAA"]["accuracy"] == 0.5
    assert per["BBB"]["answered"] == 1 and per["BBB"]["label_up_share_all"] == 0.0


def test_confusion_keeps_abstain_as_a_predicted_class():
    table = ph.confusion(ROWS, "Y")
    assert table["UP"] == {"UP": 1, "DOWN": 0}
    assert table["DOWN"] == {"UP": 0, "DOWN": 2}
    assert table["ABSTAIN"] == {"UP": 0, "DOWN": 1}


def test_confidence_table_and_abstention_reasons():
    table = ph.confidence_table(ROWS, "X")
    assert table["0.750"] == {"answered": 2, "correct": 1, "accuracy": 0.5}
    assert table["0.600"]["correct"] == 0
    assert ph.abstentions(ROWS, "Y") == {"missing_evidence": 1}


def test_agreement_uses_samples_both_arms_answered():
    result = ph.agreement(ROWS, "X", "Y")
    assert result["both_answered"] == 2
    assert result["agreement"] == 0.5
    assert result["kappa"] == pytest.approx(0.0)


def test_analysis_marks_itself_exploratory_and_bootstraps_month_blocks():
    out = ph.analyse(ROWS, resamples=50, seed=1)
    boot = out["test"]["arms"]["X"]["up_gap_bootstrap"]
    assert boot["blocks"] == 2 and boot["estimate"] == pytest.approx(2 / 3)
    assert "X|Y" in out["test"]["agreement"]
    assert ph.STATUS.startswith("exploratory_post_hoc")
