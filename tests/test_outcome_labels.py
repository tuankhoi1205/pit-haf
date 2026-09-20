import math

import pandas as pd
import pytest

from pit_haf.evaluation.outcome_labels import OutcomeLabelError, materialize_outcomes


def _decisions() -> pd.DataFrame:
    return pd.DataFrame(
        [
            {
                "decision_id": "d-1",
                "ticker": "FPT",
                "signal_session": "2024-01-31",
                "decision_at": "2024-02-01T00:00:00+07:00",
                "execution_session": "2024-02-01",
                "h1_exit_session": "2024-02-01",
                "h5_exit_session": "2024-02-07",
                "h20_exit_session": "2024-02-28",
                "outcome_complete": True,
            },
            {
                "decision_id": "d-2",
                "ticker": "FPT",
                "signal_session": "2025-12-31",
                "decision_at": "2026-01-01T00:00:00+07:00",
                "execution_session": "",
                "h1_exit_session": "",
                "h5_exit_session": "",
                "h20_exit_session": "",
                "outcome_complete": False,
            },
        ]
    )


def _prices() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "session_date": ["2024-02-01", "2024-02-07", "2024-02-28"],
            "open": [100.0, 110.0, 120.0],
            "close": [102.0, 115.0, 125.0],
        }
    )


def test_labels_use_next_open_and_locked_horizon_closes() -> None:
    result = materialize_outcomes(
        _decisions(),
        prices={"FPT": _prices()},
        adjustment_audit={"approved_for_outcome_labels": True},
    )

    labeled = result.iloc[0]
    assert labeled["label_status"] == "LABELED"
    assert labeled["entry_open"] == 100.0
    assert labeled["h1_gross_return"] == pytest.approx(0.02)
    assert labeled["h5_gross_return"] == pytest.approx(0.15)
    assert labeled["h20_gross_return"] == pytest.approx(0.25)
    incomplete = result.iloc[1]
    assert incomplete["label_status"] == "INCOMPLETE_FUTURE_WINDOW"
    assert math.isnan(incomplete["h1_gross_return"])


def test_missing_price_session_is_explicit_and_never_zero_filled() -> None:
    prices = _prices().loc[lambda frame: frame["session_date"] != "2024-02-07"]

    result = materialize_outcomes(
        _decisions().iloc[[0]],
        prices={"FPT": prices},
        adjustment_audit={"approved_for_outcome_labels": True},
    )

    row = result.iloc[0]
    assert row["label_status"] == "MISSING_PRICE_SESSION"
    assert "2024-02-07" in row["label_error"]
    assert math.isnan(row["h1_gross_return"])


def test_labels_refuse_unapproved_adjustment_audit() -> None:
    with pytest.raises(OutcomeLabelError, match="audit"):
        materialize_outcomes(
            _decisions(),
            prices={"FPT": _prices()},
            adjustment_audit={"approved_for_outcome_labels": False},
        )
