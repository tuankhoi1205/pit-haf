"""Final evaluation v1.1: portfolio policy, calibration, abstention threshold, horizons, latency."""

from datetime import date

import pytest

from pit_haf.research import final_evaluation_v11 as ev11


def test_timing_portfolio_matches_a_hand_computed_trade_with_costs():
    prices = {("A", "d1"): (100.0, 110.0), ("A", "d2"): (100.0, 121.0), ("B", "d1"): (50.0, 40.0),
              ("B", "d2"): (50.0, 30.0)}  # fmt: skip
    months = [(["d1", "d2"], 2, ["A"])]
    out = ev11.timing_portfolio(
        months, prices, ["d1", "d2", "d3"], fee=0.001, tax=0.001, annualization=252
    )
    shares = 0.5 / (100 * 1.001)
    nav = 0.5 + shares * 121 * 0.998
    assert out["total_return"] == pytest.approx(nav - 1)
    assert out["trades"] == 1 and out["max_drawdown"] == 0 and out["sessions"] == 3
    marks = [1.0, 0.5 + shares * 110, nav, nav]
    assert out["turnover"] == pytest.approx((shares * 100 + shares * 121) / (sum(marks) / 4))
    gross = ev11.timing_portfolio(
        months, prices, ["d1", "d2", "d3"], fee=0, tax=0, annualization=252
    )
    assert gross["total_return"] == pytest.approx(0.105)
    cash = ev11.timing_portfolio([(["d1", "d2"], 2, [])], prices, ["d1", "d2"], fee=0.001, tax=0.001,
                                 annualization=252)  # fmt: skip
    assert cash["total_return"] == 0 and cash["sharpe"] is None and cash["turnover"] == 0


def test_nav_metrics_drawdown_and_buy_hold_carry_forward():
    out = ev11.nav_metrics([1.0, 1.2, 0.9, 1.0], traded=0.0, annualization=252)
    assert out["max_drawdown"] == pytest.approx(0.25) and out["total_return"] == pytest.approx(0)
    prices = {("A", "d1"): (10.0, 11.0), ("A", "d3"): (12.0, 12.0), ("B", "d2"): (5.0, 5.0)}
    held = ev11.buy_hold(["A", "B"], prices, ["d1", "d2", "d3"], fee=0, tax=0, annualization=252)
    assert held["tickers"] == 1 and held["left_out"] == ["B"]
    assert held["total_return"] == pytest.approx(0.2)
    index = ev11.index_return({("X", "d1"): (100.0, 101.0), ("X", "d3"): (99.0, 98.0)}, "X",
                              ["d1", "d2", "d3"], 252)  # fmt: skip
    assert index["total_return"] == pytest.approx(-0.02)


def arm(direction, confidence):
    return {"direction": direction, "confidence": confidence, "claims": []}


def test_calibration_uses_the_probability_of_up():
    rows = [{"label": "UP", "arms": {"X": arm("UP", 0.8)}},
            {"label": "UP", "arms": {"X": arm("DOWN", 0.7)}},
            {"label": "DOWN", "arms": {"X": {"direction": "ABSTAIN", "confidence": None}}}]  # fmt: skip
    out = ev11.calibration(rows, "X", bins=10)
    assert out["n"] == 2 and out["brier"] == pytest.approx((0.04 + 0.49) / 2)
    assert out["ece"] == pytest.approx(0.5 * 0.2 + 0.5 * 0.7)


def test_threshold_is_chosen_on_validation_with_minimum_coverage_and_lowest_tie():
    rows = [{"label": "UP", "arms": {"X": arm("UP", 0.9)}},
            {"label": "DOWN", "arms": {"X": arm("DOWN", 0.9)}},
            {"label": "DOWN", "arms": {"X": arm("UP", 0.6)}},
            {"label": "UP", "arms": {"X": arm("DOWN", 0.6)}}]  # fmt: skip
    best = ev11.choose_threshold(rows, "X", 0.5)
    assert best == {"threshold": 0.9, "validation_macro_f1": 1.0, "validation_coverage": 0.5}
    assert ev11.choose_threshold(rows, "X", 0.75)["threshold"] == 0.0
    assert ev11.choose_threshold(rows, "Y", 0.5) is None
    assert ev11.thresholded(arm("UP", 0.6), 0.9)["abstain_reason"] == "low_confidence"
    assert ev11.thresholded(arm("UP", 0.9), 0.9)["direction"] == "UP"


def test_horizon_label_keeps_every_unavailable_reason():
    d = [date(2024, 1, k) for k in range(2, 8)]
    bars = {x: {"open": "10", "close": "11"} for x in d}
    rules = {"quarantined": set(), "ex_dates": [], "later_starts": []}
    assert ev11.horizon_label(bars, d[:1], **rules) == {"status": "available", "label": "UP"}
    assert ev11.horizon_label(bars, None, **rules)["status"] == "fewer_sessions_than_horizon"
    assert (
        ev11.horizon_label(bars, d[:3], **{**rules, "later_starts": [d[2]]})["status"]
        == "purged_label_crosses_split"
    )
    assert (
        ev11.horizon_label(bars, d[:3], **{**rules, "quarantined": {d[1]}})["status"]
        == "missing_or_quarantined_bar_in_window"
    )
    assert (
        ev11.horizon_label(bars, d[:3], **{**rules, "ex_dates": [d[2]]})["status"]
        == "corporate_action_ex_date_in_window"
    )
    flat = {x: {"open": "10", "close": "10"} for x in d}
    assert ev11.horizon_label(flat, d[:2], **rules)["label"] == "DOWN"
    zero = {x: {"open": "0", "close": "10"} for x in d}
    assert ev11.horizon_label(zero, d[:2], **rules)["status"] == "non_positive_entry_price"  # fmt: skip


def test_system_metrics_exclude_sleep_affected_calls_and_count_reuse():
    records = {("r", "a"): {"status": "schema_valid", "wall_seconds": 10.0, "model_seconds": 9.5,
                            "prompt_tokens": 100, "output_tokens": 50},
               ("r", "b"): {"status": "schema_valid", "wall_seconds": 50000.0, "model_seconds": 20.0,
                            "prompt_tokens": 100, "output_tokens": 50},
               ("r", "c"): {"status": "length_limit", "wall_seconds": 30.0, "model_seconds": 29.0,
                            "prompt_tokens": 100, "output_tokens": 512}}  # fmt: skip
    rows = [{"run": "r", "arms": {"X": {}}, "calls": [{"arm": "X", "key": "a", "reused_in_run": False},
                                                      {"arm": "X", "key": "c", "reused_in_run": True}]},
            {"run": "r", "arms": {"X": {}}, "calls": [{"arm": "X", "key": "b", "reused_in_run": False}]}]  # fmt: skip
    out = ev11.system_metrics(rows, "X", records, slack=60)
    assert out["samples"] == 2 and out["calls_per_sample"] == 1.5
    assert out["new_model_calls"] == 2 and out["reused_calls"] == 1 and out["failed_calls"] == 1
    assert out["calls_excluded_from_latency"] == 1 and out["samples_excluded_from_latency"] == 1
    assert out["sample_seconds_p50"] == 40.0 and out["call_seconds_p95"] == 30.0
    assert ev11.nearest_rank(list(range(1, 21)), 0.95) == 19
    assert ev11.nearest_rank(list(range(1, 21)), 0.5) == 10


def test_rq3_stays_pending_without_scores_and_needs_the_test_split(tmp_path):
    primary = {"splits": {"development": {"endpoints": {}}}}
    assert ev11.with_rq3(tmp_path, primary, None) == {"status": "pending_human_labels"}
    with pytest.raises(ValueError, match="test split"):
        ev11.with_rq3(tmp_path, primary, "20261130T000000Z-00000000")


def test_a_sleep_counted_by_the_runtime_clock_is_caught_by_the_decoding_rate():
    slept = {"wall_seconds": 51309.4, "model_seconds": 51296.3, "output_tokens": 332,
             "decode_seconds": 51302.3}  # fmt: skip
    normal = {
        "wall_seconds": 25.0,
        "model_seconds": 24.9,
        "output_tokens": 349,
        "decode_seconds": 23.7,
    }
    assert ev11.suspended(slept, 60, None) is False
    assert ev11.suspended(slept, 60, 5) is True and ev11.suspended(normal, 60, 5) is False
    assert ev11.suspended({**normal, "wall_seconds": 200.0}, 60, 5) is True
    assert ev11.suspended({**normal, "wall_seconds": None}, 60, 5) is True
    rows = [
        {"run": "r", "arms": {"X": {}}, "calls": [{"arm": "X", "key": "s", "reused_in_run": False}]}
    ]
    records = {("r", "s"): {**slept, "status": "schema_valid", "prompt_tokens": 1}}
    out = ev11.system_metrics(rows, "X", records, 60, 5)
    assert out["calls_excluded_from_latency"] == 1 and out["call_seconds_p50"] is None
