"""Final protocol evaluation v1.1: the v1.0 endpoints plus the registered secondary metrics.

The primary endpoints are computed by ``final_evaluation`` v1.0 unchanged. This module adds the
secondary metrics of the final protocol, with the choices of ``configs/final_evaluation_v1_1.json``
registered before any validation or test run:

- the long-only policy for every predicting arm (UP opens a 1/N slot at the s0 open and exits
  at the s4 close; DOWN and ABSTAIN hold cash), with Q0 equal-weight buy-and-hold and Q2
  VNINDEX price return as comparators: net and gross return, Sharpe, max drawdown, turnover;
- Brier score and ECE of the stated confidence;
- latency p50/p95, calls, reuse, tokens and failures per arm from the stored call records;
- the low-confidence abstention threshold per LLM arm, chosen on validation only and applied
  as a secondary selective analysis;
- D2 metric inflation over L1, and the 1- and 20-session robustness horizons on the same
  predictions.

With ``--claim-scores`` on the test split, RQ3 comes from the sealed human claim scores of
``final_claim_labels`` and Holm runs over the three primary endpoints.
"""

import argparse
import hashlib
import json
import math
from collections import defaultdict
from datetime import date
from decimal import Decimal
from pathlib import Path

from pit_haf.data.hub import file_sha
from pit_haf.research import final_claim_labels as cl
from pit_haf.research import final_evaluation as fe
from pit_haf.research import final_evidence as ev
from pit_haf.research import final_market as transport
from pit_haf.research import final_pipeline as fp
from pit_haf.research import final_protocol
from pit_haf.research import structured_coverage as archive
from pit_haf.research.calendar_audit import output_base

PROFILE = "configs/final_evaluation_v1_2.json"
NAMESPACE = "final-evaluations-v11"
CLASSES = fe.CLASSES
decode = transport.decode


# --- calibration and percentiles -------------------------------------------------------------


def p_up(output):
    if output.get("direction") not in CLASSES or output.get("confidence") is None:
        return None
    c = float(output["confidence"])
    return c if output["direction"] == "UP" else 1 - c


def calibration(rows, arm, bins):
    points = [(p_up(r["arms"][arm]), r["label"] == "UP") for r in rows if arm in r["arms"]]
    points = [(p, y) for p, y in points if p is not None]
    if not points:
        return {"n": 0, "brier": None, "ece": None}
    brier = sum((p - y) ** 2 for p, y in points) / len(points)
    grouped = defaultdict(list)
    for p, y in points:
        grouped[min(int(p * bins), bins - 1)].append((p, y))
    ece = sum(
        len(g) / len(points) * abs(sum(y for _, y in g) / len(g) - sum(p for p, _ in g) / len(g))
        for g in grouped.values()
    )
    distinct = sorted({round(p, 6) for p, _ in points})
    return {"n": len(points), "brier": brier, "ece": ece, "distinct_p_up": len(distinct)}


def nearest_rank(values, q):
    if not values:
        return None
    ordered = sorted(values)
    return ordered[max(0, math.ceil(q * len(ordered)) - 1)]


# --- portfolio ------------------------------------------------------------------------------


def nav_metrics(navs, traded, annualization):
    """navs: NAV per session with the starting value first; traded: two-sided notional."""
    returns = [navs[i] / navs[i - 1] - 1 for i in range(1, len(navs))]
    mean = sum(returns) / len(returns) if returns else None
    sd = (
        math.sqrt(sum((r - mean) ** 2 for r in returns) / (len(returns) - 1))
        if len(returns) >= 2
        else None
    )
    peak, drawdown = navs[0], 0.0
    for value in navs:
        peak = max(peak, value)
        drawdown = max(drawdown, 1 - value / peak)
    return {
        "sessions": len(returns),
        "total_return": navs[-1] / navs[0] - 1,
        "sharpe": mean / sd * math.sqrt(annualization) if sd else None,
        "max_drawdown": drawdown,
        "turnover": traded / (sum(navs) / len(navs)),
    }


def timing_portfolio(months, prices, sessions, *, fee, tax, annualization):
    """Long-only 1/N policy; months: [(window, slots, tickers predicted UP)] in time order.

    prices maps (ticker, session) to (open, close); sessions lists every calendar session from
    the first window's s0 to the last window's s4. NAV is flat (cash) outside windows.
    """
    nav, traded, trades = 1.0, 0.0, 0
    marks = {}
    for window, slots, ups in months:
        cash, holdings = nav, []
        for ticker in ups:
            slot = nav / slots
            shares = slot / (prices[(ticker, window[0])][0] * (1 + fee))
            cash -= slot
            traded += shares * prices[(ticker, window[0])][0]
            holdings.append((ticker, shares))
            trades += 1
        for k, session in enumerate(window):
            if k < len(window) - 1:
                marks[session] = cash + sum(s * prices[(t, session)][1] for t, s in holdings)
            else:
                gross = sum(s * prices[(t, session)][1] for t, s in holdings)
                traded += gross
                nav = cash + gross * (1 - fee - tax)
                marks[session] = nav
    navs, current = [1.0], 1.0
    for session in sessions:
        current = marks.get(session, current)
        navs.append(current)
    return {**nav_metrics(navs, traded, annualization), "trades": trades}


def buy_hold(tickers, prices, sessions, *, fee, tax, annualization):
    """Equal weight at the first session's open, held to the last session's close.

    prices maps (ticker, session) to (open, close) or is missing; missing marks carry the last
    valid close. A ticker without an entry open is left out and reported.
    """
    entered = [t for t in tickers if prices.get((t, sessions[0])) is not None]
    if not entered:
        return {"status": "no_entry_prices"}
    shares = {t: (1 / len(entered)) / (prices[(t, sessions[0])][0] * (1 + fee)) for t in entered}
    last = {t: prices[(t, sessions[0])][0] for t in entered}
    navs, traded = [1.0], sum(shares[t] * last[t] for t in entered)
    for k, session in enumerate(sessions):
        for t in entered:
            if prices.get((t, session)) is not None:
                last[t] = prices[(t, session)][1]
        value = sum(shares[t] * last[t] for t in entered)
        if k == len(sessions) - 1:
            traded += value
            value *= 1 - fee - tax
        navs.append(value)
    return {
        **nav_metrics(navs, traded, annualization),
        "tickers": len(entered),
        "left_out": sorted(set(tickers) - set(entered)),
    }


def index_return(prices, code, sessions, annualization):
    """Price return from the first session's open; a missing mark carries the last close."""
    navs, entry = [1.0], prices[(code, sessions[0])][0]
    last = entry
    for session in sessions:
        if prices.get((code, session)) is not None:
            last = prices[(code, session)][1]
        navs.append(last / entry)
    return nav_metrics(navs, 0.0, annualization)


# --- abstention threshold -------------------------------------------------------------------


def choose_threshold(rows, arm, minimum_coverage):
    """Highest Macro-F1 on answered samples with coverage >= minimum; ties keep the lowest."""
    outputs = [(r["arms"][arm], r["label"]) for r in rows if arm in r["arms"]]
    if not outputs:
        return None
    candidates = {0.0} | {
        float(o["confidence"])
        for o, _ in outputs
        if o["direction"] in CLASSES and o.get("confidence") is not None
    }
    best = None
    for t in sorted(candidates):
        answered = [
            (o["direction"], y)
            for o, y in outputs
            if o["direction"] in CLASSES and float(o.get("confidence") or 0) >= t
        ]
        coverage = len(answered) / len(outputs)
        score = fe.classification(answered)["macro_f1"]
        if coverage < minimum_coverage or score is None:
            continue
        if best is None or score > best["validation_macro_f1"] + 1e-12:
            best = {"threshold": t, "validation_macro_f1": score, "validation_coverage": coverage}
    return best


def thresholded(output, threshold):
    if output["direction"] in CLASSES and float(output.get("confidence") or 0) < threshold:
        return {**output, "direction": "ABSTAIN", "abstain_reason": "low_confidence"}
    return output


# --- robustness horizons --------------------------------------------------------------------


def horizon_label(ticker_bars, window, *, quarantined, ex_dates, later_starts):
    """Same rules as the 5-session label at another horizon; every unavailable case keeps a reason."""
    if window is None:
        return {"status": "fewer_sessions_than_horizon", "label": None}
    if any(window[-1] >= start for start in later_starts):
        return {"status": "purged_label_crosses_split", "label": None}
    if any(d not in ticker_bars or d in quarantined for d in window):
        return {"status": "missing_or_quarantined_bar_in_window", "label": None}
    if any(window[0] <= d <= window[-1] for d in ex_dates):
        return {"status": "corporate_action_ex_date_in_window", "label": None}
    entry = Decimal(ticker_bars[window[0]]["open"])
    if entry <= 0:
        return {"status": "non_positive_entry_price", "label": None}
    value = Decimal(ticker_bars[window[-1]]["close"]) / entry - 1
    return {"status": "available", "label": "UP" if value > 0 else "DOWN"}


def horizon_labels(panel, rows, horizons):
    calendar = [date.fromisoformat(d) for d in decode((panel / "calendar.json").read_bytes())]
    exes = {
        t: [date.fromisoformat(w["ex_date"]) for w in ws]
        for t, ws in decode((panel / "ex_dates.json").read_bytes()).items()
    }
    bars = defaultdict(dict)
    for code, items in ev.load_bars((panel / "bars.csv").read_bytes()).items():
        for r in items:
            bars[code][date.fromisoformat(r["session"])] = r
    samples = decode((panel / "samples.json").read_bytes())
    first = {}
    for s in sorted(samples, key=lambda s: s["decision_session"]):
        first.setdefault(s["split"], date.fromisoformat(s["decision_session"]))
    order = sorted(first, key=first.get)
    out = {}
    for row in rows:
        decision = date.fromisoformat(row["decision_session"])
        later = [first[s] for s in order[order.index(row["split"]) + 1 :]]
        after = [d for d in calendar if d > decision]
        ticker = bars[row["ticker"]]
        quarantined = {d for d, r in ticker.items() if r["quarantine"]}
        out[row["sample_id"]] = {
            h: horizon_label(ticker, after[:h] if len(after) >= h else None, quarantined=quarantined,
                             ex_dates=exes.get(row["ticker"], []), later_starts=later)
            for h in horizons
        }  # fmt: skip
    return out


# --- runs and call records ------------------------------------------------------------------


def load_rows(root, runs):
    """One row per sample with its call log; every run must share panel, plan and prompts."""
    rows, bindings = {}, set()
    for run_id in runs:
        folder, _ = fe.sealed_run(root, run_id)
        manifest = decode((folder / "manifest.json").read_bytes())
        pin = fe.run_panel(folder)
        bindings.add((pin.run, manifest["plan_sha256"], manifest["prompt_sha256"]))
        labels = {
            s["sample_id"]: s for s in decode((fp.sealed(root, pin) / "samples.json").read_bytes())
        }
        for path in sorted((folder / "samples").glob("*.json")):
            result = decode(path.read_bytes())
            if result["sample_id"] in rows:
                raise ValueError("A sample appears in two evaluated runs")
            s = labels[result["sample_id"]]
            rows[result["sample_id"]] = {
                "sample_id": s["sample_id"], "ticker": s["ticker"], "month": s["month"],
                "split": s["split"], "label": s["label"], "label_window": s["label_window"],
                "decision_session": s["decision_session"], "run": run_id,
                "arms": result["arms"], "calls": result["calls"],
            }  # fmt: skip
    if len(bindings) != 1:
        raise ValueError("Evaluated runs must share one market panel, plan and prompt set")
    return [rows[k] for k in sorted(rows)], pin


def call_records(root, rows):
    records = {}
    for row in rows:
        folder = output_base(root, fp.NAMESPACE) / row["run"]
        for call in row["calls"]:
            key = (row["run"], call["key"])
            if key in records:
                continue
            result = decode((folder / "calls" / call["key"] / "result.json").read_bytes())
            usage = (result.get("attempts") or [{}])[-1].get("usage") or {}
            records[key] = {
                "status": result["status"],
                "wall_seconds": result.get("wall_seconds"),
                "model_seconds": usage["total_duration"] / 1e9 if usage.get("total_duration") else None,
                "prompt_tokens": usage.get("prompt_eval_count"),
                "output_tokens": usage.get("eval_count"),
                "decode_seconds": usage["eval_duration"] / 1e9 if usage.get("eval_duration") else None,
            }  # fmt: skip
    return records


def suspended(record, slack, minimum_rate):
    """A machine sleep inflates wall time; when the runtime's own clock also ran through it,
    the decoding rate collapses instead."""
    wall, model = record["wall_seconds"], record["model_seconds"]
    if wall is None or (model is not None and wall - model > slack):
        return True
    tokens, seconds = record.get("output_tokens"), record.get("decode_seconds")
    return bool(minimum_rate and tokens and seconds and tokens / seconds < minimum_rate)


def system_metrics(rows, arm, records, slack, minimum_rate=None):
    """Per-call and standalone per-sample cost; reused calls count for an arm run alone."""
    per_call, per_sample, excluded_calls, excluded_samples = [], [], 0, 0
    calls = new_calls = failed = prompt_tokens = output_tokens = 0
    seen = 0
    for row in rows:
        log = [c for c in row["calls"] if c["arm"] == arm]
        if arm not in row["arms"]:
            continue
        seen += 1
        calls += len(log)
        new_calls += sum(not c["reused_in_run"] for c in log)
        total, clean = 0.0, True
        for c in log:
            rec = records[(row["run"], c["key"])]
            failed += rec["status"] != "schema_valid"
            prompt_tokens += rec["prompt_tokens"] or 0
            output_tokens += rec["output_tokens"] or 0
            wall = rec["wall_seconds"]
            if suspended(rec, slack, minimum_rate):
                excluded_calls += 1
                clean = False
                continue
            per_call.append(wall)
            total += wall
        if log and clean:
            per_sample.append(total)
        elif log:
            excluded_samples += 1
    return {
        "samples": seen,
        "calls_per_sample": calls / seen if seen else None,
        "new_model_calls": new_calls,
        "reused_calls": calls - new_calls,
        "failed_calls": failed,
        "prompt_tokens_per_sample": prompt_tokens / seen if seen else None,
        "output_tokens_per_sample": output_tokens / seen if seen else None,
        "call_seconds_p50": nearest_rank(per_call, 0.5),
        "call_seconds_p95": nearest_rank(per_call, 0.95),
        "sample_seconds_p50": nearest_rank(per_sample, 0.5),
        "sample_seconds_p95": nearest_rank(per_sample, 0.95),
        "calls_excluded_from_latency": excluded_calls,
        "samples_excluded_from_latency": excluded_samples,
    }


# --- evaluation -----------------------------------------------------------------------------


def price_maps(panel):
    raw, adjusted = {}, {}
    for code, items in ev.load_bars((panel / "bars.csv").read_bytes()).items():
        for r in items:
            if r["quarantine"]:
                continue
            raw[(code, r["session"])] = (float(r["open"]), float(r["close"]))
            if r["adjusted_open"] and r["adjusted_close"]:
                adjusted[(code, r["session"])] = (
                    float(r["adjusted_open"]),
                    float(r["adjusted_close"]),
                )
    return raw, adjusted


def split_portfolios(subset, arms, calendar, raw, adjusted, tickers, config):
    costs, policy = config["costs"], config["portfolio"]
    fee, tax = costs["brokerage_bps_per_side"] / 1e4, costs["sell_tax_bps"] / 1e4
    annual = policy["annualization_sessions"]
    months = defaultdict(list)
    for r in subset:
        months[r["month"]].append(r)
    for group in months.values():
        if len({tuple(r["label_window"]) for r in group}) != 1:
            raise ValueError("Samples of one decision month must share the label window")
    ordered = [months[m] for m in sorted(months)]
    start, end = ordered[0][0]["label_window"][0], ordered[-1][0]["label_window"][-1]
    sessions = [d for d in calendar if start <= d <= end]
    out = {}
    for arm in arms:
        plan = [(g[0]["label_window"], len(g), [r["ticker"] for r in g
                 if r["arms"].get(arm, {}).get("direction") == "UP"]) for g in ordered]  # fmt: skip
        net = timing_portfolio(plan, raw, sessions, fee=fee, tax=tax, annualization=annual)
        gross = timing_portfolio(plan, raw, sessions, fee=0, tax=0, annualization=annual)
        out[arm] = {**net, "gross_total_return": gross["total_return"]}
    out["Q0_equal_weight_buy_hold"] = buy_hold(
        tickers, adjusted, sessions, fee=fee, tax=tax, annualization=annual
    )
    out["Q2_vnindex_price_return"] = index_return(raw, "VNINDEX", sessions, annual)
    return {"first_session": start, "last_session": end, "arms": out}


def check_test_lock(root, rows, config_raw, test_lock=fp.TEST_LOCK):
    """Test evaluation uses the locked evaluation config and exactly the locked validation runs.

    A registered variant names its own lock; runs evaluated together share one plan hash, so
    the lock's validation runs bind the test runs to the config that lock was written for.
    """
    lock_path = root / test_lock
    if not lock_path.exists():
        raise ValueError("Test outputs are evaluated only under the test lock")
    lock = decode(lock_path.read_bytes())
    if config_raw is None or hashlib.sha256(config_raw).hexdigest() != lock.get(
        "evaluation_config_sha256"
    ):
        raise ValueError("Test evaluation must use the evaluation config named in the test lock")
    used = sorted({r["run"] for r in rows if r["split"] == "validation"})
    if used != sorted(lock.get("validation_runs", {})):
        raise ValueError("Test evaluation must use exactly the validation runs of the test lock")


def evaluate(root, runs, config, *, resamples, seed, claim_scores=None, config_raw=None,
             test_lock=fp.TEST_LOCK):  # fmt: skip
    root = root.resolve()
    rows, panel_pin = load_rows(root, runs)
    splits = sorted({r["split"] for r in rows})
    if "test" in splits:
        check_test_lock(root, rows, config_raw, test_lock)
    primary = fe.evaluate(root, runs, resamples=resamples, seed=seed)
    protocol, _ = final_protocol.load(root)
    panel = fp.sealed(root, panel_pin)
    q4_model = fe.q4(fe.q4_rows(root, panel_pin))
    for r in rows:
        r["arms"]["Q4_logistic_price"] = {
            "direction": q4_model["predictions"].get(r["sample_id"], "ABSTAIN"),
            "claims": [],
        }
    arms = sorted({a for r in rows for a in r["arms"]})
    llm_arms = [a for a in arms if a in fp.LLM_ARMS]
    rule = config["abstention_threshold"]
    validation = [r for r in rows if r["split"] == "validation"]
    thresholds = (
        {a: choose_threshold(validation, a, rule["minimum_coverage"]) for a in llm_arms}
        if validation
        else None
    )
    records = call_records(root, rows)
    raw, adjusted = price_maps(panel)
    calendar = decode((panel / "calendar.json").read_bytes())
    horizons = horizon_labels(panel, rows, config["robustness_horizons_sessions"])
    per_split = {}
    for split in splits:
        subset = [r for r in rows if r["split"] == split]
        selective = {"status": "pending_validation_runs"}
        if thresholds is not None:
            selective = {}
            for a, choice in thresholds.items():
                if choice is None:
                    selective[a] = {"status": "no_threshold_meets_minimum_coverage"}
                    continue
                shifted = [{**r, "arms": {a: thresholded(r["arms"][a], choice["threshold"])}}
                           for r in subset if a in r["arms"]]  # fmt: skip
                selective[a] = {**choice, **fe.arm_metrics(shifted, a)}
        robustness = {}
        for h in config["robustness_horizons_sessions"]:
            robustness[str(h)] = {}
            for a in arms:
                pairs = [(r["arms"][a]["direction"], horizons[r["sample_id"]][h]["label"])
                         for r in subset if a in r["arms"] and horizons[r["sample_id"]][h]["label"]]  # fmt: skip
                answered = [(d, y) for d, y in pairs if d in CLASSES]
                robustness[str(h)][a] = {"labelled": len(pairs), **fe.classification(answered)}
        per_split[split] = {
            "samples": len(subset),
            "calibration": {
                a: calibration(subset, a, config["calibration"]["ece_bins"]) for a in llm_arms
            },
            "system": {
                a: system_metrics(
                    subset,
                    a,
                    records,
                    config["latency"]["sleep_slack_seconds"],
                    config["latency"].get("minimum_decode_tokens_per_second"),
                )  # fmt: skip
                for a in llm_arms
            },
            "portfolio": split_portfolios(
                subset, arms, calendar, raw, adjusted, protocol.universe["tickers"], config
            ),
            "D2_metric_inflation_macro_f1": fe.bootstrap(
                subset,
                lambda rs: fe.common_answered_f1(rs, "D2_ungated_rag", "L1_naive_lexical_rag"),
                resamples=resamples,
                seed=seed,
            ),
            "selective_validation_threshold": selective,
            "robustness_horizons": robustness,
            "horizon_label_status": {
                str(h): dict(
                    sorted(_count(horizons[r["sample_id"]][h]["status"] for r in subset).items())
                )
                for h in config["robustness_horizons_sessions"]
            },  # fmt: skip
        }
    return {
        "protocol": config["protocol"],
        "final_protocol": protocol.protocol,
        "runs": list(runs),
        "primary_v1_0": primary,
        "primary_with_rq3": with_rq3(root, primary, claim_scores),
        "abstention_thresholds": thresholds,
        "splits": per_split,
        "development_diagnostic_only": "test" not in splits,
    }


def with_rq3(root, primary, claim_scores):
    """RQ3 from a sealed claim-score run, and Holm over the three endpoints of the test split."""
    if claim_scores is None:
        return {"status": "pending_human_labels"}
    if "test" not in primary["splits"]:
        raise ValueError("Human claim labels belong to the test split only")
    folder = output_base(root, cl.SCORES) / claim_scores
    if not transport.RUN.fullmatch(claim_scores) or folder.resolve() != folder:
        raise ValueError("Invalid claim score run")
    if decode((folder / "integrity.json").read_bytes())["files"] != archive.files(folder):
        raise ValueError("Claim score files differ from their seal")
    endpoints = {**primary["splits"]["test"]["endpoints"]}
    endpoints["RQ3"] = decode((folder / "result.json").read_bytes())["RQ3"]
    return {
        "claim_scores": claim_scores,
        "endpoints": endpoints,
        "holm_adjusted_p": fe.holm({k: v.get("p_value") for k, v in endpoints.items()}),
    }


def _count(values):
    out = defaultdict(int)
    for v in values:
        out[v] += 1
    return out


def build(root, runs, *, resamples=2000, seed=20261127, config_bytes=None, claim_scores=None,
          test_lock=fp.TEST_LOCK):  # fmt: skip
    root = root.resolve()
    raw = config_bytes if config_bytes is not None else (root / PROFILE).read_bytes()
    config = json.loads(raw)
    result = evaluate(root, runs, config, resamples=resamples, seed=seed,
                      claim_scores=claim_scores, config_raw=raw, test_lock=test_lock)  # fmt: skip
    folder = transport.new_folder(root, NAMESPACE)
    transport.dump(folder / "evaluation.json", result)
    (folder / "config.json").write_bytes(raw)
    seals = {r: fe.sealed_run(root, r)[1] for r in runs}
    code = {"final_evaluation.py": Path(fe.__file__), "final_evaluation_v11.py": Path(__file__)}
    for name, path in code.items():
        (folder / name).write_bytes(path.read_bytes())
    transport.dump(folder / "manifest.json", {
        "runs": seals, "config_sha256": hashlib.sha256(raw).hexdigest(),
        "test_lock_sha256": file_sha(root / test_lock) if "test" in result["splits"] else None,
        "code_sha256": {n: file_sha(p) for n, p in code.items()},
        "result_sha256": hashlib.sha256(json.dumps(result, sort_keys=True).encode()).hexdigest(),
    })  # fmt: skip
    archive.seal(folder)
    return folder, result


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--root", type=Path, default=Path("."))
    cli.add_argument("--runs", required=True, help="comma-separated sealed final run IDs")
    cli.add_argument("--resamples", type=int, default=2000)
    cli.add_argument("--claim-scores", help="sealed final-claim-scores run ID (test split)")
    args = cli.parse_args()
    runs = [r for r in args.runs.split(",") if r]
    folder, result = build(
        args.root, runs, resamples=args.resamples, claim_scores=args.claim_scores
    )
    print(json.dumps({"path": str(folder), "splits": sorted(result["splits"])}, ensure_ascii=False))


if __name__ == "__main__":
    main()
