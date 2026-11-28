"""Capture publication-date witnesses for universe reports, then build a replayable registry.

``capture`` stores every Vietcap news page and issuer listing byte for byte, without
cookies, credentials, redirects or retries. A later capture may name earlier runs and then
fetches only the ticker-years or listing pages they lack; it is a new recorded run, and the
earlier failures stay in their own archives. Requests are spaced by a fixed pause, and a
throttling answer (HTTP 418/429) stops the capture instead of adding load. ``build`` reads only sealed captures plus the
pinned corpus registry and writes one evidence row per report version: the latest accepted
witness date and ``available_at`` on the next calendar day, or quarantine without evidence.
"""

import argparse
import hashlib
import http.client
import json
import tempfile
import time
import urllib.error
import urllib.request
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urlparse

from pit_haf.data import publication_evidence as pub
from pit_haf.data.hub import file_sha
from pit_haf.research import final_market as transport
from pit_haf.research import structured_coverage as archive
from pit_haf.research.calendar_audit import output_base

PROFILE = "configs/publication_evidence_v1_0.json"
SOURCES = "publication-evidence-sources"
REGISTRIES = "publication-evidence"
RUN = transport.RUN
TIMEOUT_SECONDS = 90
PAUSE_SECONDS = 5
THROTTLED = ("HTTP Error 418", "HTTP Error 429")
decode = transport.decode
dump = transport.dump


def load_plan(raw):
    return pub.Plan.model_validate_json(raw)


def fetch(url):
    """One GET without cookies, credentials, redirects or retries; the news feed is slow."""
    request = urllib.request.Request(url, headers={"User-Agent": transport.AGENT})
    opener = urllib.request.build_opener(transport.NoRedirect())
    with opener.open(request, timeout=TIMEOUT_SECONDS) as response:
        length = response.headers.get("Content-Length")
        if response.status != 200 or response.headers.get("Content-Range"):
            raise ValueError("Require a complete HTTP 200 response")
        raw = response.read(transport.BUDGET + 1)
        if len(raw) > transport.BUDGET or (length is not None and int(length) != len(raw)):
            raise ValueError("Response exceeds budget or differs from its content length")
        return raw, {
            "http_status": response.status,
            "final_url": response.url,
            "content_type": response.headers.get("Content-Type"),
            "content_encoding": response.headers.get("Content-Encoding") or "identity",
            "server_date": response.headers.get("Date"),
        }


def fetch_one(folder, source_id, url, fetcher):
    record = {
        "id": source_id,
        "url": url,
        "captured_at": datetime.now(UTC).isoformat(),
        "authentication_used": False,
        "cookies_sent": False,
        "automatic_retries": 0,
        "status": "failed",
    }
    body = None
    try:
        body, meta = fetcher(url)
        if meta.get("final_url") != url:
            raise ValueError("Final URL differs from the requested URL")
        (folder / "sources" / (source_id + ".raw")).write_bytes(body)
        record.update(meta, status="captured", bytes=len(body))
        record["sha256"] = hashlib.sha256(body).hexdigest()
    except (urllib.error.URLError, http.client.HTTPException, OSError, ValueError) as exc:
        record.update(error_type=type(exc).__name__, error=str(exc)[:500])
        body = None
    dump(folder / "sources" / (source_id + ".json"), record)
    return record, body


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


def body_of(folder, record):
    body = (folder / "sources" / (record["id"] + ".raw")).read_bytes()
    if hashlib.sha256(body).hexdigest() != record["sha256"]:
        raise ValueError("Capture body hash differs: " + record["id"])
    return body


def news_pages(folder, plan, ticker, year):
    """Consecutive valid pages from p00 and whether they reach the provider's last page."""
    page, total, items = 0, None, []
    while True:
        path = folder / "sources" / f"news_{ticker}_{year}_p{page:02d}.json"
        if not path.exists():
            return (items if page else None), False, page
        record = decode(path.read_bytes())
        if record["url"] != pub.news_url(ticker, year, page, plan):
            raise ValueError("News capture URL differs from the plan")
        if record["status"] != "captured":
            return (items if page else None), False, page
        decoded = pub.decode_news(
            body_of(folder, record), ticker, year, page, plan, encoding=record["content_encoding"]
        )
        if total is not None and decoded["total"] != total:
            return items, False, page
        total = decoded["total"]
        items += decoded["items"]
        if decoded["last"] or page + 1 >= decoded["pages"]:
            return items, True, page + 1
        page += 1


def news_group(folder, plan, ticker, year):
    """Decoded pages of one ticker-year if this capture holds all of them consistently."""
    items, complete, _ = news_pages(folder, plan, ticker, year)
    return items if complete else None


def listing_record(folder, index, url):
    path = folder / "sources" / f"listing_{index:02d}.json"
    if not path.exists():
        return None
    record = decode(path.read_bytes())
    if record["url"] != url:
        raise ValueError("Listing capture URL differs from the plan")
    return record if record["status"] == "captured" else None


def earlier(root, raw, runs):
    folders = []
    for run_id in runs:
        folder, _ = sealed_capture(root, run_id)
        if (folder / "plan.json").read_bytes() != raw:
            raise ValueError("A supplementing capture must use the identical plan bytes")
        folders.append(folder)
    return folders


def capture(root, config_bytes=None, *, fetcher=fetch, test_fixture=False, supplements=()):
    root = root.resolve()
    if fetcher is not fetch and not test_fixture:
        raise ValueError("An injected fetcher requires an explicit test fixture")
    raw = config_bytes if config_bytes is not None else (root / PROFILE).read_bytes()
    plan = load_plan(raw)
    # Hash the code as loaded, before any request, so a later edit cannot be misattributed.
    code_bytes, data_code_bytes = Path(__file__).read_bytes(), Path(pub.__file__).read_bytes()
    prior = earlier(root, raw, supplements)
    folder = transport.new_folder(root, SOURCES)
    (folder / "plan.json").write_bytes(raw)
    (folder / "sources").mkdir()
    records, skipped, stopped = [], [], None
    pause = PAUSE_SECONDS if fetcher is fetch else 0

    def paced(source_id, url):
        nonlocal stopped
        if records and pause:
            time.sleep(pause)
        record, body = fetch_one(folder, source_id, url, fetcher)
        records.append(record)
        if str(record.get("error", "")).startswith(THROTTLED):
            stopped = source_id
        return record, body

    for ticker in plan.tickers:
        for year in plan.news_years:
            if stopped:
                break
            if any(news_group(f, plan, ticker, year) is not None for f in prior):
                skipped.append(f"news_{ticker}_{year}")
                continue
            for page in range(plan.max_news_pages):
                source_id = f"news_{ticker}_{year}_p{page:02d}"
                record, body = paced(source_id, pub.news_url(ticker, year, page, plan))
                if body is None:
                    break
                try:
                    decoded = pub.decode_news(
                        body, ticker, year, page, plan, encoding=record["content_encoding"]
                    )
                except (ValueError, KeyError, TypeError) as exc:
                    record.update(status="invalid", error=str(exc)[:500])
                    dump(folder / "sources" / (source_id + ".json"), record)
                    break
                if decoded["last"] or page + 1 >= decoded["pages"]:
                    break
    for index, url in enumerate(plan.listing_pages):
        if stopped:
            break
        if any(listing_record(f, index, url) is not None for f in prior):
            skipped.append(f"listing_{index:02d}")
            continue
        paced(f"listing_{index:02d}", url)
    dump(
        folder / "manifest.json",
        {
            "protocol": plan.protocol,
            "run_kind": "test_fixture" if test_fixture else "source_capture",
            "plan_sha256": hashlib.sha256(raw).hexdigest(),
            "capture_code_sha256": hashlib.sha256(code_bytes).hexdigest(),
            "capture_data_code_sha256": hashlib.sha256(data_code_bytes).hexdigest(),
            "timeout_seconds": TIMEOUT_SECONDS,
            "pause_seconds": pause,
            "stopped_after_throttle": stopped,
            "supplements": list(supplements),
            "skipped_complete_in_supplements": skipped,
            "sources": len(records),
            "captured": sum(r["status"] == "captured" for r in records),
            "not_captured": [r["id"] for r in records if r["status"] != "captured"],
            "research_result": False,
        },
    )
    (folder / "capture_code.py").write_bytes(code_bytes)
    (folder / "capture_data_code.py").write_bytes(data_code_bytes)
    archive.seal(folder)
    return folder


def read_capture(folders, plan):
    """First complete ticker-year across the ordered captures, else the longest partial one.

    A partial or missing feed can only delay or remove a feed witness, because the combined
    date is the latest witness; each row reports whether its feed years were complete.
    """
    items, listing, missing_pages, provenance, coverage = [], [], [], {}, {}
    for ticker in plan.tickers:
        for year in plan.news_years:
            key, best = f"news_{ticker}_{year}", None
            for folder in folders:
                group, complete, pages = news_pages(folder, plan, ticker, year)
                if group is not None and complete:
                    best = (group, "complete", pages, folder.name)
                    break
                if group is not None and (best is None or pages > best[2]):
                    best = (group, "partial", pages, folder.name)
            if best is None:
                coverage[key] = {"status": "missing", "pages": 0}
                continue
            items += best[0]
            provenance[key] = best[3]
            coverage[key] = {"status": best[1], "pages": best[2]}
    for index, url in enumerate(plan.listing_pages):
        for folder in folders:
            record = listing_record(folder, index, url)
            if record is not None and record.get("content_encoding") == "identity":
                listing += pub.listing_dates(urlparse(url).netloc, body_of(folder, record), url)
                provenance[f"listing_{index:02d}"] = folder.name
                break
        else:
            missing_pages.append({"url": url, "status": "not_captured_in_any_run"})
    ids = [(i["ticker"], i["news_id"]) for i in items]
    if len(ids) != len(set(ids)):
        raise ValueError("Duplicate news item across pages; never deduplicate silently")
    return items, listing, missing_pages, provenance, coverage


def feed_complete(row, target, coverage, plan):
    first = int(target["period_end"][:4])
    keys = [f"news_{row['ticker']}_{y}" for y in (first, first + 1) if y in plan.news_years]
    return all(coverage.get(k, {}).get("status") == "complete" for k in keys)


def summarize(plan, rows, items, listing, missing_pages, coverage):
    statuses = Counter(r["status"] for r in rows)
    by_ticker = {}
    for row in rows:
        entry = by_ticker.setdefault(row["ticker"], Counter())
        entry[f"{row['kind']}:{row['status']}"] += 1
    return {
        "protocol": pub.PROTOCOL,
        "documents": len(rows),
        "statuses": dict(sorted(statuses.items())),
        "witness_patterns": dict(sorted(Counter("+".join(r["witness_classes"]) or "none" for r in rows).items())),
        "byte_revision_warnings": sum(r["byte_revision_warning"] for r in rows),
        "rows_with_incomplete_feed_years": sum(not r["news_feed_complete"] for r in rows),
        "news_coverage": dict(sorted(Counter(c["status"] for c in coverage.values()).items())),
        "news_groups_not_complete": sorted(k for k, c in coverage.items() if c["status"] != "complete"),
        "by_ticker": {t: dict(sorted(c.items())) for t, c in sorted(by_ticker.items())},
        "annual_reports": {
            t: sorted(r["period"] for r in rows if r["ticker"] == t and r["kind"] == "annual_report" and r["publication_date"])
            for t in plan.tickers
        },
        "agreement": pub.agreement(rows),
        "news_items": len(items),
        "listing_rows": len(listing),
        "listing_pages_not_captured": missing_pages,
        "rejected_witnesses": sum(len(r["rejected"]) for r in rows),
        "research_result": False,
    }  # fmt: skip


def write_registry(destination, root, plan, captured):
    items, listing, missing_pages, provenance, coverage = captured
    registry = root / plan.corpus_registry
    if file_sha(registry) != plan.corpus_registry_sha256:
        raise ValueError("Pinned corpus registry checksum differs")
    targets = pub.targets(registry.read_bytes(), plan)
    rows = []
    for target in targets:
        row = pub.evidence(target, items, listing, plan)
        row["news_feed_complete"] = feed_complete(row, target, coverage, plan)
        rows.append(row)
    dump(destination / "targets.json", targets)
    dump(destination / "news_items.json", items)
    dump(destination / "listing_dates.json", listing)
    dump(destination / "source_provenance.json", {"sources": provenance, "news_coverage": coverage})
    dump(destination / "evidence.json", rows)
    summary = summarize(plan, rows, items, listing, missing_pages, coverage)
    dump(destination / "summary.json", summary)
    return summary


def code_paths():
    return {
        "code/publication_evidence_data.py": Path(pub.__file__),
        "code/publication_evidence.py": Path(__file__),
    }


def manifest_for(plan_raw, source_runs, source_seals, test_fixture):
    return {
        "protocol": pub.PROTOCOL,
        "run_kind": "test_fixture" if test_fixture else "publication_evidence_registry",
        "plan_sha256": hashlib.sha256(plan_raw).hexdigest(),
        "source_runs": list(source_runs),
        "source_seal_sha256": list(source_seals),
        "code_hashes": {name: file_sha(path) for name, path in code_paths().items()},
        "generation_calls": 0,
        "human_labels": False,
        "research_result": False,
    }


def captures(root, source_runs):
    if not source_runs or len(set(source_runs)) != len(source_runs):
        raise ValueError("Name one or more distinct capture runs")
    sealed = [sealed_capture(root, run_id) for run_id in source_runs]
    raws = {(folder / "plan.json").read_bytes() for folder, _ in sealed}
    if len(raws) != 1:
        raise ValueError("All captures of one registry must share identical plan bytes")
    return [f for f, _ in sealed], [s for _, s in sealed], raws.pop()


def build(root, source_runs, *, test_fixture=False):
    root = root.resolve()
    folders, seals, plan_raw = captures(root, source_runs)
    plan = load_plan(plan_raw)
    captured = read_capture(folders, plan)
    folder = transport.new_folder(root, REGISTRIES)
    summary = write_registry(folder, root, plan, captured)
    (folder / "code").mkdir()
    for name, path in code_paths().items():
        (folder / name).write_bytes(path.read_bytes())
    dump(folder / "manifest.json", manifest_for(plan_raw, source_runs, seals, test_fixture))
    archive.seal(folder)
    return folder, summary


def replay(root, folder, *, test_fixture=False):
    root, folder = root.resolve(), Path(folder).absolute()
    if (
        folder.parent != output_base(root, REGISTRIES)
        or folder.resolve() != folder
        or not RUN.fullmatch(folder.name)
    ):
        raise ValueError("Invalid publication evidence locator")
    recorded = decode((folder / "integrity.json").read_bytes())["files"]
    if recorded != archive.files(folder):
        raise ValueError("Publication evidence archive hash differs")
    manifest = decode((folder / "manifest.json").read_bytes())
    folders, seals, plan_raw = captures(root, manifest["source_runs"])
    expected = manifest_for(plan_raw, manifest["source_runs"], seals, test_fixture)
    if manifest != expected or any(
        file_sha(folder / name) != digest for name, digest in expected["code_hashes"].items()
    ):
        raise ValueError("Publication evidence code or source binding differs")
    plan = load_plan(plan_raw)
    captured = read_capture(folders, plan)
    scratch_base = output_base(root, REGISTRIES + "-replay-tmp")
    scratch_base.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=scratch_base) as scratch:
        scratch = Path(scratch)
        summary = write_registry(scratch, root, plan, captured)
        rebuilt = archive.files(scratch)
        if set(recorded) != {*rebuilt, *code_paths(), "manifest.json"} or any(
            recorded[name] != digest for name, digest in rebuilt.items()
        ):
            raise ValueError("Recomputed publication evidence differs")
    return summary


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--root", type=Path, default=Path("."))
    cli.add_argument("--supplements", default="", help="comma-separated earlier capture runs")
    group = cli.add_mutually_exclusive_group(required=True)
    group.add_argument("--capture", action="store_true")
    group.add_argument("--build", metavar="CAPTURE_RUN_IDS", help="comma-separated, in order")
    group.add_argument("--replay", type=Path)
    args = cli.parse_args()
    if args.capture:
        runs = [r for r in args.supplements.split(",") if r]
        folder = capture(args.root, supplements=runs)
        print(json.dumps({"path": str(folder), **decode((folder / "manifest.json").read_bytes())}))
        return
    if args.replay:
        folder, summary = args.replay, replay(args.root, args.replay)
    else:
        folder, summary = build(args.root, [r for r in args.build.split(",") if r])
    brief = {
        k: summary[k]
        for k in [
            "documents",
            "statuses",
            "witness_patterns",
            "byte_revision_warnings",
            "agreement",
        ]
    }
    print(json.dumps({"path": str(folder), **brief}, ensure_ascii=False))


if __name__ == "__main__":
    main()
