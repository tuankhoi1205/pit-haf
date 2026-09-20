from datetime import date
from pathlib import Path

import pytest

from pit_haf.data.vn30_universe import (
    Vn30UniverseError,
    active_members,
    historical_union,
    load_membership_history,
    review_periods,
)

MANIFEST = Path("data/universe/vn30_membership_history.csv")


def test_checked_in_history_has_eight_complete_review_periods() -> None:
    records = load_membership_history(MANIFEST)
    periods = review_periods(records)

    assert len(records) == 240
    assert len(periods) == 8
    assert all(len(period.members) == 30 for period in periods)
    assert len(historical_union(records)) == 36


def test_announced_replacements_are_preserved() -> None:
    periods = {
        period.review_period: set(period.members)
        for period in review_periods(load_membership_history(MANIFEST))
    }

    expected_changes = {
        ("2022-01", "2022-07"): ({"VIB"}, {"PNJ"}),
        ("2022-07", "2023-01"): ({"BCM"}, {"KDH"}),
        ("2023-01", "2023-07"): ({"SHB", "SSB"}, {"NVL", "PDR"}),
        ("2023-07", "2024-01"): (set(), set()),
        ("2024-01", "2024-07"): (set(), set()),
        ("2024-07", "2025-01"): ({"LPB"}, {"POW"}),
        ("2025-01", "2025-07"): ({"DGC"}, {"BVH"}),
    }
    for (before, after), (added, removed) in expected_changes.items():
        assert periods[after] - periods[before] == added
        assert periods[before] - periods[after] == removed


def test_membership_lookup_obeys_effective_periods() -> None:
    records = load_membership_history(MANIFEST)

    assert "PNJ" in active_members(records, date(2022, 2, 7))
    assert "VIB" not in active_members(records, "2022-07-29")
    assert "VIB" in active_members(records, "2022-08-01")
    assert "PNJ" not in active_members(records, "2022-08-01")
    assert "DGC" in active_members(records, "2025-08-04")
    assert "BVH" not in active_members(records, "2025-08-04")


def test_non_trading_gap_is_not_silently_assigned() -> None:
    records = load_membership_history(MANIFEST)

    with pytest.raises(Vn30UniverseError, match="found 0"):
        active_members(records, "2024-08-03")
