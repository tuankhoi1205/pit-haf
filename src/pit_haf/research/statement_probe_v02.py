"""Frozen v0.2 statement resolver on the probe sample, split by a pre-registered issuer group.

v0.2 changes only the parser (v0.13), the locator binding (v0.2) and identity checks
that defer to an extending printed formula. The 75-document probe sample is reused:
issuers whose pages were opened while writing v0.2 form the development group, the
other issuers are held out and reported separately, and the three 2024 development
documents are a regression group compared line by line with the sealed v0.1 review.
Each document is also compared with its sealed v0.1 probe outcome. No model, OCR,
label or reviewed fact is used.
"""

import argparse
import hashlib
import json
import random
import tempfile
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal
from uuid import uuid4

from pydantic import Field

from pit_haf.backtest.contracts import Contract
from pit_haf.data import financial_concepts as concepts
from pit_haf.data import pdf_tables_v13 as parser
from pit_haf.data import statement_pages_v02 as pages
from pit_haf.data.hub import file_sha
from pit_haf.data.snapshots import canonical
from pit_haf.llm.ollama import write_json
from pit_haf.research import statement_probe as v01
from pit_haf.research import structured_coverage as archive
from pit_haf.research.calendar_audit import decode, output_base
from pit_haf.verification import metric_resolution_v02 as resolver

PROTOCOL = "statement_identity_probe_v0.2"
PROFILE = "configs/statement_probe_v0_2.json"
NAMESPACE = "statement-probes-v02"
SHA = r"^[a-f0-9]{64}$"
GROUPS = ("development_issuers", "held_out_issuers", "regression_2024")


class Config(Contract):
    protocol: Literal["statement_identity_probe_v0.2"]
    status: Literal["label_free_probe_policies_frozen_at_v0.2"]
    catalog_snapshot: str
    catalog_summary_sha256: str = Field(pattern=SHA)
    catalog_sha256: str = Field(pattern=SHA)
    registry_sha256: str = Field(pattern=SHA)
    parser_policy_sha256: str = Field(pattern=SHA)
    statement_policy_sha256: str = Field(pattern=SHA)
    concept_policy_sha256: str = Field(pattern=SHA)
    sample: v01.Sample
    development_issuers: list[str]
    held_out_issuers: list[str]
    baseline_probe_run: str
    baseline_probe_integrity_sha256: str = Field(pattern=SHA)
    regression_review_run: str
    regression_review_integrity_sha256: str = Field(pattern=SHA)
    year_rule: Literal["document reporting_period"]
    mode: Literal["exploratory_current"]
    concepts: list[str]
    rule_changes_after_results_create_new_version: Literal[True]
    max_generation_calls: Literal[0]


def code_paths():
    return {
        **v01.code_paths(),
        "tables_v13.py": Path(parser.__file__),
        "statement_pages_v02.py": Path(pages.__file__),
        "metric_resolution_v02.py": Path(resolver.__file__),
        "statement_probe_v02.py": Path(__file__),
    }


def policy_paths():
    return {
        "parser_policy.json": parser.POLICY,
        "statement_policy.json": pages.PROFILE,
        "concept_policy.json": concepts.PROFILE,
    }


def load(root, raw):
    config = Config.model_validate_json(raw)
    for name, field in [
        (parser.POLICY, "parser_policy_sha256"),
        (pages.PROFILE, "statement_policy_sha256"),
        (concepts.PROFILE, "concept_policy_sha256"),
    ]:
        if file_sha(root / name) != getattr(config, field):
            raise ValueError("Probe policy differs from the frozen v0.2 files: " + name)
    if set(config.development_issuers) & set(config.held_out_issuers):
        raise ValueError("Probe issuer groups overlap")
    parser.load_policy(root)
    statement_policy, concept_policy = pages.load_policy(root), concepts.load_policy(root)
    if any(c not in concept_policy["concepts"] for c in config.concepts):
        raise ValueError("Probe concept is not in the frozen catalogue")
    return config, statement_policy, concept_policy


class Source(v01.ProbeSource):
    """v0.1 probe source (one verified read per document) with v0.13 page geometry."""

    def table(self, number):
        if self.document is None:
            raw = self.catalog.store.read_blob(self.version.content_hash)
            self.document = parser.Document(raw, self.version.content_hash)
        return self.document.table(number)


def sealed(root, relative, integrity):
    folder = archive.local_path(root, relative)
    if file_sha(folder / "integrity.json") != integrity or decode(
        (folder / "integrity.json").read_bytes()
    )["files"] != archive.files(folder):
        raise ValueError("Probe dependency seal differs: " + relative)
    return folder


def regression_inputs(root, config, pinned):
    """Three 2024 development documents and the v0.1 review lines they produced."""
    run = sealed(root, config.regression_review_run, config.regression_review_integrity_sha256)
    documents, expected = [], {}
    for path in sorted(run.glob("documents/*/statement-map.json")):
        source = decode(path.read_bytes())["source"]
        with pinned.connect() as db:
            count = db.execute(
                "SELECT pages FROM documents WHERE version_id=?", (source["version_id"],)
            ).fetchone()[0]
        documents.append(
            {
                "version_id": source["version_id"],
                "content_hash": source["content_hash"],
                "pages": count,
                "ticker": source["ticker"],
                "year": decode(path.read_bytes())["year"],
                "kind": "annual_report",
                "group": "regression_2024",
            }
        )
    for path in sorted(run.glob("case-*/result.json")):
        outcome = decode(path.read_bytes())
        for aspect in outcome["aspects"]:
            candidate = aspect["candidate"]
            if candidate:
                key = f"{outcome['query']['ticker']}:{candidate['concept']}"
                expected[key] = {
                    "value": candidate["value"],
                    "physical_cell": candidate["physical_cell"],
                }
    return documents, expected


def environment(root, config):
    pinned = v01.pinned_catalog(root, config)
    with pinned.connect() as db:
        rows = db.execute(
            "SELECT version_id,ticker,kind,scope,pages,text_pages,metadata_json FROM documents "
            "ORDER BY version_id"
        ).fetchall()
    documents, exclusions = v01.select(rows, config.sample)
    for document in documents:
        document["group"] = (
            "development_issuers"
            if document["ticker"] in config.development_issuers
            else "held_out_issuers"
            if document["ticker"] in config.held_out_issuers
            else None
        )
    if any(d["group"] is None for d in documents):
        raise ValueError("Probe sample issuer is in neither registered group")
    regression, expected = regression_inputs(root, config, pinned)
    baseline = sealed(root, config.baseline_probe_run, config.baseline_probe_integrity_sha256)
    previous = {}
    for path in sorted(baseline.glob("documents/*.json")):
        outcome = decode(path.read_bytes())
        previous[outcome["version_id"]] = {
            "status": outcome["status"],
            "locate_diagnosis": outcome["locate_diagnosis"],
            "resolved_lines": sorted(
                k for k, v in outcome.get("lines", {}).items() if v["status"] == "resolved"
            ),
            "identity_statuses": dict(
                sorted(Counter(c["status"] for c in outcome.get("identity_checks", [])).items())
            ),
        }
    return {
        "documents": regression + documents,
        "exclusions": exclusions,
        "baseline": previous,
        "expected": expected,
        "source": lambda selected: Source(pinned, selected),
    }


def resolve_lines(items, year, names, policy):
    lines = {}
    for name in names:
        found = resolver.resolve_concept(items, name, year, policy)
        c = found["candidate"]
        lines[name] = {
            "status": found["status"],
            "value": c["value"] if c else None,
            "unit": c["unit"] if c else None,
            "page": c["page"] if c else None,
            "line_code": c["line_code"] if c else None,
            "label": c["label"] if c else None,
            "match_basis": c["match_basis"] if c else None,
            "statement_basis": c["statement_basis"] if c else None,
            "physical_cell": c["physical_cell"] if c else None,
            "conflicting_values": sorted({x["value"] for x in found.get("conflicts", [])}),
            "blocked_cells": len(found.get("blocked_cells", [])),
        }
    return {"lines": lines, "identity_checks": resolver.identity_checks(items, year, policy)}


def resolve_checked(items, year, names, policy):
    first = resolve_lines(items, year, names, policy)
    shuffled = list(items)
    random.Random(resolver.ORDER_SEED).shuffle(shuffled)
    for variant in (list(reversed(items)), shuffled):
        if canonical(resolve_lines(variant, year, names, policy)) != canonical(first):
            raise ValueError("Probe resolution depends on input order")
    return first


def probe(document, source, config, statement_policy, concept_policy):
    summary, tables = pages.statement_map(source, document["year"], statement_policy)
    block = summary["selected_block"]
    items = []
    for number in block["pages"] if block else []:
        table = tables[number]
        panels = {
            p["header_index"]: p for p in pages.panels(table, document["year"], statement_policy)
        }
        for cell in table["cells"]:
            panel = panels[cell["header_index"]]
            if panel["statement_type"] in pages.STATEMENTS:
                items.append({"cell": cell, "panel": panel, "source": source.info})
    found = (
        resolve_checked(items, document["year"], config.concepts, concept_policy)
        if block
        else {"lines": {}, "identity_checks": []}
    )
    return summary, {**found, "cells_considered": len(items)}


def regression_check(document, outcome, expected):
    if document["group"] != "regression_2024":
        return None
    rows = {}
    for key, want in sorted(expected.items()):
        ticker, concept = key.split(":")
        if ticker != document["ticker"]:
            continue
        got = outcome.get("lines", {}).get(concept) or {}
        rows[concept] = {
            "v01_value": want["value"],
            "v02_value": got.get("value"),
            "same_physical_cell": got.get("physical_cell") == want["physical_cell"],
        }
    return {
        "lines": rows,
        "all_same": bool(rows) and all(r["same_physical_cell"] for r in rows.values()),
    }


def evaluate(env, config, statement_policy, concept_policy, destination):
    outcomes = []
    (destination / "documents").mkdir()
    for index, document in enumerate(env["documents"], 1):
        name = f"doc-{index:03d}-{document['ticker']}-{document['year']}"
        outcome = {
            **document,
            "status": None,
            "error": None,
            "statement_map": None,
            "locate_diagnosis": None,
        }
        source = None
        try:
            source = env["source"](document)
            summary, found = probe(document, source, config, statement_policy, concept_policy)
            outcome.update(
                status="statement_set_located" if summary["selected_block"] else summary["reason"],
                statement_map={
                    **{
                        k: summary[k]
                        for k in [
                            "document_pages",
                            "text_candidates",
                            "geometry_pages_checked",
                            "stop_reason",
                            "blocks",
                            "selected_block",
                        ]
                    },
                    "decisions": v01.compact(summary["decisions"]),
                },
                locate_diagnosis=v01.diagnosis(summary, document["year"], statement_policy),
                **found,
            )
        except v01.ERRORS as exc:
            outcome.update(status="failed", error=f"{type(exc).__name__}: {str(exc)[:300]}")
        finally:
            if source is not None:
                source.close()
        outcome.update(
            v01_outcome=env["baseline"].get(document["version_id"]),
            regression=regression_check(document, outcome, env["expected"]),
            verified_facts=[],
            independent_gold=False,
            semantic_accuracy=None,
            research_result=False,
        )
        write_json(destination / "documents" / f"{name}.json", outcome)
        outcomes.append(outcome)
    return summarize(env, config, outcomes)


def group_summary(config, outcomes):
    located = [o for o in outcomes if o["status"] == "statement_set_located"]
    checks = [c for o in located for c in o["identity_checks"]]
    applicable = [
        o for o in located if any(c["status"] in {"passed", "failed"} for c in o["identity_checks"])
    ]
    previous = [o["v01_outcome"] for o in outcomes if o["v01_outcome"]]
    return {
        "documents": len(outcomes),
        "issuers": len({o["ticker"] for o in outcomes}),
        "statuses": dict(sorted(Counter(o["status"] for o in outcomes).items())),
        "v01_located": sum(p["status"] == "statement_set_located" for p in previous),
        "transitions_from_v01": dict(
            sorted(
                Counter(
                    f"{o['v01_outcome']['status']} -> {o['status']}"
                    for o in outcomes
                    if o["v01_outcome"]
                ).items()
            )
        ),
        "locate_diagnoses": dict(
            sorted(
                Counter(o["locate_diagnosis"] for o in outcomes if o["locate_diagnosis"]).items()
            )
        ),
        "failures": dict(
            sorted(Counter(o["error"].split(":")[0] for o in outcomes if o["error"]).items())
        ),
        "line_statuses": {
            name: dict(sorted(Counter(o["lines"][name]["status"] for o in located).items()))
            for name in config.concepts
        },
        "identity_statuses": dict(sorted(Counter(c["status"] for c in checks).items())),
        "identity_bases": dict(sorted(Counter(c.get("basis") for c in checks).items())),
        "documents_with_a_checkable_identity": len(applicable),
        "documents_without_failed_identity": sum(
            not any(c["status"] == "failed" for c in o["identity_checks"]) for o in applicable
        ),
        "v01_identity_statuses": dict(
            sum((Counter(p["identity_statuses"]) for p in previous), Counter())
        ),
    }


def summarize(env, config, outcomes):
    groups = {g: group_summary(config, [o for o in outcomes if o["group"] == g]) for g in GROUPS}
    regression = [o["regression"] for o in outcomes if o["regression"]]
    return {
        "protocol": PROTOCOL,
        "documents_total": len(outcomes),
        "exclusions": env["exclusions"],
        "groups": groups,
        "regression_2024_all_same_cells": bool(regression)
        and all(r["all_same"] for r in regression),
        "regression_2024": [
            {"ticker": o["ticker"], **o["regression"]} for o in outcomes if o["regression"]
        ],
        "geometry_pages_checked_total": sum(
            o["statement_map"]["geometry_pages_checked"] for o in outcomes if o["statement_map"]
        ),
        "generation_calls": 0,
        "verified_facts": [],
        "independent_gold": False,
        "semantic_accuracy": None,
        "research_result": False,
        "historical_availability_validated": False,
        "interpretation": (
            "development issuers were used to write v0.2; held-out issuer pages were not opened "
            "while writing it but their v0.1 aggregate outcomes were visible; a passed identity "
            "is internal consistency, not a reviewed fact or answer"
        ),
    }


def manifest_for(config, raw, test_fixture):
    return {
        "protocol": PROTOCOL,
        "run_kind": "test_fixture" if test_fixture else "label_free_probe",
        "config_sha256": hashlib.sha256(raw).hexdigest(),
        "frozen_policy_sha256": {
            "parser": config.parser_policy_sha256,
            "statement_pages": config.statement_policy_sha256,
            "concepts": config.concept_policy_sha256,
        },
        "catalog_snapshot": config.catalog_snapshot,
        "code_hashes": {n: file_sha(p) for n, p in code_paths().items()},
        "generation_calls": 0,
        "independent_gold": False,
        "references_consumed": False,
        "research_result": False,
    }


def write_outputs(root, folder, raw, config, env, policies):
    (folder / "config.json").write_bytes(raw)
    for name, path in policy_paths().items():
        (folder / name).write_bytes((root / path).read_bytes())
    write_json(
        folder / "sample.json", {"documents": env["documents"], "exclusions": env["exclusions"]}
    )
    result = evaluate(env, config, *policies, folder)
    write_json(folder / "result.json", result)
    return result


def build(root, config_bytes=None, *, test_fixture=False, env=None):
    root = root.resolve()
    if env is not None and not test_fixture:
        raise ValueError("An injected environment requires an explicit test fixture")
    raw = config_bytes if config_bytes is not None else (root / PROFILE).read_bytes()
    config, statement_policy, concept_policy = load(root, raw)
    env = env if env is not None else environment(root, config)
    folder = output_base(root, NAMESPACE) / (
        datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ-") + uuid4().hex[:8]
    )
    folder.mkdir(parents=True)
    result = write_outputs(root, folder, raw, config, env, (statement_policy, concept_policy))
    for name, path in code_paths().items():
        (folder / name).write_bytes(path.read_bytes())
    write_json(folder / "manifest.json", manifest_for(config, raw, test_fixture))
    archive.seal(folder)
    return folder, result


def replay(root, folder, *, test_fixture=False, env=None):
    root, folder = root.resolve(), Path(folder).absolute()
    if env is not None and not test_fixture:
        raise ValueError("An injected environment requires an explicit test fixture")
    if (
        folder.parent != output_base(root, NAMESPACE)
        or folder.resolve() != folder
        or not v01.review.RUN.fullmatch(folder.name)
    ):
        raise ValueError("Invalid statement probe archive locator")
    recorded = decode((folder / "integrity.json").read_bytes())["files"]
    if recorded != archive.files(folder):
        raise ValueError("Statement probe archive hash differs")
    raw = (folder / "config.json").read_bytes()
    config, statement_policy, concept_policy = load(root, raw)
    expected = manifest_for(config, raw, test_fixture)
    if decode((folder / "manifest.json").read_bytes()) != expected or any(
        file_sha(folder / n) != h for n, h in expected["code_hashes"].items()
    ):
        raise ValueError("Statement probe code/config binding differs")
    env = env if env is not None else environment(root, config)
    temp = output_base(root, NAMESPACE + "-replay-tmp")
    temp.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=temp) as scratch:
        scratch = Path(scratch)
        result = write_outputs(root, scratch, raw, config, env, (statement_policy, concept_policy))
        rebuilt = archive.files(scratch)
        if (
            result != decode((folder / "result.json").read_bytes())
            or any(recorded.get(n) != h for n, h in rebuilt.items())
            or set(recorded) != {*rebuilt, "manifest.json", *code_paths()}
        ):
            raise ValueError("Recomputed statement probe differs")
    return result


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--root", type=Path, default=Path("."))
    group = cli.add_mutually_exclusive_group(required=True)
    group.add_argument("--build", action="store_true")
    group.add_argument("--replay", type=Path)
    args = cli.parse_args()
    if args.replay:
        folder, result = args.replay, replay(args.root, args.replay)
    else:
        folder, result = build(args.root)
    brief = {
        g: {k: v[k] for k in ["documents", "statuses", "identity_statuses"]}
        for g, v in result["groups"].items()
    }
    print(
        json.dumps(
            {
                "path": str(folder),
                "groups": brief,
                "regression_2024_all_same_cells": result["regression_2024_all_same_cells"],
            },
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    main()
