"""Concept-targeted statement retrieval and deterministic line resolution; no generation.

Development comparison on the same 48 source rows as the guarded cell review
(24 current, 24 strict Point-in-Time). For each gateway-delivered, issuer/period
scoped PDF the runner re-parses raw pages with the v0.12 parser, locates a
contiguous consolidated statement set from own panel captions, and resolves the
requested statement lines from a generic VAS concept catalogue with template
identity checks. Upstream archives are verified by seal; this branch does not
reuse their parsed tables or model outputs. Results stay unreviewed candidates.
"""

import argparse
import hashlib
import json
import re
import tempfile
from collections import Counter
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Literal
from uuid import uuid4

from pydantic import Field

from pit_haf.agents import workflow
from pit_haf.backtest.contracts import Contract
from pit_haf.data import catalog as catalogs
from pit_haf.data import financial_concepts as concepts
from pit_haf.data import (
    financial_sections,
    panel_caption_pages,
    pdf_tables_v05,
    pdf_tables_v09,
    pdf_tables_v10,
    pdf_tables_v11,
    retrieval_scope,
    snapshots,
)
from pit_haf.data import pdf_tables as legacy
from pit_haf.data import pdf_tables_v12 as parser
from pit_haf.data import statement_pages as pages
from pit_haf.data.hub import file_sha
from pit_haf.llm.ollama import write_json
from pit_haf.research import reports
from pit_haf.research import structured_coverage as archive
from pit_haf.research.calendar_audit import decode, output_base
from pit_haf.ui import workspace
from pit_haf.verification import metric_resolution as resolver

PROTOCOL = "concept_cell_review_v0.1"
PROFILE = "configs/concept_cell_review_v0_1.json"
NAMESPACE = "concept-cell-reviews"
SOURCE_METADATA = "data/development/panel-captions-v0.1/manifest.json"
BASELINE_METADATA = "data/development/guarded-review-v0.1/manifest.json"
MODES = ("exploratory_current", "strict_point_in_time")
RUN = re.compile(r"\d{8}T\d{6}Z-[a-f0-9]{8}")
SHA = r"^[a-f0-9]{64}$"


class Config(Contract):
    protocol: Literal["concept_cell_review_v0.1"]
    status: Literal["development_not_frozen"]
    source_metadata_sha256: str = Field(pattern=SHA)
    baseline_metadata_sha256: str = Field(pattern=SHA)
    parser_policy_sha256: str = Field(pattern=SHA)
    statement_policy_sha256: str = Field(pattern=SHA)
    concept_policy_sha256: str = Field(pattern=SHA)
    query_form: Literal["explicit_pack_period"]
    max_cases_per_mode: Literal[24]
    max_generation_calls: Literal[0]


@dataclass
class Environment:
    """Everything evaluated; production builds it from sealed archives only."""

    rows: list
    gateways: dict
    bindings: dict
    source: Any
    scope_check: Any


def code_paths():
    return {
        "concept_review.py": Path(__file__),
        "metric_resolution.py": Path(resolver.__file__),
        "financial_concepts.py": Path(concepts.__file__),
        "statement_pages.py": Path(pages.__file__),
        "tables_v12.py": Path(parser.__file__),
        "tables_v11.py": Path(pdf_tables_v11.__file__),
        "tables_v10.py": Path(pdf_tables_v10.__file__),
        "tables_v09.py": Path(pdf_tables_v09.__file__),
        "tables_v05.py": Path(pdf_tables_v05.__file__),
        "tables_v04.py": Path(legacy.__file__),
        "panel_captions.py": Path(panel_caption_pages.__file__),
        "financial_sections.py": Path(financial_sections.__file__),
        "workspace.py": Path(workspace.__file__),
        "catalog.py": Path(catalogs.__file__),
        "snapshots.py": Path(snapshots.__file__),
        "retrieval_scope.py": Path(retrieval_scope.__file__),
        "reports.py": Path(reports.__file__),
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
            raise ValueError("Concept review policy differs: " + name)
    parser.load_policy(root)
    return config, pages.load_policy(root), concepts.load_policy(root)


def sealed(root, relative, integrity):
    folder = archive.local_path(root, relative)
    if (
        not RUN.fullmatch(folder.name)
        or file_sha(folder / "integrity.json") != integrity
        or decode((folder / "integrity.json").read_bytes())["files"] != archive.files(folder)
    ):
        raise ValueError("Concept review upstream seal differs: " + str(relative))
    return folder


def gateway_digest(allowed, audit):
    raw = json.dumps(audit, sort_keys=True, ensure_ascii=False, default=str).encode()
    return {
        "allowed": sorted(allowed) if allowed is not None else None,
        "audit_entries": len(audit),
        "audit_sha256": hashlib.sha256(raw).hexdigest(),
    }


class PdfSource:
    """Catalogue text for pre-filtering, raw checksum-verified PDF for geometry."""

    def __init__(self, catalog, selected):
        version, _, _ = catalog.page(selected["version_id"], 1)
        with catalog.connect() as db:
            row = db.execute(
                "SELECT pages FROM documents WHERE version_id=?", (selected["version_id"],)
            ).fetchone()
        if (
            version.content_hash != selected["content_hash"]
            or row is None
            or row[0] != selected["pages"]
            or version.media_type != "application/pdf"
        ):
            raise ValueError("Selected PDF identity differs from the pinned catalogue")
        self.catalog, self.version, self.count, self.document = catalog, version, row[0], None
        self.info = {
            "version_id": version.version_id,
            "content_hash": version.content_hash,
            "source_url": version.source_url,
            "ticker": version.ticker,
        }

    def page_count(self):
        return self.count

    def text(self, number):
        version, page, _ = self.catalog.page(self.version.version_id, number)
        if version.content_hash != self.version.content_hash:
            raise ValueError("Catalogue page belongs to another version")
        return page.text

    def table(self, number):
        if self.document is None:
            raw = self.catalog.store.read_blob(self.version.content_hash)
            self.document = parser.Document(raw, self.version.content_hash)
        return self.document.table(number)

    def close(self):
        if self.document is not None:
            self.document.close()


def environment(root, config):
    """Verify sealed upstream archives and rebuild the gateway; never run a model."""
    if file_sha(root / SOURCE_METADATA) != config.source_metadata_sha256:
        raise ValueError("Concept review source metadata differs")
    if file_sha(root / BASELINE_METADATA) != config.baseline_metadata_sha256:
        raise ValueError("Concept review baseline metadata differs")
    meta = decode((root / SOURCE_METADATA).read_bytes())
    if meta["protocol"] != "panel_caption_preparation_v0.1":
        raise ValueError("Unknown concept review source protocol")
    run = sealed(root, meta["run"]["path"], meta["run"]["integrity_sha256"])
    chain, manifest = [], decode((run / "manifest.json").read_bytes())
    while "catalog_binding" not in manifest:
        if len(chain) >= 4:
            raise ValueError("Concept review provenance chain too long")
        parent = sealed(root, manifest["baseline_path"], manifest["baseline_integrity_sha256"])
        chain.append(
            {
                "path": manifest["baseline_path"],
                "integrity_sha256": manifest["baseline_integrity_sha256"],
            }
        )
        manifest = decode((parent / "manifest.json").read_bytes())
    binding = manifest["catalog_binding"]
    if file_sha(root / "data/cache/evidence/registry.sqlite3") != manifest["registry_sha256"]:
        raise ValueError("Concept review registry differs from the pinned corpus")
    pinned = catalogs.Catalog(root, archive.local_path(root, binding["snapshot"]))
    if (
        file_sha(pinned.summary_path) != binding["summary_sha256"]
        or file_sha(pinned.path) != binding["catalog_sha256"]
    ):
        raise ValueError("Concept review catalogue differs")
    base_meta = decode((root / BASELINE_METADATA).read_bytes())
    if base_meta["protocol"] != "guarded_cell_review_v0.1":
        raise ValueError("Unknown concept review baseline protocol")
    baseline = sealed(root, base_meta["run"]["path"], base_meta["run"]["integrity_sha256"])
    rows = []
    for path in sorted(run.glob("case-*/result.json")):
        row = decode(path.read_bytes())
        if row["query_form"] != config.query_form:
            continue
        ranking = path.parent / "ranking-fundamental-evaluator-only.json"
        selected = decode(ranking.read_bytes()).get("selected") if ranking.exists() else None
        old = baseline / path.parent.name / "result.json"
        rows.append(
            {
                "row_id": row["row_id"],
                "case_id": row["case_id"],
                "query": row["query"],
                "selected": selected,
                "baseline": decode(old.read_bytes()),
            }
        )
    for mode in MODES:
        if sum(r["query"]["mode"] == mode for r in rows) != config.max_cases_per_mode:
            raise ValueError("Concept review source case count differs")
    gateways = {}
    for mode in MODES:
        decision = next(r["query"]["decision_at"] for r in rows if r["query"]["mode"] == mode)
        if any(r["query"]["decision_at"] != decision for r in rows if r["query"]["mode"] == mode):
            raise ValueError("Concept review rows use different cutoffs within a mode")
        allowed, audit = reports.retrieval_access(root, mode, decision)
        recorded = decode((run / f"gateway-{mode}.json").read_bytes())
        if recorded != {
            "allowed": sorted(allowed) if allowed is not None else None,
            "audit": audit,
        }:
            raise ValueError("Concept review gateway differs from the source archive")
        gateways[mode] = {"allowed_set": allowed, **gateway_digest(allowed, audit)}

    def scope_check(query, selected, allowed):
        scope = retrieval_scope.DocumentReportScope(
            **retrieval_scope.resolve_scope(query.question, query.ticker).model_dump(),
            version_id=selected["version_id"],
        )
        retrieval_scope.check_document_scope(pinned, scope, allowed)

    bindings = {
        "source_metadata": SOURCE_METADATA,
        "source_metadata_sha256": config.source_metadata_sha256,
        "source_run": {
            "path": meta["run"]["path"],
            "integrity_sha256": meta["run"]["integrity_sha256"],
        },
        "provenance_chain": chain,
        "catalog_binding": binding,
        "registry_sha256": manifest["registry_sha256"],
        "baseline_metadata": BASELINE_METADATA,
        "baseline_metadata_sha256": config.baseline_metadata_sha256,
        "baseline_run": {
            "path": base_meta["run"]["path"],
            "integrity_sha256": base_meta["run"]["integrity_sha256"],
        },
        "upstream_verification": "seal_and_file_hashes_only; upstream computations not replayed",
    }
    return Environment(
        rows=rows,
        gateways=gateways,
        bindings=bindings,
        source=lambda selected: PdfSource(pinned, selected),
        scope_check=scope_check,
    )


def baseline_cell(result):
    cell = (result.get("review_candidates") or [None])[0] or result.get("blocked_candidate")
    if not cell:
        return None
    return {
        "physical_cell": [
            cell["content_hash"],
            cell["page"],
            cell["citations"]["value"]["word_ids"],
        ],
        "label": cell["label"],
        "value": cell["value"],
        "page": cell["page"],
    }


def comparison(baseline, outcome):
    old = baseline_cell(baseline)
    resolved = [a["candidate"]["physical_cell"] for a in outcome["aspects"] if a["candidate"]]
    support = [c["physical_cell"] for a in outcome["aspects"] for c in a["supporting"].values()]
    relation = (
        "no_baseline_cell"
        if old is None
        else "same_as_resolved_line"
        if old["physical_cell"] in resolved
        else "same_as_supporting_line"
        if old["physical_cell"] in support
        else "different_cell"
    )
    return {
        "baseline_status": baseline["status"],
        "baseline_reasons": baseline["automatic_check_reasons"],
        "baseline_cell": old,
        "relation": relation,
    }


def items_for(tables, page_numbers, needed, info, year, policy):
    items = []
    for number in page_numbers:
        table = tables[number]
        if not parser.rebind(table):
            raise ValueError("Statement page cells differ from their word geometry")
        panels = {p["header_index"]: p for p in pages.panels(table, year, policy)}
        for cell in table["cells"]:
            panel = panels[cell["header_index"]]
            if panel["statement_type"] in needed:
                items.append({"cell": cell, "panel": panel, "source": info})
    return items


def evaluate(env, statement_policy, concept_policy, destination):
    maps, outcomes = {}, []
    for mode in MODES:
        gate = {k: v for k, v in env.gateways[mode].items() if k != "allowed_set"}
        write_json(destination / f"gateway-{mode}.json", gate)
    for row in env.rows:
        query = workflow.Query.model_validate(row["query"])
        year = retrieval_scope.resolve_scope(query.question, query.ticker).reporting_period
        aspects, why = concepts.question_aspects(query.question, concept_policy)
        allowed = env.gateways[query.mode]["allowed_set"]
        outcome = {
            "row_id": row["row_id"],
            "case_id": row["case_id"],
            "query": row["query"],
            "year": year,
            "requested_aspects": [a["aspect"] for a in aspects],
            "status": why,
            "error": None,
            "document": None,
            "admitted_pages": [],
            "cells_considered": 0,
            "aspects": [],
            "identity_checks": [],
        }
        if not why and (allowed == set() or row["selected"] is None):
            outcome["status"] = "no_gateway_source_or_selected_document"
        elif not why:
            selected = row["selected"]
            if allowed is not None and selected["version_id"] not in allowed:
                raise ValueError("Selected PDF was not delivered by the gateway")
            env.scope_check(query, selected, allowed)
            key = (selected["content_hash"], year)
            if key not in maps:
                source = env.source(selected)
                try:
                    summary, tables = pages.statement_map(source, year, statement_policy)
                finally:
                    source.close()
                folder = destination / "documents" / f"{selected['content_hash'][:16]}-{year}"
                folder.mkdir(parents=True)
                write_json(folder / "statement-map.json", {"source": source.info, **summary})
                for number, table in sorted(tables.items()):
                    write_json(folder / f"page-{number:03d}.json", table)
                maps[key] = source.info, summary, tables
            info, summary, tables = maps[key]
            needed = sorted(
                {concept_policy["concepts"][c]["statement"] for a in aspects for c in a["concepts"]}
            )
            admitted = pages.admitted_pages(summary, needed, statement_policy)
            items = items_for(tables, admitted, needed, info, year, statement_policy)
            result = resolver.resolve_checked(query.question, year, items, concept_policy)
            outcome.update(
                status=result["status"] if summary["selected_block"] else summary["reason"],
                document={"version_id": info["version_id"], "content_hash": info["content_hash"]},
                admitted_pages=admitted,
                cells_considered=len(items),
                aspects=result["aspects"],
                identity_checks=result["identity_checks"],
                order_permutations_checked=result["order_permutations_checked"],
            )
        outcome.update(
            baseline_comparison=comparison(row["baseline"], outcome),
            review_candidates=[a["candidate"] for a in outcome["aspects"] if a["candidate"]],
            verified_facts=[],
            human_reviewed_facts=0,
            prediction="ABSTAIN",
            semantic_support="not_assessed",
            independent_gold=False,
            semantic_accuracy=None,
            research_result=False,
        )
        folder = destination / f"case-{row['row_id']:03d}"
        folder.mkdir()
        write_json(folder / "result.json", outcome)
        outcomes.append(outcome)
    return summarize(outcomes, maps)


def summarize(outcomes, maps):
    groups = []
    for mode in MODES:
        group = [o for o in outcomes if o["query"]["mode"] == mode]
        aspects = [a for o in group for a in o["aspects"]]
        groups.append(
            {
                "mode": mode,
                "cases": len(group),
                "statuses": dict(sorted(Counter(o["status"] for o in group).items())),
                "requested_aspects": len([a for o in group for a in o["requested_aspects"]]),
                "aspect_statuses": dict(sorted(Counter(a["status"] for a in aspects).items())),
                "resolved_by_basis": dict(
                    sorted(
                        Counter(
                            a["candidate"]["match_basis"] for a in aspects if a["candidate"]
                        ).items()
                    )
                ),
                "identity_checks": dict(
                    sorted(
                        Counter(c["status"] for o in group for c in o["identity_checks"]).items()
                    )
                ),
                "baseline_transitions": dict(
                    sorted(
                        Counter(
                            f"{o['baseline_comparison']['baseline_status']} -> {o['status']}"
                            for o in group
                        ).items()
                    )
                ),
                "baseline_cell_relation": dict(
                    sorted(Counter(o["baseline_comparison"]["relation"] for o in group).items())
                ),
                "review_candidates": sum(len(o["review_candidates"]) for o in group),
            }
        )
    documents = [
        {
            "content_hash": info["content_hash"],
            "year": summary["year"],
            "document_pages": summary["document_pages"],
            "text_candidates": len(summary["text_candidates"]),
            "geometry_pages_checked": summary["geometry_pages_checked"],
            "stop_reason": summary["stop_reason"],
            "selected_block": summary["selected_block"],
        }
        for info, summary, _ in maps.values()
    ]
    budget = {
        "max_admitted_pages_per_case": max((len(o["admitted_pages"]) for o in outcomes), default=0),
        "admitted_pages_total": sum(len(o["admitted_pages"]) for o in outcomes),
        "max_cells_considered_per_case": max((o["cells_considered"] for o in outcomes), default=0),
        "geometry_pages_checked_total": sum(d["geometry_pages_checked"] for d in documents),
        "catalog_text_pages_scanned_total": sum(d["document_pages"] for d in documents),
        "generation_calls": 0,
        "baseline_reference": "guarded review: <=3 table pages and <=8 context cells per case, "
        "model selection plus three recorded order arms",
    }
    return {
        "protocol": PROTOCOL,
        "rows": len(outcomes),
        "groups": groups,
        "budget": budget,
        "documents": sorted(documents, key=lambda d: (d["content_hash"], d["year"])),
        "generation_calls": 0,
        "verified_facts": [],
        "prediction": "ABSTAIN",
        "independent_gold": False,
        "semantic_accuracy": None,
        "research_result": False,
        "historical_availability_validated": False,
        "comparison_type": (
            "development; same 48 source rows; statement pages located by this branch with a "
            "different page budget than the 3-page baseline; rules written while inspecting these "
            "development cases; not a holdout, final ablation or semantic evaluation"
        ),
    }


def review_packet(outcomes):
    """Plain-language checklist for the project owner; it records nothing as reviewed."""
    lines = [
        "# Phiếu đối chiếu nguồn — concept_cell_review_v0.1",
        "",
        "Tạo tự động từ run này. Đây là danh sách để người dùng tự mở PDF và đối chiếu;",
        "chưa phải nhãn độc lập và không được ghi vào review DB nào.",
        "",
    ]
    for o in outcomes:
        if not o["review_candidates"]:
            continue
        lines.append(f"## {o['case_id']} ({o['query']['mode']})")
        lines.append("")
        lines.append("Câu hỏi: " + o["query"]["question"].replace("\n", " "))
        lines.append("")
        for a in o["aspects"]:
            c = a["candidate"]
            if not c:
                lines.append(f"- {a['aspect']}: {a['status']} {a['reasons']}")
                continue
            blob = f"data/cache/evidence/blobs/{c['content_hash'][:2]}/{c['content_hash']}"
            lines.append(
                f"- {a['aspect']} → `{c['label']}` = **{c['value']} {c['unit']}** "
                f"(năm {c['year']}, cột `{c['period_text']}`, mã số {c['line_code'] or '—'}, "
                f"{c['statement_type']}/{c['statement_scope']}, {c['statement_basis']}); "
                f"trang PDF {c['page']}: `{blob}#page={c['page']}`; "
                f"đẳng thức đạt: {', '.join(a['identity_support']) or 'chưa kiểm được'}"
            )
            lines.append(
                "  - [ ] Đúng chỉ tiêu  - [ ] Đúng năm/cột  - [ ] Đúng đơn vị  - [ ] Đúng phạm vi hợp nhất"
            )
        lines.append("")
    return "\n".join(lines) + "\n"


def manifest_for(root, config, raw, env, test_fixture):
    return {
        "protocol": PROTOCOL,
        "run_kind": "test_fixture" if test_fixture else "development_deterministic_resolution",
        "config_sha256": hashlib.sha256(raw).hexdigest(),
        "policy_sha256": {
            "parser": config.parser_policy_sha256,
            "statement_pages": config.statement_policy_sha256,
            "concepts": config.concept_policy_sha256,
        },
        "bindings": env.bindings,
        "code_hashes": {n: file_sha(p) for n, p in code_paths().items()},
        "generation_calls": 0,
        "independent_gold": False,
        "references_consumed": False,
        "research_result": False,
    }


def write_outputs(root, folder, raw, config, env, policies, test_fixture):
    (folder / "config.json").write_bytes(raw)
    for name, path in policy_paths().items():
        (folder / name).write_bytes((root / path).read_bytes())
    result = evaluate(env, *policies, folder)
    write_json(folder / "result.json", result)
    outcomes = [decode(p.read_bytes()) for p in sorted(folder.glob("case-*/result.json"))]
    (folder / "REVIEW_PACKET.md").write_text(review_packet(outcomes), encoding="utf-8")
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
    result = write_outputs(
        root, folder, raw, config, env, (statement_policy, concept_policy), test_fixture
    )
    for name, path in code_paths().items():
        (folder / name).write_bytes(path.read_bytes())
    write_json(folder / "manifest.json", manifest_for(root, config, raw, env, test_fixture))
    archive.seal(folder)
    return folder, result


def replay(root, folder, *, test_fixture=False, env=None):
    root, folder = root.resolve(), Path(folder).absolute()
    if env is not None and not test_fixture:
        raise ValueError("An injected environment requires an explicit test fixture")
    if (
        folder.parent != output_base(root, NAMESPACE)
        or folder.resolve() != folder
        or not RUN.fullmatch(folder.name)
    ):
        raise ValueError("Invalid concept review archive locator")
    recorded = decode((folder / "integrity.json").read_bytes())["files"]
    if recorded != archive.files(folder):
        raise ValueError("Concept review archive hash differs")
    raw = (folder / "config.json").read_bytes()
    config, statement_policy, concept_policy = load(root, raw)
    env = env if env is not None else environment(root, config)
    expected = manifest_for(root, config, raw, env, test_fixture)
    if (
        decode((folder / "manifest.json").read_bytes()) != expected
        or any(file_sha(folder / n) != h for n, h in expected["code_hashes"].items())
        or any(
            (folder / n).read_bytes() != (root / p).read_bytes() for n, p in policy_paths().items()
        )
    ):
        raise ValueError("Concept review code/config/source binding differs")
    temp = output_base(root, NAMESPACE + "-replay-tmp")
    temp.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=temp) as scratch:
        scratch = Path(scratch)
        result = write_outputs(
            root, scratch, raw, config, env, (statement_policy, concept_policy), test_fixture
        )
        rebuilt = archive.files(scratch)
        if (
            result != decode((folder / "result.json").read_bytes())
            or any(recorded.get(n) != h for n, h in rebuilt.items())
            or set(recorded) != {*rebuilt, "manifest.json", *code_paths()}
        ):
            raise ValueError("Recomputed concept review differs")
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
    print(
        json.dumps(
            {"path": str(folder), "groups": result["groups"], "generation_calls": 0},
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    main()
