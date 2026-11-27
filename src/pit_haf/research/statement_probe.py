"""Label-free probe of the frozen v0.1 statement resolver on documents not used to write it.

The sample is selected by a registered rule over the pinned catalogue, before
results are seen. For each document the runner locates the consolidated statement
set, resolves a fixed list of headline lines and checks template identities.
An identity that holds shows internal consistency of the extracted lines, not
that a line answers any question. No model, OCR, label or reviewed fact is used.
"""

import argparse
import hashlib
import json
import random
import re
import sqlite3
import tempfile
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal
from uuid import uuid4

from pydantic import Field

from pit_haf.backtest.contracts import Contract
from pit_haf.data import catalog as catalogs
from pit_haf.data import financial_concepts as concepts
from pit_haf.data import pdf_tables_v12 as parser
from pit_haf.data import statement_pages as pages
from pit_haf.data.evidence import EvidencePage
from pit_haf.data.hub import file_sha
from pit_haf.data.snapshots import canonical
from pit_haf.llm.ollama import write_json
from pit_haf.research import concept_cell_review as review
from pit_haf.research import structured_coverage as archive
from pit_haf.research.calendar_audit import decode, output_base
from pit_haf.verification import metric_resolution as resolver

PROTOCOL = "statement_identity_probe_v0.1"
PROFILE = "configs/statement_probe_v0_1.json"
NAMESPACE = "statement-probes"
SHA = r"^[a-f0-9]{64}$"
ERRORS = (OSError, ValueError, KeyError, RuntimeError, sqlite3.Error)


class Sample(Contract):
    media_type: Literal["application/pdf"]
    data_kind: Literal["real_document"]
    kinds: list[Literal["annual_report", "financial_statement"]]
    reporting_period_pattern: Literal["^(?:19|20)[0-9]{2}$"]
    require_text_layer: Literal[True]
    exclude_parent_scope: Literal[True]
    excluded_development_issuer_years: list[list[str]]
    order: Literal["ticker, reporting_period, version_id"]
    max_documents: int = Field(ge=1, le=200)


class Config(Contract):
    protocol: Literal["statement_identity_probe_v0.1"]
    status: Literal["label_free_probe_policies_frozen_at_v0.1"]
    catalog_snapshot: str
    catalog_summary_sha256: str = Field(pattern=SHA)
    catalog_sha256: str = Field(pattern=SHA)
    registry_sha256: str = Field(pattern=SHA)
    parser_policy_sha256: str = Field(pattern=SHA)
    statement_policy_sha256: str = Field(pattern=SHA)
    concept_policy_sha256: str = Field(pattern=SHA)
    sample: Sample
    year_rule: Literal["document reporting_period"]
    mode: Literal["exploratory_current"]
    concepts: list[str]
    rule_changes_after_results_create_new_version: Literal[True]
    max_generation_calls: Literal[0]


def code_paths():
    return {**review.code_paths(), "statement_probe.py": Path(__file__)}


def load(root, raw):
    config = Config.model_validate_json(raw)
    for name, field in [
        (parser.POLICY, "parser_policy_sha256"),
        (pages.PROFILE, "statement_policy_sha256"),
        (concepts.PROFILE, "concept_policy_sha256"),
    ]:
        if file_sha(root / name) != getattr(config, field):
            raise ValueError("Probe policy differs from the frozen v0.1 files: " + name)
    parser.load_policy(root)
    statement_policy, concept_policy = pages.load_policy(root), concepts.load_policy(root)
    if any(c not in concept_policy["concepts"] for c in config.concepts):
        raise ValueError("Probe concept is not in the frozen catalogue")
    return config, statement_policy, concept_policy


def pinned_catalog(root, config):
    if file_sha(root / "data/cache/evidence/registry.sqlite3") != config.registry_sha256:
        raise ValueError("Probe registry differs from the pinned corpus")
    pinned = catalogs.Catalog(root, archive.local_path(root, config.catalog_snapshot))
    if (
        file_sha(pinned.summary_path) != config.catalog_summary_sha256
        or file_sha(pinned.path) != config.catalog_sha256
    ):
        raise ValueError("Probe catalogue differs")
    return pinned


def select(rows, sample):
    """Registered sample rule; every excluded PDF keeps one reason."""
    excluded = {tuple(x) for x in sample.excluded_development_issuer_years}
    chosen, reasons = [], Counter()
    for row in rows:
        meta = json.loads(row["metadata_json"])
        period = meta.get("reporting_period") or ""
        if meta.get("media_type") != sample.media_type:
            continue
        if meta.get("data_kind") != sample.data_kind:
            reasons["not_real_document"] += 1
        elif row["text_pages"] == 0:
            reasons["no_text_layer_ocr_not_performed"] += 1
        elif row["kind"] not in sample.kinds:
            reasons["document_kind_outside_sample"] += 1
        elif not re.fullmatch(sample.reporting_period_pattern, period):
            reasons["not_full_fiscal_year_period"] += 1
        elif row["scope"] == "parent" or meta.get("statement_scope") == "parent":
            reasons["parent_only_scope"] += 1
        elif (row["ticker"], period) in excluded:
            reasons["development_issuer_year"] += 1
        else:
            chosen.append(
                {
                    "version_id": row["version_id"],
                    "content_hash": meta["content_hash"],
                    "pages": row["pages"],
                    "ticker": row["ticker"],
                    "year": period,
                    "kind": row["kind"],
                }
            )
    chosen.sort(key=lambda d: (d["ticker"], d["year"], d["version_id"]))
    if len(chosen) > sample.max_documents:
        raise ValueError("Probe sample exceeds the registered document budget")
    return chosen, dict(sorted(reasons.items()))


class ProbeSource(review.PdfSource):
    """Same identity checks as the review source; raw bytes verified once per document.

    ``catalog.page`` re-reads and hashes the whole PDF for every page, which made the
    text pre-filter read ~141 GB on this sample. Page texts are read once from the pinned
    catalogue instead and each must match its stored text hash and version.
    """

    def __init__(self, catalog, selected):
        super().__init__(catalog, selected)
        with catalog.connect() as db:
            rows = db.execute(
                "SELECT page, page_json FROM pages WHERE version_id=? ORDER BY page",
                (selected["version_id"],),
            ).fetchall()
        self.texts = {}
        for number, raw in rows:
            page = EvidencePage.model_validate_json(raw)
            if (
                page.page != number
                or page.version_id != selected["version_id"]
                or page.content_hash != selected["content_hash"]
                or hashlib.sha256(page.text.encode()).hexdigest() != page.text_hash
            ):
                raise ValueError("Catalogue page text identity/hash mismatch")
            self.texts[number] = page.text

    def text(self, number):
        if number not in self.texts:
            raise KeyError("Unknown catalog page")
        return self.texts[number]


def environment(root, config):
    pinned = pinned_catalog(root, config)
    with pinned.connect() as db:
        rows = db.execute(
            "SELECT version_id,ticker,kind,scope,pages,text_pages,metadata_json FROM documents "
            "ORDER BY version_id"
        ).fetchall()
    documents, exclusions = select(rows, config.sample)
    return {
        "documents": documents,
        "exclusions": exclusions,
        "source": lambda selected: ProbeSource(pinned, selected),
    }


def resolve_lines(items, year, names, policy):
    lines = {}
    for name in names:
        found = resolver.resolve_concept(items, name, year, policy)
        lines[name] = {
            "status": found["status"],
            "value": found["candidate"]["value"] if found["candidate"] else None,
            "unit": found["candidate"]["unit"] if found["candidate"] else None,
            "page": found["candidate"]["page"] if found["candidate"] else None,
            "line_code": found["candidate"]["line_code"] if found["candidate"] else None,
            "label": found["candidate"]["label"] if found["candidate"] else None,
            "match_basis": found["candidate"]["match_basis"] if found["candidate"] else None,
            "statement_basis": found["candidate"]["statement_basis"]
            if found["candidate"]
            else None,
            "conflicting_values": sorted({c["value"] for c in found.get("conflicts", [])}),
            "blocked_cells": len(found.get("blocked_cells", [])),
        }
    checks = resolver.identity_checks(items, year, policy)
    return {"lines": lines, "identity_checks": checks}


def resolve_checked(items, year, names, policy):
    first = resolve_lines(items, year, names, policy)
    shuffled = list(items)
    random.Random(resolver.ORDER_SEED).shuffle(shuffled)
    for variant in (list(reversed(items)), shuffled):
        if canonical(resolve_lines(variant, year, names, policy)) != canonical(first):
            raise ValueError("Probe resolution depends on input order")
    return first


def compact(decisions):
    """Per-page panel identity without word-level payloads, for failure analysis."""
    keys = ["header_index", "statement_type", "statement_scope", "basis", "reason", "years"]
    return [
        {
            "page": d["page"],
            "statement_types": d["statement_types"],
            "panels": [
                {
                    **{k: p[k] for k in keys},
                    "period_texts": p["period_texts"],
                    "unit_values": p["unit_values"],
                    "line_code_column": p["line_code_column"],
                    "caption": p["caption"]["text"] if p["caption"] else None,
                }
                for p in d["panels"]
            ],
        }
        for d in decisions
    ]


def diagnosis(summary, year, policy):
    """Why no complete consolidated set was located, from recorded page decisions only."""
    if summary["selected_block"]:
        return None
    if not summary["text_candidates"]:
        return "no_text_layer_caption_candidates"
    if summary["stop_reason"] == "geometry_page_budget_exhausted":
        return "geometry_page_budget_exhausted"
    found = [p for d in summary["decisions"] for p in d["panels"]]
    if not found:
        return "no_period_header_on_candidate_pages"
    if all(p["reason"] == "missing_or_ambiguous_currency_unit" for p in found):
        return "period_headers_without_currency_unit"
    typed = [p for p in found if p["statement_type"] in pages.STATEMENTS]
    if not typed:
        return "headers_without_own_statement_caption"
    usable = [
        p for p in typed if p["statement_scope"] == policy["statement_scope"] and year in p["years"]
    ]
    if not usable:
        return "statement_panels_not_consolidated_or_other_year"
    kinds = sorted({p["statement_type"] for p in usable})
    if set(kinds) != set(policy["required_statement_set"]):
        return "incomplete_statement_types:" + "+".join(kinds)
    return "statement_types_not_in_one_contiguous_block"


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
                    "decisions": compact(summary["decisions"]),
                },
                locate_diagnosis=diagnosis(summary, document["year"], statement_policy),
                **found,
            )
        except ERRORS as exc:
            outcome.update(status="failed", error=f"{type(exc).__name__}: {str(exc)[:300]}")
        finally:
            if source is not None:
                source.close()
        outcome.update(
            verified_facts=[], independent_gold=False, semantic_accuracy=None, research_result=False
        )
        write_json(destination / "documents" / f"{name}.json", outcome)
        outcomes.append(outcome)
    return summarize(env, config, outcomes)


def summarize(env, config, outcomes):
    located = [o for o in outcomes if o["status"] == "statement_set_located"]
    checks = [c for o in located for c in o["identity_checks"]]
    applicable = [
        o for o in located if any(c["status"] in {"passed", "failed"} for c in o["identity_checks"])
    ]
    consistent = [
        o for o in applicable if not any(c["status"] == "failed" for c in o["identity_checks"])
    ]
    by_line = {
        name: dict(sorted(Counter(o["lines"][name]["status"] for o in located).items()))
        for name in config.concepts
    }
    by_identity = {}
    for check in checks:
        by_identity.setdefault(check["identity"], Counter())[check["status"]] += 1
    tickers = Counter(o["ticker"] for o in outcomes)
    return {
        "protocol": PROTOCOL,
        "documents_selected": len(outcomes),
        "issuers": len(tickers),
        "documents_by_issuer": dict(sorted(tickers.items())),
        "exclusions": env["exclusions"],
        "statuses": dict(sorted(Counter(o["status"] for o in outcomes).items())),
        "locate_diagnoses": dict(
            sorted(
                Counter(o["locate_diagnosis"] for o in outcomes if o["locate_diagnosis"]).items()
            )
        ),
        "failures": dict(
            sorted(Counter(o["error"].split(":")[0] for o in outcomes if o["error"]).items())
        ),
        "located_by_issuer": dict(sorted(Counter(o["ticker"] for o in located).items())),
        "line_statuses": by_line,
        "identity_statuses": dict(sorted(Counter(c["status"] for c in checks).items())),
        "identity_statuses_by_identity": {
            k: dict(sorted(v.items())) for k, v in sorted(by_identity.items())
        },
        "documents_with_a_checkable_identity": len(applicable),
        "documents_without_failed_identity": len(consistent),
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
            "label-free internal-consistency probe of frozen v0.1 rules on documents not used to "
            "write them; a passed identity is not a reviewed fact or a question answer"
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
    for name, path in review.policy_paths().items():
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
        or not review.RUN.fullmatch(folder.name)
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
    keys = [
        "documents_selected",
        "statuses",
        "identity_statuses",
        "documents_without_failed_identity",
    ]
    print(json.dumps({"path": str(folder), **{k: result[k] for k in keys}}, ensure_ascii=False))


if __name__ == "__main__":
    main()
