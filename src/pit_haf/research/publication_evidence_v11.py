"""Publication evidence v1.1: add ACB CMS and BIDV listing witnesses and the bank supplement.

``capture`` fetches only the v1.1 listing pages (paced, no retries, stop on HTTP 418/429).
``build`` reads the sealed v1.0 captures named by the v1.1 plan through the frozen v1.0 code,
the sealed v1.1 capture(s) and the two pinned corpus registries, and writes one evidence row
per report version. ``replay`` rebuilds it and requires identical files.
"""

import argparse
import hashlib
import json
import tempfile
import time
from collections import Counter
from pathlib import Path
from urllib.parse import urlparse

from pit_haf.data import publication_evidence as pub10
from pit_haf.data import publication_evidence_v11 as pub
from pit_haf.data.hub import file_sha
from pit_haf.research import final_market as transport
from pit_haf.research import publication_evidence as v10
from pit_haf.research import structured_coverage as archive
from pit_haf.research.calendar_audit import output_base

PROFILE = "configs/publication_evidence_v1_1.json"
SOURCES = "publication-evidence-v11-sources"
REGISTRIES = "publication-evidence-v11"
RUN = transport.RUN
decode = transport.decode
dump = transport.dump


def load(root, raw):
    plan = pub.Plan.model_validate_json(raw)
    base_raw = (root / plan.base_plan).read_bytes()
    if hashlib.sha256(base_raw).hexdigest() != plan.base_plan_sha256:
        raise ValueError("v1.0 base plan checksum differs")
    return plan, v10.load_plan(base_raw), base_raw


def capture(root, config_bytes=None, *, fetcher=v10.fetch, test_fixture=False):
    root = root.resolve()
    if fetcher is not v10.fetch and not test_fixture:
        raise ValueError("An injected fetcher requires an explicit test fixture")
    raw = config_bytes if config_bytes is not None else (root / PROFILE).read_bytes()
    plan, _, _ = load(root, raw)
    code_bytes, data_bytes = Path(__file__).read_bytes(), Path(pub.__file__).read_bytes()
    folder = transport.new_folder(root, SOURCES)
    (folder / "plan.json").write_bytes(raw)
    (folder / "sources").mkdir()
    records, stopped = [], None
    pause = v10.PAUSE_SECONDS if fetcher is v10.fetch else 0
    for index, url in enumerate(plan.listing_pages):
        if records and pause:
            time.sleep(pause)
        record, _ = v10.fetch_one(folder, f"listing_{index:02d}", url, fetcher)
        records.append(record)
        if str(record.get("error", "")).startswith(v10.THROTTLED):
            stopped = record["id"]
            break
    dump(
        folder / "manifest.json",
        {
            "protocol": plan.protocol,
            "run_kind": "test_fixture" if test_fixture else "source_capture",
            "plan_sha256": hashlib.sha256(raw).hexdigest(),
            "capture_code_sha256": hashlib.sha256(code_bytes).hexdigest(),
            "capture_data_code_sha256": hashlib.sha256(data_bytes).hexdigest(),
            "pause_seconds": pause,
            "stopped_after_throttle": stopped,
            "sources": len(records),
            "captured": sum(r["status"] == "captured" for r in records),
            "not_captured": [r["id"] for r in records if r["status"] != "captured"],
            "research_result": False,
        },
    )
    (folder / "capture_code.py").write_bytes(code_bytes)
    (folder / "capture_data_code.py").write_bytes(data_bytes)
    archive.seal(folder)
    return folder


def sealed(root, namespace, run_id):
    if not RUN.fullmatch(run_id):
        raise ValueError("Invalid capture run ID")
    folder = output_base(root, namespace) / run_id
    if folder.is_symlink() or folder.resolve() != folder:
        raise ValueError("Capture folder cannot be redirected")
    recorded = decode((folder / "integrity.json").read_bytes())["files"]
    if recorded != archive.files(folder):
        raise ValueError("Capture archive hash differs")
    return folder, file_sha(folder / "integrity.json")


def inputs(root, plan, base_raw, runs):
    """Sealed v1.0 base captures (plan bytes identical to the pinned base) and v1.1 captures."""
    base = [sealed(root, v10.SOURCES, r) for r in plan.base_captures]
    if any((f / "plan.json").read_bytes() != base_raw for f, _ in base):
        raise ValueError("A base capture was made under different v1.0 plan bytes")
    if not runs or len(set(runs)) != len(runs):
        raise ValueError("Name one or more distinct v1.1 capture runs")
    own = [sealed(root, SOURCES, r) for r in runs]
    raws = {(f / "plan.json").read_bytes() for f, _ in own}
    if len(raws) != 1:
        raise ValueError("All v1.1 captures must share identical plan bytes")
    return base, own, raws.pop()


def read_new_listings(folders, plan):
    bidv, acb, missing, provenance = [], [], [], {}
    for index, url in enumerate(plan.listing_pages):
        for folder in folders:
            record = v10.listing_record(folder, index, url)
            if record is not None and record.get("content_encoding") == "identity":
                body = v10.body_of(folder, record)
                rule = pub.RULES[urlparse(url).netloc]
                rows = (
                    pub.acb_posts(body, url)
                    if rule == "cms_post_created_updated"
                    else pub.bidv_items(body, url)
                )
                (acb if rule == "cms_post_created_updated" else bidv).extend(rows)
                provenance[f"listing_v11_{index:02d}"] = folder.name
                break
        else:
            missing.append({"url": url, "status": "not_captured_in_any_run"})
    return bidv, acb, missing, provenance


def targets(root, plan, plan10):
    rows = []
    for registry in plan.registries:
        path = root / registry.path
        if file_sha(path) != registry.sha256:
            raise ValueError("Pinned corpus registry checksum differs: " + registry.path)
        for target in pub10.targets(path.read_bytes(), plan10):
            rows.append({**target, "registry": registry.path})
    ids = [r["version_id"] for r in rows]
    if len(ids) != len(set(ids)):
        raise ValueError("A version appears in two registries")
    return sorted(
        rows, key=lambda r: (r["ticker"], r["period"], r["kind"], r["scope"], r["version_id"])
    )


def summarize(rows, registries, items, extra):
    by_ticker = {}
    for row in rows:
        entry = by_ticker.setdefault(row["ticker"], Counter())
        entry[f"{row['kind']}:{row['status']}"] += 1
    return {
        "protocol": pub.PROTOCOL,
        "documents": len(rows),
        "documents_by_registry": dict(sorted(Counter(r["registry"] for r in rows).items())),
        "statuses": dict(sorted(Counter(r["status"] for r in rows).items())),
        "statuses_supplement": dict(sorted(Counter(r["status"] for r in rows if r["registry"] != registries[0]).items())),
        "witness_patterns": dict(sorted(Counter("+".join(r["witness_classes"]) or "none" for r in rows).items())),
        "byte_revision_warnings": sum(r["byte_revision_warning"] for r in rows),
        "cms_revision_bounds": sum(r["cms_revision_bound"] is not None for r in rows),
        "rows_with_incomplete_feed_years": sum(not r["news_feed_complete"] for r in rows),
        "by_ticker": {t: dict(sorted(c.items())) for t, c in sorted(by_ticker.items())},
        "agreement": pub.agreement(rows),
        "news_items": len(items),
        **extra,
        "research_result": False,
    }  # fmt: skip


def write_registry(destination, root, plan, plan10, base_folders, own_folders):
    items, listing, missing10, provenance, coverage = v10.read_capture(base_folders, plan10)
    bidv, acb, missing11, provenance11 = read_new_listings(own_folders, plan)
    rows = []
    for target in targets(root, plan, plan10):
        row = pub.evidence(target, items, listing, bidv, acb, plan10)
        row["registry"] = target["registry"]
        row["news_feed_complete"] = v10.feed_complete(row, target, coverage, plan10)
        rows.append(row)
    dump(destination / "evidence.json", rows)
    dump(destination / "new_listing_rows.json", {"bidv": bidv, "acb": acb})
    dump(
        destination / "source_provenance.json",
        {"sources": {**provenance, **provenance11}, "news_coverage": coverage},
    )
    extra = {
        "listing_rows_v10": len(listing),
        "listing_rows_v11": {"bidv": len(bidv), "acb": len(acb)},
        "listing_pages_not_captured": missing10 + missing11,
        "news_coverage": dict(sorted(Counter(c["status"] for c in coverage.values()).items())),
    }
    summary = summarize(rows, [r.path for r in plan.registries], items, extra)
    dump(destination / "summary.json", summary)
    return summary


def code_paths():
    return {
        "code/publication_evidence_v11_data.py": Path(pub.__file__),
        "code/publication_evidence_v11.py": Path(__file__),
        "code/publication_evidence_data.py": Path(pub10.__file__),
        "code/publication_evidence.py": Path(v10.__file__),
    }


def manifest_for(plan_raw, base, own_runs, own, test_fixture):
    return {
        "protocol": pub.PROTOCOL,
        "run_kind": "test_fixture" if test_fixture else "publication_evidence_registry",
        "plan_sha256": hashlib.sha256(plan_raw).hexdigest(),
        "base_captures": [{"run": f.name, "seal_sha256": s} for f, s in base],
        "source_runs": list(own_runs),
        "source_seal_sha256": [s for _, s in own],
        "code_hashes": {name: file_sha(path) for name, path in code_paths().items()},
        "generation_calls": 0,
        "human_labels": False,
        "research_result": False,
    }


def build(root, runs, *, test_fixture=False):
    root = root.resolve()
    first = sealed(root, SOURCES, runs[0])[0] if runs else None
    if first is None:
        raise ValueError("Name one or more v1.1 capture runs")
    plan, plan10, base_raw = load(root, (first / "plan.json").read_bytes())
    base, own, plan_raw = inputs(root, plan, base_raw, runs)
    folder = transport.new_folder(root, REGISTRIES)
    summary = write_registry(folder, root, plan, plan10, [f for f, _ in base], [f for f, _ in own])
    (folder / "code").mkdir()
    for name, path in code_paths().items():
        (folder / name).write_bytes(path.read_bytes())
    dump(folder / "manifest.json", manifest_for(plan_raw, base, runs, own, test_fixture))
    archive.seal(folder)
    return folder, summary


def replay(root, folder, *, test_fixture=False):
    root, folder = root.resolve(), Path(folder).absolute()
    if (
        folder.parent != output_base(root, REGISTRIES)
        or folder.resolve() != folder
        or not RUN.fullmatch(folder.name)
    ):
        raise ValueError("Invalid publication evidence v1.1 locator")
    recorded = decode((folder / "integrity.json").read_bytes())["files"]
    if recorded != archive.files(folder):
        raise ValueError("Publication evidence v1.1 archive hash differs")
    manifest = decode((folder / "manifest.json").read_bytes())
    runs = manifest["source_runs"]
    first = sealed(root, SOURCES, runs[0])[0]
    plan, plan10, base_raw = load(root, (first / "plan.json").read_bytes())
    base, own, plan_raw = inputs(root, plan, base_raw, runs)
    expected = manifest_for(plan_raw, base, runs, own, test_fixture)
    if manifest != expected or any(
        file_sha(folder / name) != digest for name, digest in expected["code_hashes"].items()
    ):
        raise ValueError("Publication evidence v1.1 code or source binding differs")
    scratch_base = output_base(root, REGISTRIES + "-replay-tmp")
    scratch_base.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=scratch_base) as scratch:
        scratch = Path(scratch)
        summary = write_registry(
            scratch, root, plan, plan10, [f for f, _ in base], [f for f, _ in own]
        )
        rebuilt = archive.files(scratch)
        if set(recorded) != {*rebuilt, *code_paths(), "manifest.json"} or any(
            recorded[name] != digest for name, digest in rebuilt.items()
        ):
            raise ValueError("Recomputed publication evidence v1.1 differs")
    return summary


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--root", type=Path, default=Path("."))
    group = cli.add_mutually_exclusive_group(required=True)
    group.add_argument("--capture", action="store_true")
    group.add_argument("--build", metavar="CAPTURE_RUN_IDS", help="comma-separated, in order")
    group.add_argument("--replay", type=Path)
    args = cli.parse_args()
    if args.capture:
        folder = capture(args.root)
        print(json.dumps({"path": str(folder), **decode((folder / "manifest.json").read_bytes())}))
        return
    if args.replay:
        folder, summary = args.replay, replay(args.root, args.replay)
    else:
        folder, summary = build(args.root, [r for r in args.build.split(",") if r])
    keys = [
        "documents",
        "statuses",
        "statuses_supplement",
        "witness_patterns",
        "byte_revision_warnings",
    ]
    print(json.dumps({"path": str(folder), **{k: summary[k] for k in keys}}, ensure_ascii=False))


if __name__ == "__main__":
    main()
