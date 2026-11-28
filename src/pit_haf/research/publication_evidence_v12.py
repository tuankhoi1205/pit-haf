"""Publication evidence v1.2: rebuild v1.1 with the Techcombank trailing-date rule, no network.

``build`` reads the sealed v1.0 base captures and v1.1 captures named by the v1.2 plan,
adds Techcombank list dates printed after a dash (v1.2 rule) to the v1.0 listing rows, and
writes one evidence row per report version with the v1.1 combination. ``replay`` rebuilds it.
"""

import argparse
import hashlib
import json
import tempfile
from pathlib import Path
from urllib.parse import urlparse

from pit_haf.data import publication_evidence_v11 as pub11
from pit_haf.data import publication_evidence_v12 as pub
from pit_haf.data.hub import file_sha
from pit_haf.research import final_market as transport
from pit_haf.research import publication_evidence as v10
from pit_haf.research import publication_evidence_v11 as v11
from pit_haf.research import structured_coverage as archive
from pit_haf.research.calendar_audit import output_base

PROFILE = "configs/publication_evidence_v1_2.json"
REGISTRIES = "publication-evidence-v12"
RUN = transport.RUN
decode = transport.decode
dump = transport.dump


def load(root, raw):
    plan = pub.Plan.model_validate_json(raw)
    if plan.added_rules != pub.RULES:
        raise ValueError("v1.2 rules differ from the implemented set")
    base_raw = (root / plan.base_plan).read_bytes()
    if hashlib.sha256(base_raw).hexdigest() != plan.base_plan_sha256:
        raise ValueError("v1.1 base plan checksum differs")
    plan11, plan10, base10_raw = v11.load(root, base_raw)
    base, own, own_raw = v11.inputs(root, plan11, base10_raw, plan.base_v11_captures)
    if own_raw != base_raw:
        raise ValueError("v1.1 captures were made under different plan bytes")
    return plan, plan11, plan10, base, own


def tcb_rows(folders, plan10):
    rows = []
    for index, url in enumerate(plan10.listing_pages):
        if urlparse(url).netloc not in pub.RULES:
            continue
        for folder in folders:
            record = v10.listing_record(folder, index, url)
            if record is not None and record.get("content_encoding") == "identity":
                rows += pub.tcb_items(v10.body_of(folder, record), url)
                break
    return rows


def write_registry(destination, root, plan11, plan10, base_folders, own_folders):
    items, listing, missing10, provenance, coverage = v10.read_capture(base_folders, plan10)
    added = tcb_rows(base_folders, plan10)
    bidv, acb, missing11, provenance11 = v11.read_new_listings(own_folders, plan11)
    rows = []
    for target in v11.targets(root, plan11, plan10):
        row = pub11.evidence(target, items, listing + added, bidv, acb, plan10)
        row["registry"] = target["registry"]
        row["news_feed_complete"] = v10.feed_complete(row, target, coverage, plan10)
        rows.append(row)
    dump(destination / "evidence.json", rows)
    dump(destination / "added_tcb_rows.json", added)
    dump(
        destination / "source_provenance.json",
        {"sources": {**provenance, **provenance11}, "news_coverage": coverage},
    )
    extra = {
        "listing_rows_v10": len(listing),
        "listing_rows_v12_tcb_trailing_date": len(added),
        "listing_rows_v11": {"bidv": len(bidv), "acb": len(acb)},
        "listing_pages_not_captured": missing10 + missing11,
    }
    summary = v11.summarize(rows, [r.path for r in plan11.registries], items, extra)
    summary["protocol"] = pub.PROTOCOL
    dump(destination / "summary.json", summary)
    return summary


def code_paths():
    return {
        **v11.code_paths(),
        "code/publication_evidence_v12_data.py": Path(pub.__file__),
        "code/publication_evidence_v12.py": Path(__file__),
    }


def manifest_for(raw, base, own, test_fixture):
    return {
        "protocol": pub.PROTOCOL,
        "run_kind": "test_fixture" if test_fixture else "publication_evidence_registry",
        "plan_sha256": hashlib.sha256(raw).hexdigest(),
        "base_captures": [{"run": f.name, "seal_sha256": s} for f, s in base],
        "v11_captures": [{"run": f.name, "seal_sha256": s} for f, s in own],
        "code_hashes": {name: file_sha(path) for name, path in code_paths().items()},
        "network_requests": 0,
        "generation_calls": 0,
        "human_labels": False,
        "research_result": False,
    }


def build(root, config_bytes=None, *, test_fixture=False):
    root = root.resolve()
    raw = config_bytes if config_bytes is not None else (root / PROFILE).read_bytes()
    _, plan11, plan10, base, own = load(root, raw)
    folder = transport.new_folder(root, REGISTRIES)
    (folder / "plan.json").write_bytes(raw)
    summary = write_registry(
        folder, root, plan11, plan10, [f for f, _ in base], [f for f, _ in own]
    )
    (folder / "code").mkdir()
    for name, path in code_paths().items():
        (folder / name).write_bytes(path.read_bytes())
    dump(folder / "manifest.json", manifest_for(raw, base, own, test_fixture))
    archive.seal(folder)
    return folder, summary


def replay(root, folder, *, test_fixture=False):
    root, folder = root.resolve(), Path(folder).absolute()
    if (
        folder.parent != output_base(root, REGISTRIES)
        or folder.resolve() != folder
        or not RUN.fullmatch(folder.name)
    ):
        raise ValueError("Invalid publication evidence v1.2 locator")
    recorded = decode((folder / "integrity.json").read_bytes())["files"]
    if recorded != archive.files(folder):
        raise ValueError("Publication evidence v1.2 archive hash differs")
    raw = (folder / "plan.json").read_bytes()
    _, plan11, plan10, base, own = load(root, raw)
    expected = manifest_for(raw, base, own, test_fixture)
    manifest = decode((folder / "manifest.json").read_bytes())
    if manifest != expected or any(
        file_sha(folder / name) != digest for name, digest in expected["code_hashes"].items()
    ):
        raise ValueError("Publication evidence v1.2 code or source binding differs")
    scratch_base = output_base(root, REGISTRIES + "-replay-tmp")
    scratch_base.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=scratch_base) as scratch:
        scratch = Path(scratch)
        summary = write_registry(
            scratch, root, plan11, plan10, [f for f, _ in base], [f for f, _ in own]
        )
        rebuilt = archive.files(scratch)
        if set(recorded) != {*rebuilt, *code_paths(), "manifest.json", "plan.json"} or any(
            recorded[name] != digest for name, digest in rebuilt.items()
        ):
            raise ValueError("Recomputed publication evidence v1.2 differs")
    return summary


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--root", type=Path, default=Path("."))
    group = cli.add_mutually_exclusive_group(required=True)
    group.add_argument("--build", action="store_true")
    group.add_argument("--replay", type=Path)
    args = cli.parse_args()
    if args.replay:
        folder, summary = args.replay, replay(args.root, args.replay)
    else:
        folder, summary = build(args.root)
    keys = ["documents", "statuses", "witness_patterns", "byte_revision_warnings", "agreement"]
    print(json.dumps({"path": str(folder), **{k: summary[k] for k in keys}}, ensure_ascii=False))


if __name__ == "__main__":
    main()
