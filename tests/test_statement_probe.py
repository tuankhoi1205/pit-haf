"""Registered-sample, frozen-policy statement probe over synthetic documents."""

import contextlib
import hashlib
import json
import sqlite3
from pathlib import Path
from types import SimpleNamespace

import pytest
import test_concept_cell_review as runner
import test_statement_lines as lines

from pit_haf.llm.ollama import OllamaAdapter, write_json
from pit_haf.research import statement_probe as probe
from pit_haf.research import structured_coverage as archive

ROOT = Path(__file__).resolve().parents[1]


def row(version, ticker, period, *, kind="annual_report", scope="unknown", text=10, real=True):
    return {
        "version_id": version,
        "ticker": ticker,
        "kind": kind,
        "scope": scope,
        "pages": 6,
        "text_pages": text,
        "metadata_json": json.dumps(
            {
                "media_type": "application/pdf",
                "data_kind": "real_document" if real else "test_fixture",
                "reporting_period": period,
                "content_hash": lines.HASH,
                "statement_scope": scope,
            }
        ),
    }


def test_registered_sample_rule_keeps_one_reason_per_excluded_pdf():
    config = probe.Config.model_validate_json((ROOT / probe.PROFILE).read_bytes())
    rows = [
        row("b", "BBB", "2023"),
        row("a", "AAA", "2023"),
        row("c", "FPT", "2024"),
        row("d", "AAA", "2023-Q2"),
        row("e", "AAA", "2022", scope="parent"),
        row("f", "AAA", "2022", text=0),
        row("g", "AAA", "2022", kind="earnings_overview"),
        row("h", "AAA", "2022", real=False),
    ]
    chosen, reasons = probe.select(rows, config.sample)
    assert [(d["ticker"], d["year"]) for d in chosen] == [("AAA", "2023"), ("BBB", "2023")]
    assert reasons == {
        "development_issuer_year": 1,
        "document_kind_outside_sample": 1,
        "no_text_layer_ocr_not_performed": 1,
        "not_full_fiscal_year_period": 1,
        "not_real_document": 1,
        "parent_only_scope": 1,
    }
    with pytest.raises(ValueError, match="budget"):
        probe.select(rows, config.sample.model_copy(update={"max_documents": 1}))


@pytest.fixture
def setup(tmp_path, monkeypatch):
    for name in [probe.PROFILE, *probe.review.policy_paths().values()]:
        target = tmp_path / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes((ROOT / name).read_bytes())
    monkeypatch.setattr(
        OllamaAdapter, "extract", lambda *a, **k: pytest.fail("Probe generated model output")
    )

    def source(selected):
        if selected["version_id"] == "broken":
            raise ValueError("Rotated PDF pages require a separately validated extractor")
        built = lines.document()
        return runner.Source(built.tables, built.texts)

    documents = [
        {
            "version_id": "v1",
            "content_hash": lines.HASH,
            "pages": 6,
            "ticker": "AAA",
            "year": "2024",
            "kind": "annual_report",
        },
        {
            "version_id": "broken",
            "content_hash": lines.HASH,
            "pages": 6,
            "ticker": "BBB",
            "year": "2024",
            "kind": "annual_report",
        },
        {
            "version_id": "v2",
            "content_hash": lines.HASH,
            "pages": 6,
            "ticker": "CCC",
            "year": "2019",
            "kind": "annual_report",
        },
    ]
    env = {"documents": documents, "exclusions": {"parent_only_scope": 1}, "source": source}
    return tmp_path, env


def test_probe_reports_consistency_failures_and_missing_sets_without_generation(setup):
    root, env = setup
    folder, result = probe.build(root, test_fixture=True, env=env)
    assert result["documents_selected"] == 3 and result["issuers"] == 3
    assert result["statuses"] == {
        "failed": 1,
        "no_complete_consolidated_statement_set": 1,
        "statement_set_located": 1,
    }
    assert result["failures"] == {"ValueError": 1}
    assert result["locate_diagnoses"] == {"no_text_layer_caption_candidates": 1}
    assert result["identity_statuses_by_identity"]["balance_sheet_assets_equal_resources"] == {
        "passed": 1
    }
    assert result["documents_without_failed_identity"] == 1
    assert result["line_statuses"]["total_assets"] == {"resolved": 1}
    assert result["line_statuses"]["total_operating_income"] == {"missing": 1}
    first = json.loads((folder / "documents/doc-001-AAA-2024.json").read_bytes())
    assert first["lines"]["total_assets"]["value"] == "100.000"
    assert first["verified_facts"] == [] and first["independent_gold"] is False
    assert json.loads((folder / "manifest.json").read_bytes())["generation_calls"] == 0
    assert probe.replay(root, folder, test_fixture=True, env=env) == result
    path = folder / "documents/doc-001-AAA-2024.json"
    edited = json.loads(path.read_bytes())
    edited["lines"]["total_assets"]["value"] = "1"
    write_json(path, edited)
    archive.seal(folder)
    with pytest.raises(ValueError, match="differs"):
        probe.replay(root, folder, test_fixture=True, env=env)


def test_probe_refuses_unfrozen_policies_and_uninjected_fixtures(setup):
    root, env = setup
    with pytest.raises(ValueError, match="test fixture"):
        probe.build(root, env=env)
    path = root / probe.pages.PROFILE
    value = json.loads(path.read_bytes())
    value["max_geometry_pages_per_document"] = 61
    write_json(path, value)
    with pytest.raises(ValueError, match="frozen"):
        probe.build(root, test_fixture=True, env=env)


class FakeCatalog:
    """Minimal pinned-catalogue surface used by the review and probe sources."""

    def __init__(self, texts, *, tamper=False):

        self.db = sqlite3.connect(":memory:")
        self.db.execute("CREATE TABLE documents (version_id TEXT, pages INTEGER)")
        self.db.execute("CREATE TABLE pages (version_id TEXT, page INTEGER, page_json TEXT)")
        self.db.execute("INSERT INTO documents VALUES ('v1', ?)", (len(texts),))
        for number, text in enumerate(texts, 1):
            page = {
                "record_id": "r1",
                "version_id": "v1",
                "ticker": "AAA",
                "content_hash": lines.HASH,
                "page": number,
                "text": text + (" edited" if tamper and number == 2 else ""),
                "text_hash": hashlib.sha256(text.encode()).hexdigest(),
                "source_url": "https://example.invalid/report.pdf",
                "retrieved_at": "2026-01-01T00:00:00Z",
                "extractor": "fixture",
                "extraction_status": "text_present",
                "data_kind": "test_fixture",
            }
            self.db.execute("INSERT INTO pages VALUES ('v1', ?, ?)", (number, json.dumps(page)))
        self.version = SimpleNamespace(
            version_id="v1",
            content_hash=lines.HASH,
            media_type="application/pdf",
            source_url="https://example.invalid/report.pdf",
            ticker="AAA",
        )

    def connect(self):

        @contextlib.contextmanager
        def session():
            yield self.db

        return session()

    def page(self, version_id, number):
        return self.version, None, {}


def test_probe_source_reads_each_page_text_once_with_hash_checks():
    selected = {"version_id": "v1", "content_hash": lines.HASH, "pages": 3}
    source = probe.ProbeSource(FakeCatalog(["một", "hai 2024", "ba"]), selected)
    assert [source.text(n) for n in (1, 2, 3)] == ["một", "hai 2024", "ba"]
    with pytest.raises(KeyError):
        source.text(4)
    with pytest.raises(ValueError, match="hash"):
        probe.ProbeSource(FakeCatalog(["một", "hai", "ba"], tamper=True), selected)
    with pytest.raises(ValueError, match="identity"):
        probe.ProbeSource(FakeCatalog(["một"]), {**selected, "content_hash": "c" * 64})
