from pathlib import Path

import pandas as pd

from pit_haf.evaluation.price_adjustment_audit import audit_adjustment_cases


def _case() -> pd.DataFrame:
    return pd.DataFrame(
        [
            {
                "ticker": "FPT",
                "event_label": "15% share issue",
                "ex_date": "2024-06-12",
                "record_date": "2024-06-13",
                "share_ratio": 0.15,
                "official_source_url": "https://example.test/official.pdf",
            }
        ]
    )


def _write_prices(cache_dir: Path, event_open: float) -> None:
    cache_dir.mkdir()
    pd.DataFrame(
        {
            "session_date": ["2024-06-11", "2024-06-12"],
            "open": [100.0, event_open],
            "close": [100.0, event_open],
        }
    ).to_csv(cache_dir / "FPT.csv.gz", index=False)


def test_adjustment_audit_confirms_continuous_ex_right_series(tmp_path: Path) -> None:
    cache_dir = tmp_path / "cache"
    _write_prices(cache_dir, event_open=99.0)

    result = audit_adjustment_cases(_case(), cache_dir=cache_dir)

    assert result["approved_for_outcome_labels"] is True
    assert result["passed_case_count"] == 1
    assert result["cases"][0]["theoretical_unadjusted_share_drop_pct"] < -13


def test_adjustment_audit_rejects_unadjusted_ex_right_drop(tmp_path: Path) -> None:
    cache_dir = tmp_path / "cache"
    _write_prices(cache_dir, event_open=86.0)

    result = audit_adjustment_cases(_case(), cache_dir=cache_dir)

    assert result["approved_for_outcome_labels"] is False
    assert result["conclusion"] == "adjustment_not_confirmed"
