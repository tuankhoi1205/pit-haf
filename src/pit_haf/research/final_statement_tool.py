"""Precompute the statement-line tool for the final protocol with the frozen v0.2 resolver.

For every universe annual report or annual financial statement with a text layer (separate
statements excluded) in the pinned catalogues, locate the consolidated statement block and
resolve the frozen concept list with the v0.13 parser, v0.2 locator and v0.2 identity checks.
No model is called. Availability is not decided here: the arms read a version's lines only
when the temporal gate admits that version at the decision time.
"""

import argparse
import hashlib
import json
import re
import tempfile
from collections import Counter
from pathlib import Path
from typing import Literal

from pydantic import Field

from pit_haf.backtest.contracts import Contract
from pit_haf.data.catalog import Catalog
from pit_haf.data.hub import file_sha
from pit_haf.research import final_market as transport
from pit_haf.research import statement_probe_v02 as v02
from pit_haf.research import structured_coverage as archive
from pit_haf.research.calendar_audit import output_base

PROFILE = "configs/final_statement_tool_v1_0.json"
NAMESPACE = "final-statement-tool"
RUN = transport.RUN
decode = transport.decode
dump = transport.dump


class CatalogPin(Contract):
    summary: str
    catalog_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")


class Plan(Contract):
    protocol: Literal["final_statement_tool_v1.0"]
    final_protocol: Literal["pit_haf_final_protocol_v1.0"]
    resolver_config: str
    resolver_config_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    catalogs: list[CatalogPin] = Field(min_length=1, max_length=4)
    tickers: list[str]
    kinds: list[Literal["annual_report", "financial_statement"]]
    first_year: int
    last_year: int
    exclude_parent_scope: Literal[True]
    require_text_layer: Literal[True]
    use: str
    max_generation_calls: Literal[0]


def load(root, raw):
    plan = Plan.model_validate_json(raw)
    resolver_raw = (root / plan.resolver_config).read_bytes()
    if hashlib.sha256(resolver_raw).hexdigest() != plan.resolver_config_sha256:
        raise ValueError("Resolver config checksum differs")
    config, statement_policy, concept_policy = v02.load(root, resolver_raw)
    catalogs = []
    for pin in plan.catalogs:
        catalog = Catalog(root, root / pin.summary)
        if catalog.pointer["catalog_sha256"] != pin.catalog_sha256:
            raise ValueError("Pinned catalogue differs: " + pin.summary)
        catalogs.append(catalog)
    return plan, config, statement_policy, concept_policy, catalogs


def selected(plan, catalogs):
    rows = []
    for index, catalog in enumerate(catalogs):
        with catalog.connect() as db:
            query = (
                "SELECT version_id, metadata_json, pages, text_pages FROM documents "
                "ORDER BY ticker, year, version_id"
            )
            for version_id, raw, pages, text_pages in db.execute(query):
                meta = json.loads(raw)
                period = meta.get("reporting_period") or ""
                if (
                    meta["ticker"] not in plan.tickers
                    or meta["document_type"] not in plan.kinds
                    or not re.fullmatch(r"20\d{2}", period)
                    or not plan.first_year <= int(period) <= plan.last_year
                    or meta.get("statement_scope") == "parent"
                    or not text_pages
                    or meta.get("media_type") != "application/pdf"
                ):
                    continue
                rows.append(
                    {
                        "catalog": index,
                        "version_id": version_id,
                        "content_hash": meta["content_hash"],
                        "pages": pages,
                        "ticker": meta["ticker"],
                        "kind": meta["document_type"],
                        "year": period,
                        "scope": meta.get("statement_scope") or "unknown",
                        "record_id": meta["record_id"],
                    }
                )
    ids = [r["version_id"] for r in rows]
    if len(ids) != len(set(ids)):
        raise ValueError("A version appears in two catalogues")
    return rows


def compute(plan, config, statement_policy, concept_policy, catalogs, rows):
    results = []
    for row in rows:
        source = v02.Source(catalogs[row["catalog"]], row)
        try:
            summary, found = v02.probe(row, source, config, statement_policy, concept_policy)
            block = summary["selected_block"]
            outcome = {
                "status": "statement_block_located" if block else "no_complete_statement_block",
                "block_pages": block["pages"] if block else [],
                "statement_types": block["types"] if block else [],
                "lines": found["lines"],
                "identity_checks": [
                    {k: c.get(k) for k in ["identity", "status", "basis"]}
                    for c in found["identity_checks"]
                ],
                "cells_considered": found["cells_considered"],
            }
        except (ValueError, KeyError) as exc:
            outcome = {"status": "resolver_error", "error": str(exc)[:300], "lines": {}}
        finally:
            source.close()
        results.append(
            {
                **{
                    k: row[k]
                    for k in ["version_id", "ticker", "kind", "year", "scope", "record_id"]
                },
                **outcome,
            }
        )
    return results


def summarize(results):
    resolved = Counter()
    for r in results:
        for name, line in r["lines"].items():
            resolved[name] += line["status"] == "resolved"
    return {
        "protocol": "final_statement_tool_v1.0",
        "documents": len(results),
        "statuses": dict(sorted(Counter(r["status"] for r in results).items())),
        "resolved_by_concept": dict(sorted(resolved.items())),
        "failed_identities": sum(
            c["status"] == "failed" for r in results for c in r.get("identity_checks", [])
        ),
        "generation_calls": 0,
        "research_result": False,
    }


def code_paths():
    return {
        **{"code/" + k: v for k, v in v02.code_paths().items()},
        "code/final_statement_tool.py": Path(__file__),
    }


def manifest_for(raw, catalogs, test_fixture):
    return {
        "protocol": "final_statement_tool_v1.0",
        "run_kind": "test_fixture" if test_fixture else "final_statement_tool",
        "plan_sha256": hashlib.sha256(raw).hexdigest(),
        "catalog_sha256": [c.pointer["catalog_sha256"] for c in catalogs],
        "code_hashes": {name: file_sha(path) for name, path in code_paths().items()},
        "generation_calls": 0,
        "research_result": False,
    }


def write(destination, plan, config, statement_policy, concept_policy, catalogs):
    rows = selected(plan, catalogs)
    results = compute(plan, config, statement_policy, concept_policy, catalogs, rows)
    dump(destination / "lines.json", results)
    summary = summarize(results)
    dump(destination / "summary.json", summary)
    return summary


def build(root, config_bytes=None, *, test_fixture=False):
    root = root.resolve()
    raw = config_bytes if config_bytes is not None else (root / PROFILE).read_bytes()
    plan, config, statement_policy, concept_policy, catalogs = load(root, raw)
    folder = transport.new_folder(root, NAMESPACE)
    (folder / "plan.json").write_bytes(raw)
    summary = write(folder, plan, config, statement_policy, concept_policy, catalogs)
    (folder / "code").mkdir()
    for name, path in code_paths().items():
        (folder / name).write_bytes(path.read_bytes())
    dump(folder / "manifest.json", manifest_for(raw, catalogs, test_fixture))
    archive.seal(folder)
    return folder, summary


def replay(root, folder, *, test_fixture=False):
    root, folder = root.resolve(), Path(folder).absolute()
    if folder.parent != output_base(root, NAMESPACE) or not RUN.fullmatch(folder.name):
        raise ValueError("Invalid statement tool locator")
    recorded = decode((folder / "integrity.json").read_bytes())["files"]
    if recorded != archive.files(folder):
        raise ValueError("Statement tool archive hash differs")
    raw = (folder / "plan.json").read_bytes()
    plan, config, statement_policy, concept_policy, catalogs = load(root, raw)
    expected = manifest_for(raw, catalogs, test_fixture)
    if decode((folder / "manifest.json").read_bytes()) != expected or any(
        file_sha(folder / n) != h for n, h in expected["code_hashes"].items()
    ):
        raise ValueError("Statement tool code, plan or catalogue binding differs")
    base = output_base(root, NAMESPACE + "-replay-tmp")
    base.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=base) as scratch:
        scratch = Path(scratch)
        summary = write(scratch, plan, config, statement_policy, concept_policy, catalogs)
        rebuilt = archive.files(scratch)
        if set(recorded) != {*rebuilt, *code_paths(), "plan.json", "manifest.json"} or any(
            recorded[n] != h for n, h in rebuilt.items()
        ):
            raise ValueError("Recomputed statement tool differs")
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
    print(json.dumps({"path": str(folder), **summary}, ensure_ascii=False))


if __name__ == "__main__":
    main()
