"""Corpus supplement release: metadata-only index of extracted versions, failures listed."""

import gzip
import importlib.util
import json
from datetime import UTC, datetime
from pathlib import Path

import pytest

from pit_haf.data.evidence import EvidenceVersion, version_id_for
from pit_haf.data.snapshots import SnapshotStore

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location(
    "release_corpus_supplement", ROOT / "scripts/release_corpus_supplement.py"
)
release = importlib.util.module_from_spec(spec)
spec.loader.exec_module(release)


def register(store, record_id, payload):
    digest = store.put_blob(payload)
    version = EvidenceVersion(
        record_id=record_id,
        version_id=version_id_for(record_id, digest),
        source_id="acb-ir",
        source_url=f"https://acb.com.vn/acbwebsite/files/{record_id}.pdf",
        ticker="ACB",
        document_type="annual_report",
        title="ACB annual report",
        content_hash=digest,
        raw_snapshot_path=f"blobs/{digest[:2]}/{digest}",
        retrieved_at=datetime(2026, 11, 28, tzinfo=UTC),
        system_recorded_at=datetime(2026, 11, 28, tzinfo=UTC),
        reporting_period="2023",
    )
    store.register(version)
    return version


def test_supplement_exports_only_extracted_versions_and_keeps_failures(tmp_path):
    store = SnapshotStore(tmp_path / "store")
    kept = register(store, "ACB-annual-2023-vi", b"%PDF-1.7 kept")
    register(store, "ACB-annual-2022-vi", b"%PDF-1.7 not in this run")
    run = tmp_path / "run"
    run.mkdir()
    summary = {
        "manifest_hash": "m" * 64,
        "pages_sha256": "p" * 64,
        "configured_documents": 2,
        "documents": [
            {"record_id": kept.record_id, "version_id": kept.version_id, "status": "extracted",
             "pages": 3, "text_pages": 2},
            {"record_id": "BID-annual-2023-vi", "source_url": "https://bidv.com.vn/x.pdf",
             "status": "failed", "error_type": "ValueError", "error": "HTTP 404"},
        ],
    }  # fmt: skip
    (run / "summary.json").write_text(json.dumps(summary), encoding="utf-8")
    out = release.build(store, run, tmp_path / "release", "test-supplement")
    rows = [
        json.loads(line) for line in gzip.open(tmp_path / "release/registry_index.jsonl.gz", "rt")
    ]
    assert [r["metadata"]["version_id"] for r in rows] == [kept.version_id]
    assert rows[0]["text_pages"] == 2 and rows[0]["registry_metadata_json"]
    assert out["extracted_versions"] == 1 and out["failed"][0]["error"] == "HTTP 404"
    assert out["raw_redistributed"] is False
    with pytest.raises(FileExistsError):
        release.build(store, run, tmp_path / "release", "test-supplement")
