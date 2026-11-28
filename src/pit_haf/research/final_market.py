"""Capture and seal final-protocol market sources, then build a replayable panel and label table.

``capture`` stores each provider response byte for byte with its HTTP provenance and never
retries. ``build`` reads only a sealed capture, recomputes bars, the session calendar,
ex-date witnesses and 5-session labels for the registered schedule, and seals the result.
``replay`` rebuilds a panel from its capture and requires identical files.
"""

import argparse
import csv
import hashlib
import http.client
import io
import json
import re
import tempfile
import urllib.error
import urllib.request
from collections import Counter
from datetime import UTC, date, datetime
from pathlib import Path
from uuid import uuid4

from pit_haf.data import final_market as market
from pit_haf.data.hub import file_sha
from pit_haf.research import final_protocol
from pit_haf.research import structured_coverage as archive
from pit_haf.research.calendar_audit import output_base

PROFILE = "configs/final_market_v1_0.json"
SOURCES = "final-market-sources"
PANELS = "final-market-panels"
RUN = re.compile(r"\d{8}T\d{6}Z-[a-f0-9]{8}")
BUDGET = 8 * 1024 * 1024
AGENT = "PiTHAFResearch/1.0 (local noncommercial research)"


def dump(path, value):
    path.write_bytes((json.dumps(value, ensure_ascii=False, indent=2) + "\n").encode())


def decode(raw):
    return json.loads(raw)


def load_plan(raw):
    return market.Plan.model_validate_json(raw)


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        raise ValueError("Automatic redirect refused for a read-only market source")


def fetch(url):
    """One GET without cookies, credentials, redirects or retries."""
    request = urllib.request.Request(url, headers={"User-Agent": AGENT})
    opener = urllib.request.build_opener(NoRedirect())
    with opener.open(request, timeout=25) as response:
        length = response.headers.get("Content-Length")
        if response.status != 200 or response.headers.get("Content-Range"):
            raise ValueError("Require a complete HTTP 200 response")
        raw = response.read(BUDGET + 1)
        if len(raw) > BUDGET or (length is not None and int(length) != len(raw)):
            raise ValueError("Response exceeds budget or differs from its content length")
        return raw, {
            "http_status": response.status,
            "final_url": response.url,
            "content_type": response.headers.get("Content-Type"),
            "content_encoding": response.headers.get("Content-Encoding") or "identity",
            "server_date": response.headers.get("Date"),
        }


def new_folder(root, namespace):
    folder = output_base(root, namespace) / (
        datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ-") + uuid4().hex[:8]
    )
    folder.mkdir(parents=True)
    return folder


def capture(root, config_bytes=None, *, fetcher=fetch, test_fixture=False):
    root = root.resolve()
    if fetcher is not fetch and not test_fixture:
        raise ValueError("An injected fetcher requires an explicit test fixture")
    raw = config_bytes if config_bytes is not None else (root / PROFILE).read_bytes()
    plan = load_plan(raw)
    folder = new_folder(root, SOURCES)
    (folder / "plan.json").write_bytes(raw)
    (folder / "sources").mkdir()
    records = []
    for source in market.sources(plan):
        record = {
            **source,
            "captured_at": datetime.now(UTC).isoformat(),
            "authentication_used": False,
            "cookies_sent": False,
            "automatic_retries": 0,
            "status": "failed",
        }
        try:
            body, meta = fetcher(source["url"])
            if meta.get("final_url") != source["url"]:
                raise ValueError("Final URL differs from the requested URL")
            (folder / "sources" / (source["id"] + ".raw")).write_bytes(body)
            record.update(meta, status="captured", bytes=len(body))
            record["sha256"] = hashlib.sha256(body).hexdigest()
        except (urllib.error.URLError, http.client.HTTPException, OSError, ValueError) as exc:
            record.update(error_type=type(exc).__name__, error=str(exc)[:500])
        records.append(record)
        dump(folder / "sources" / (source["id"] + ".json"), record)
    dump(
        folder / "manifest.json",
        {
            "protocol": plan.protocol,
            "run_kind": "test_fixture" if test_fixture else "source_capture",
            "plan_sha256": hashlib.sha256(raw).hexdigest(),
            "capture_code_sha256": file_sha(Path(__file__)),
            "sources": len(records),
            "captured": sum(r["status"] == "captured" for r in records),
            "failed": [r["id"] for r in records if r["status"] != "captured"],
            "research_result": False,
        },
    )
    (folder / "capture_code.py").write_bytes(Path(__file__).read_bytes())
    archive.seal(folder)
    return folder


def sealed_capture(root, run_id):
    if not RUN.fullmatch(run_id):
        raise ValueError("Invalid capture run ID")
    folder = output_base(root, SOURCES) / run_id
    if folder.is_symlink() or folder.resolve() != folder:
        raise ValueError("Capture folder cannot be redirected")
    recorded = decode((folder / "integrity.json").read_bytes())["files"]
    if recorded != archive.files(folder):
        raise ValueError("Capture archive hash differs")
    return folder, file_sha(folder / "integrity.json")


def read_sources(folder, plan):
    """Decode every source of a sealed capture; a failed or invalid source stops the build."""
    prices, events = {}, {}
    for source in market.sources(plan):
        record = decode((folder / "sources" / (source["id"] + ".json")).read_bytes())
        if record["url"] != source["url"] or record["status"] != "captured":
            raise ValueError("Capture source missing or failed: " + source["id"])
        body = (folder / "sources" / (source["id"] + ".raw")).read_bytes()
        if hashlib.sha256(body).hexdigest() != record["sha256"]:
            raise ValueError("Capture body hash differs: " + source["id"])
        encoding = record["content_encoding"]
        if source["kind"] == "price":
            prices[source["code"]] = market.decode_prices(
                body, plan, source["code"], encoding=encoding
            )
        else:
            events[source["code"]] = market.decode_events(
                body, plan, source["code"], encoding=encoding
            )
    return prices, events


def bars_csv(prices, plan):
    stream = io.StringIO(newline="")
    columns = [
        "code", "session", "open", "high", "low", "close", "adjusted_open", "adjusted_high",
        "adjusted_low", "adjusted_close", "reference", "volume", "source_row", "quarantine",
    ]  # fmt: skip
    writer = csv.DictWriter(stream, fieldnames=columns, lineterminator="\n")
    writer.writeheader()
    for code in [plan.index, *plan.tickers]:
        for row in prices[code]["rows"]:
            writer.writerow(
                {
                    **{k: row.get(k, "") for k in columns},
                    "code": code,
                    "quarantine": ";".join(row["quarantine"]),
                }
            )
    return stream.getvalue().encode()


def labelled(protocol, plan, prices, witnesses, calendar):
    rows, missing_months = final_protocol.samples(protocol, calendar)
    for row in rows:
        ticker_rows = prices[row["ticker"]]["rows"]
        bars = {date.fromisoformat(r["session"]): r for r in ticker_rows}
        quarantined = [date.fromisoformat(r["session"]) for r in ticker_rows if r["quarantine"]]
        exes = [date.fromisoformat(w["ex_date"]) for w in witnesses[row["ticker"]]]
        decision = date.fromisoformat(row["decision_session"])
        row["decision_bar_observed"] = decision in bars
        if row["status"] == "scheduled":
            window = [date.fromisoformat(d) for d in row["label_window"]]
            outcome = final_protocol.label(bars, window, quarantined=quarantined, ex_dates=exes)
        else:
            outcome = {"status": row["status"], "label": None, "return": None}
        row.update(
            label_status=outcome["status"], label=outcome["label"], label_return=outcome["return"]
        )
    return rows, missing_months


def summarize(protocol, plan, prices, events, witnesses, calendar, rows, missing_months):
    by_split = {}
    for row in rows:
        entry = by_split.setdefault(row["split"], Counter())
        entry[row["label_status"]] += 1
    # Direction shares are reported for development and validation only; test outcomes stay unread.
    shares = {
        split: {
            "available": sum(r["label"] is not None for r in rows if r["split"] == split),
            "up": sum(r["label"] == "UP" for r in rows if r["split"] == split),
        }
        for split in ["development", "validation"]
    }
    agreement = Counter("+".join(w["witnesses"]) for items in witnesses.values() for w in items)
    return {
        "protocol": market.PROTOCOL,
        "calendar_sessions": len(calendar),
        "calendar_first": calendar[0],
        "calendar_last": calendar[-1],
        "months_without_sessions": missing_months,
        "coverage": {c: market.coverage(calendar, prices[c]["rows"]) for c in plan.tickers},
        "events": {t: len(events[t]["events"]) for t in plan.tickers},
        "ex_dates": {t: len(witnesses[t]) for t in plan.tickers},
        "ex_date_witness_patterns": dict(sorted(agreement.items())),
        "samples": len(rows),
        "label_status_by_split": {s: dict(sorted(c.items())) for s, c in sorted(by_split.items())},
        "direction_counts_non_test": shares,
        "test_direction_counts": "not computed in the summary; test outcomes are read only by the locked evaluator",
        "research_result": False,
    }


def write_panel(destination, plan, protocol, prices, events):
    calendar = [r["session"] for r in prices[plan.index]["rows"]]
    witnesses = {
        t: market.ex_dates(t, prices[t]["rows"], events[t], plan.adjustment_factor_tolerance)
        for t in plan.tickers
    }
    rows, missing = labelled(
        protocol, plan, prices, witnesses, [date.fromisoformat(d) for d in calendar]
    )
    (destination / "bars.csv").write_bytes(bars_csv(prices, plan))
    dump(destination / "calendar.json", calendar)
    dump(destination / "events.json", {t: events[t]["events"] for t in plan.tickers})
    dump(destination / "ex_dates.json", witnesses)
    dump(destination / "samples.json", rows)
    summary = summarize(protocol, plan, prices, events, witnesses, calendar, rows, missing)
    dump(destination / "summary.json", summary)
    return summary


def code_paths():
    return {
        "code/final_market_data.py": Path(market.__file__),
        "code/final_market.py": Path(__file__),
        "code/final_protocol.py": Path(final_protocol.__file__),
    }


def manifest_for(root, plan_raw, source_run, source_seal, test_fixture):
    protocol_path = root / final_protocol.PROFILE
    return {
        "protocol": market.PROTOCOL,
        "run_kind": "test_fixture" if test_fixture else "final_market_panel",
        "plan_sha256": hashlib.sha256(plan_raw).hexdigest(),
        "final_protocol_sha256": file_sha(protocol_path),
        "source_run": source_run,
        "source_seal_sha256": source_seal,
        "code_hashes": {name: file_sha(path) for name, path in code_paths().items()},
        "generation_calls": 0,
        "research_result": False,
    }


def build(root, source_run, *, test_fixture=False):
    root = root.resolve()
    source, seal = sealed_capture(root, source_run)
    plan_raw = (source / "plan.json").read_bytes()
    plan = load_plan(plan_raw)
    protocol, _ = final_protocol.load(root)
    if tuple(protocol.universe["tickers"]) != tuple(plan.tickers):
        raise ValueError("Capture universe differs from the locked protocol")
    prices, events = read_sources(source, plan)
    folder = new_folder(root, PANELS)
    summary = write_panel(folder, plan, protocol, prices, events)
    (folder / "code").mkdir()
    for name, path in code_paths().items():
        (folder / name).write_bytes(path.read_bytes())
    (folder / "protocol.json").write_bytes((root / final_protocol.PROFILE).read_bytes())
    dump(folder / "manifest.json", manifest_for(root, plan_raw, source_run, seal, test_fixture))
    archive.seal(folder)
    return folder, summary


def replay(root, folder, *, test_fixture=False):
    root, folder = root.resolve(), Path(folder).absolute()
    if (
        folder.parent != output_base(root, PANELS)
        or folder.resolve() != folder
        or not RUN.fullmatch(folder.name)
    ):
        raise ValueError("Invalid market panel locator")
    recorded = decode((folder / "integrity.json").read_bytes())["files"]
    if recorded != archive.files(folder):
        raise ValueError("Market panel archive hash differs")
    manifest = decode((folder / "manifest.json").read_bytes())
    source, seal = sealed_capture(root, manifest["source_run"])
    plan_raw = (source / "plan.json").read_bytes()
    expected = manifest_for(root, plan_raw, manifest["source_run"], seal, test_fixture)
    if manifest != expected or any(
        file_sha(folder / name) != digest for name, digest in expected["code_hashes"].items()
    ):
        raise ValueError("Market panel code, protocol or source binding differs")
    plan = load_plan(plan_raw)
    protocol, _ = final_protocol.load(root)
    prices, events = read_sources(source, plan)
    scratch_base = output_base(root, PANELS + "-replay-tmp")
    scratch_base.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=scratch_base) as scratch:
        scratch = Path(scratch)
        summary = write_panel(scratch, plan, protocol, prices, events)
        rebuilt = archive.files(scratch)
        fixed = {*code_paths(), "protocol.json", "manifest.json"}
        if set(recorded) != {*rebuilt, *fixed} or any(
            recorded[name] != digest for name, digest in rebuilt.items()
        ):
            raise ValueError("Recomputed market panel differs")
        if file_sha(folder / "protocol.json") != expected["final_protocol_sha256"]:
            raise ValueError("Market panel protocol copy differs")
    return summary


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--root", type=Path, default=Path("."))
    group = cli.add_mutually_exclusive_group(required=True)
    group.add_argument("--capture", action="store_true")
    group.add_argument("--build", metavar="CAPTURE_RUN_ID")
    group.add_argument("--replay", type=Path)
    args = cli.parse_args()
    if args.capture:
        folder = capture(args.root)
        print(json.dumps({"path": str(folder), **decode((folder / "manifest.json").read_bytes())}))
        return
    if args.replay:
        folder, summary = args.replay, replay(args.root, args.replay)
    else:
        folder, summary = build(args.root, args.build)
    brief = {
        k: summary[k] for k in ["calendar_sessions", "samples", "label_status_by_split", "ex_dates"]
    }
    print(json.dumps({"path": str(folder), **brief}, ensure_ascii=False))


if __name__ == "__main__":
    main()
