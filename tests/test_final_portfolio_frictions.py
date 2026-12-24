"""Synthetic prices only; no sealed run, no model."""

import random

import pytest

from pit_haf.research import final_evaluation_v11 as ev11
from pit_haf.research import final_portfolio_frictions as pf

RULES = {"lot_shares": 100, "limit_percent": 7, "ticks": [[0, 10], [10000, 50], [50000, 100]]}
DAYS = ["d1", "d2", "d3", "d4"]
COSTS = {"fee": 0.0015, "tax": 0.001}


def bar(open_, close, reference=None, volume=1_000_000):
    reference = reference or open_
    return {"open": open_, "high": max(open_, close), "low": min(open_, close), "close": close,
            "reference": reference, "volume": volume}  # fmt: skip


def run(bars, *, capital=10_000_000, slip=0, slots=1, window=("d1", "d2"), cap=0.1, delay=2):
    return pf.simulate([(list(window), slots, ["A"])], bars, DAYS, capital=capital, slip=slip,
                       rules=RULES, cap=cap, delay=delay, **COSTS)  # fmt: skip


def test_ticks_and_limits_follow_the_price_band():
    assert [pf.tick(p, RULES) for p in (9990, 10000, 49950, 50000)] == [10, 50, 50, 100]
    assert pf.limits(102100, RULES) == (95000, 109200)
    assert pf.limits(49000, RULES) == (45600, 52400)  # the ceiling sits in the next band
    assert pf.limits(9500, RULES) == (8840, 10150)


def test_no_friction_reproduces_the_registered_simulation():
    rng, sessions, prices, bars = random.Random(7), [f"s{i:02d}" for i in range(12)], {}, {}
    for t in "ABC":
        for s in sessions:
            o, c = rng.randint(20, 90) * 1000, rng.randint(20, 90) * 1000
            prices[(t, s)], bars[(t, s)] = (float(o), float(c)), bar(o, c)
    months = [(sessions[0:5], 3, ["A", "C"]), (sessions[6:11], 3, ["B"])]
    old = ev11.timing_portfolio(months, prices, sessions, annualization=252, **COSTS)
    new = pf.simulate(months, bars, sessions, capital=1, slip=0, rules=None, **COSTS)
    assert new["total_return"] == pytest.approx(old["total_return"], abs=1e-12)
    assert new["buys"] == old["trades"] == 3


def test_whole_lots_leave_cash_and_a_small_slot_buys_nothing():
    bars = {("A", "d1"): bar(30000, 30000), ("A", "d2"): bar(30000, 33000, 31000)}
    full = run(bars)  # 10 million buys 300 shares, not 332.8
    cost, back = 300 * 30000 * 1.0015, 300 * 33000 * (1 - 0.0025)
    assert full["total_return"] == pytest.approx((10_000_000 - cost + back) / 10_000_000 - 1)
    small = run(bars, capital=2_000_000)
    assert small["total_return"] == 0 and small["buys_below_one_lot"] == 1 and "buys" not in small


def test_an_open_at_the_ceiling_is_not_bought():
    bars = {("A", "d1"): bar(32100, 32100, 30000), ("A", "d2"): bar(32100, 34000, 32100)}
    out = run(bars)
    assert out["buys_not_filled_at_ceiling"] == 1 and out["total_return"] == 0


def test_slippage_moves_by_ticks_but_stays_inside_the_limits():
    bars = {("A", "d1"): bar(32050, 32050, 30000), ("A", "d2"): bar(30000, 27950, 30000)}
    out = run(bars, slip=2)  # buy capped at the 32,100 ceiling, sell held at the 27,900 floor
    cost, back = 300 * 32100 * 1.0015, 300 * 27900 * (1 - 0.0025)
    assert out["total_return"] == pytest.approx((10_000_000 - cost + back) / 10_000_000 - 1)


def test_a_close_at_the_floor_waits_for_the_next_session():
    bars = {("A", "d1"): bar(30000, 30000), ("A", "d2"): bar(29000, 27900, 30000),
            ("A", "d3"): bar(27000, 25950, 27900), ("A", "d4"): bar(26000, 26500, 25950)}  # fmt: skip
    out = run(bars)
    assert out["sales_delayed_by_floor"] == 1
    assert out["total_return"] == pytest.approx((10_000_000 - 300 * 30000 * 1.0015 + 300 * 26500 * 0.9975) / 10_000_000 - 1)  # fmt: skip
    forced = run(bars, delay=1)  # still at the floor on the last allowed session: sold there
    assert forced["total_return"] == pytest.approx((10_000_000 - 300 * 30000 * 1.0015 + 300 * 25950 * 0.9975) / 10_000_000 - 1)  # fmt: skip


def test_the_volume_cap_cuts_a_large_order():
    bars = {("A", "d1"): bar(30000, 30000, volume=2500), ("A", "d2"): bar(30000, 30000)}
    out = run(bars)  # 10% of 2,500 shares is 250, so 200 shares in whole lots
    assert out["buys_cut_by_volume_cap"] == 1 and out["largest_buy_share_of_volume"] == 200 / 2500


def test_rule_fit_counts_bars_inside_limits_and_on_tick():
    bars = {1: bar(30000, 32100, 30000), 2: bar(30000, 32200, 30000), 3: bar(30010, 30000, 30000)}
    assert pf.rule_fit(bars, RULES) == {"bars": 3, "inside_limits": 2, "on_tick": 2}


def test_analysis_refuses_a_registered_number_it_cannot_reproduce():
    rows = [{"month": "m", "ticker": "A", "label_window": ["d1", "d2"], "arms": {"X": {"direction": "UP"}}}]  # fmt: skip
    bars = {("A", "d1"): bar(30000, 30000), ("A", "d2"): bar(30000, 33000, 31000)}
    config = {"market_rules": RULES, "capital_vnd": [10_000_000], "slippage_ticks": [0, 1],
              "participation_cap": 0.1, "delay_sessions": 2}  # fmt: skip
    true = 33000 * (1 - 0.0025) / (30000 * 1.0015) - 1
    out = pf.analyse(rows, bars, DAYS, {"X": true}, config, **COSTS)
    assert [g["slippage_ticks"] for g in out["X"]["grid"]] == [0, 1]
    assert out["X"]["grid"][1]["total_return"] < out["X"]["grid"][0]["total_return"] < true
    with pytest.raises(ValueError, match="not reproduced"):
        pf.analyse(rows, bars, DAYS, {"X": true + 1e-6}, config, **COSTS)
