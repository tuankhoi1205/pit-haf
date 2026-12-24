"""Proposal P7 of doc 69: the registered timing portfolio with exchange frictions (exploratory).

The registered simulation buys any fraction of a share at the open and always sells at the close.
This module replays the same 1/N policy on the runs of a sealed evaluation with what that leaves
out: lots of 100 shares, the daily price limit, tick slippage and a volume cap, for several capital
sizes. It calls no model and changes no run.

- Entry: no fill when the open is at the ceiling; otherwise open plus slippage ticks (capped at the
  ceiling), whole lots, at most the participation cap of the session's volume.
- Exit: close minus slippage ticks (not below the floor); a close at the floor cannot be sold, so
  the sale waits for the next close, for a limited number of sessions.
- With every friction off the module must reproduce the sealed evaluation's net return of every
  arm, or it writes nothing.

Written after the test results were read: descriptive only, never a registered endpoint.
"""

import argparse
import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path

from pit_haf.data.hub import file_sha
from pit_haf.research import final_evaluation as fe
from pit_haf.research import final_evaluation_v11 as ev11
from pit_haf.research import final_evidence
from pit_haf.research import final_market as transport
from pit_haf.research import final_pipeline as fp
from pit_haf.research import structured_coverage as archive

CONFIG = "configs/final_portfolio_frictions_v1_0.json"
NAMESPACE = "final-portfolio-frictions"
EVALUATIONS = "final-evaluations-v11"
STATUS = "exploratory_post_hoc_not_a_registered_endpoint"
FIELDS = ("open", "high", "low", "close", "reference", "volume")


def tick(price, rules):
    """Tick size of the price band; rules["ticks"] lists [band start, tick] in rising order."""
    return [size for start, size in rules["ticks"] if price >= start][-1]


def limits(reference, rules):
    """(floor, ceiling) of a session: the reference price moved by the limit, rounded inward."""
    pct = rules["limit_percent"]
    up, down = reference * (100 + pct) // 100, -(-reference * (100 - pct) // 100)
    step_up, step_down = tick(up, rules), tick(down, rules)
    return -(-down // step_down) * step_down, up // step_up * step_up


def rule_fit(bars, rules):
    """How well the assumed exchange rules describe the stored bars."""
    inside = on_tick = 0
    for bar in bars.values():
        floor, ceiling = limits(bar["reference"], rules)
        inside += floor <= bar["low"] and bar["high"] <= ceiling
        on_tick += all(bar[k] % tick(bar[k], rules) == 0 for k in ("open", "high", "low", "close"))
    return {"bars": len(bars), "inside_limits": inside, "on_tick": on_tick}


def sell(ticker, sessions, bars, *, slip, rules):
    """(price, sessions waited): the first close above the floor, or the last session's close."""
    seen = [(k, bars[(ticker, s)]) for k, s in enumerate(sessions) if (ticker, s) in bars]
    for waited, bar in seen:
        floor = limits(bar["reference"], rules)[0]
        if bar["close"] > floor or waited == seen[-1][0]:
            return max(bar["close"] - slip * tick(bar["close"], rules), floor), waited
    raise ValueError("No bar to sell " + ticker)


def simulate(months, bars, calendar, *, capital, slip, rules, fee, tax, cap=None, delay=0):
    """months: [(window, slots, tickers answered UP)] in time order; bars[(ticker, session)].

    rules None is the registered policy: any fraction of a share, no limit, no slippage.
    """
    nav, count, peak = float(capital), Counter(), 0.0
    for window, slots, ups in months:
        cash, slot, held = nav, nav / slots, []
        for ticker in ups:
            bar = bars[(ticker, window[0])]
            price, shares = bar["open"], slot / (bar["open"] * (1 + fee))
            if rules:
                ceiling, lot = limits(bar["reference"], rules)[1], rules["lot_shares"]
                if price >= ceiling:
                    count["buys_not_filled_at_ceiling"] += 1
                    continue
                price = min(price + slip * tick(price, rules), ceiling)
                wanted = slot / (price * (1 + fee)) // lot * lot
                shares = min(wanted, bar["volume"] * cap // lot * lot)
                count["buys_cut_by_volume_cap"] += shares < wanted
                if not shares:
                    count["buys_below_one_lot"] += 1
                    continue
                peak = max(peak, shares / bar["volume"])
            cash -= shares * price * (1 + fee)
            held.append((ticker, shares))
            count["buys"] += 1
        last = calendar.index(window[-1])
        for ticker, shares in held:
            price, waited = bars[(ticker, window[-1])]["close"], 0
            if rules:
                tries = calendar[last : last + 1 + delay]
                price, waited = sell(ticker, tries, bars, slip=slip, rules=rules)
            count["sales_delayed_by_floor"] += waited > 0
            cash += shares * price * (1 - fee - tax)
        nav = cash
    return {"total_return": nav / capital - 1, "largest_buy_share_of_volume": peak, **count}


def plans(rows, arms):
    """Per arm, the registered monthly plan: (label window, slots, tickers answered UP)."""
    months = defaultdict(list)
    for r in rows:
        months[r["month"]].append(r)
    ordered = [months[m] for m in sorted(months)]
    return {
        arm: [(g[0]["label_window"], len(g), [r["ticker"] for r in g
               if r["arms"].get(arm, {}).get("direction") == "UP"]) for g in ordered]
        for arm in arms
    }  # fmt: skip


def analyse(rows, bars, calendar, registered, config, *, fee, tax):
    """Every arm on the friction grid; refuses when the registered number is not reproduced."""
    rules, out = config["market_rules"], {}
    for arm, months in plans(rows, sorted(registered)).items():
        base = simulate(months, bars, calendar, capital=1, slip=0, rules=None, fee=fee, tax=tax)
        if abs(base["total_return"] - registered[arm]) > 1e-9:
            raise ValueError("Registered portfolio return not reproduced for " + arm)
        out[arm] = {"registered_total_return": registered[arm], "grid": [
            {"capital_vnd": capital, "slippage_ticks": slip,
             **simulate(months, bars, calendar, capital=capital, slip=slip, rules=rules, fee=fee,
                        tax=tax, cap=config["participation_cap"], delay=config["delay_sessions"])}
            for capital in config["capital_vnd"] for slip in config["slippage_ticks"]]}  # fmt: skip
    return out


def load_bars(panel):
    bars = {}
    for code, items in final_evidence.load_bars((panel / "bars.csv").read_bytes()).items():
        for r in items:
            if not r["quarantine"] and r["reference"]:
                bars[(code, r["session"])] = {k: int(float(r[k])) for k in FIELDS}
    return bars


def build(root, evaluation, *, config_bytes=None):
    root = root.resolve()
    raw = config_bytes if config_bytes is not None else (root / CONFIG).read_bytes()
    config = json.loads(raw)
    source = fp.output_base(root, EVALUATIONS) / evaluation
    if not transport.RUN.fullmatch(evaluation) or source.resolve() != source:
        raise ValueError("Invalid evaluation ID")
    if transport.decode((source / "integrity.json").read_bytes())["files"] != archive.files(source):
        raise ValueError("Evaluation files differ from their seal")
    runs = transport.decode((source / "manifest.json").read_bytes())["runs"]
    rows, pin = ev11.load_rows(root, list(runs))  # checks every run against its own seal
    if any(file_sha(fp.output_base(root, fp.NAMESPACE) / r / "integrity.json") != s
           for r, s in runs.items()):  # fmt: skip
        raise ValueError("A run differs from the seal the evaluation recorded")
    q4 = fe.q4(fe.q4_rows(root, pin))["predictions"]
    for r in rows:
        r["arms"]["Q4_logistic_price"] = {"direction": q4.get(r["sample_id"], "ABSTAIN")}
    panel = fp.sealed(root, pin)
    bars, calendar = load_bars(panel), transport.decode((panel / "calendar.json").read_bytes())
    costs = json.loads((source / "config.json").read_bytes())["costs"]
    fee, tax = costs["brokerage_bps_per_side"] / 1e4, costs["sell_tax_bps"] / 1e4
    stored = transport.decode((source / "evaluation.json").read_bytes())["splits"]
    splits = {}
    for split, part in stored.items():
        registered = {a: m["total_return"] for a, m in part["portfolio"]["arms"].items()
                      if "gross_total_return" in m}  # fmt: skip
        subset = [r for r in rows if r["split"] == split]
        splits[split] = {
            "first_session": part["portfolio"]["first_session"],
            "last_session": part["portfolio"]["last_session"],
            "benchmarks": {a: m.get("total_return") for a, m in part["portfolio"]["arms"].items()
                           if "gross_total_return" not in m},
            "arms": analyse(subset, bars, calendar, registered, config, fee=fee, tax=tax),
        }  # fmt: skip
    result = {
        "status": STATUS,
        "note": "Proposal P7 of doc 69, written after the test results were seen; descriptive only.",
        "evaluation": evaluation,
        "costs": costs,
        "rule_fit": rule_fit(bars, config["market_rules"]),
        "splits": splits,
    }
    folder = transport.new_folder(root, NAMESPACE)
    transport.dump(folder / "analysis.json", result)
    (folder / "config.json").write_bytes(raw)
    (folder / "final_portfolio_frictions.py").write_bytes(Path(__file__).read_bytes())
    transport.dump(folder / "manifest.json", {
        "evaluation": evaluation, "evaluation_seal_sha256": file_sha(source / "integrity.json"),
        "config_sha256": hashlib.sha256(raw).hexdigest(), "code_sha256": file_sha(Path(__file__)),
        "result_sha256": hashlib.sha256(json.dumps(result, sort_keys=True).encode()).hexdigest(),
    })  # fmt: skip
    archive.seal(folder)
    return folder, result


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--root", type=Path, default=Path("."))
    cli.add_argument("--evaluation", required=True, help="sealed final-evaluations-v11 run ID")
    args = cli.parse_args()
    folder, result = build(args.root, args.evaluation)
    print(json.dumps({"path": str(folder), "rule_fit": result["rule_fit"]}, ensure_ascii=False))


if __name__ == "__main__":
    main()
