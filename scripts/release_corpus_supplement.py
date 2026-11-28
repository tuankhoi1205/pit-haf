"""Write a corpus supplement registry index from one acquisition run (metadata only, no raw bytes).

The rows use the corpus v0.5 ``registry_index.jsonl.gz`` schema so downstream code can read a
pinned supplement beside the frozen v0.5 index without changing it. Only versions that the run
registered and extracted are exported; failed configured documents are listed in release.json.
"""

import argparse
import gzip
import hashlib
import json
from pathlib import Path

from pit_haf.data.evidence import EvidenceVersion
from pit_haf.data.snapshots import SnapshotStore


def file_sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def build(store, run, destination, release_id):
    summary = json.loads((run / "summary.json").read_bytes())
    events = {e["record_id"]: e for e in summary["documents"]}
    extracted = {e["version_id"]: e for e in events.values() if e["status"] == "extracted"}
    destination.mkdir(parents=True, exist_ok=False)
    rows = []
    with store._connect() as db:
        query = "SELECT version_id,metadata_json,metadata_hash FROM versions ORDER BY record_id,version_id"
        for original in db.execute(query):
            if original["version_id"] not in extracted:
                continue
            raw = original["metadata_json"]
            if hashlib.sha256(raw.encode()).hexdigest() != original["metadata_hash"]:
                raise ValueError("Registry metadata hash mismatch during export")
            version = EvidenceVersion.model_validate_json(raw)
            event = extracted[version.version_id]
            data = {k: v for k, v in version.model_dump(mode="json").items() if v is not None}
            rows.append(
                {
                    "metadata": data,
                    "registry_metadata_sha256": original["metadata_hash"],
                    "registry_metadata_json": raw,
                    "active_status": event["status"],
                    "raw_byte_count": store.blob_path(version.content_hash).stat().st_size,
                    "active_error": event.get("error"),
                    "pages": event.get("pages"),
                    "text_pages": event.get("text_pages"),
                }
            )
    if len(rows) != len(extracted):
        raise ValueError("Every extracted version must be present in the local registry")
    index = destination / "registry_index.jsonl.gz"
    with index.open("xb") as compressed:
        with gzip.GzipFile(filename="", mode="wb", fileobj=compressed, mtime=0) as stream:
            for row in rows:
                stream.write(
                    (json.dumps(row, ensure_ascii=False, separators=(",", ":")) + "\n").encode()
                )
    release = {
        "release_id": release_id,
        "kind": "corpus_supplement_metadata_only",
        "acquisition_run": run.name,
        "acquisition_summary_sha256": file_sha(run / "summary.json"),
        "acquisition_manifest_hash": summary["manifest_hash"],
        "pages_sha256": summary["pages_sha256"],
        "registry_index_sha256": file_sha(index),
        "configured_documents": summary["configured_documents"],
        "extracted_versions": len(rows),
        "failed": [
            {k: e.get(k) for k in ["record_id", "source_url", "error_type", "error"]}
            for e in events.values()
            if e["status"] != "extracted"
        ],
        "pages": sum(r["pages"] or 0 for r in rows),
        "text_pages": sum(r["text_pages"] or 0 for r in rows),
        "historical_availability_inferred": False,
        "raw_redistributed": False,
        "research_prediction_results": False,
    }
    (destination / "release.json").write_bytes(
        (json.dumps(release, ensure_ascii=False, indent=2) + "\n").encode()
    )
    return release


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--store", type=Path, default=Path("data/cache/evidence"))
    cli.add_argument("--run", type=Path, required=True)
    cli.add_argument("--destination", type=Path, required=True)
    cli.add_argument("--release-id", required=True)
    args = cli.parse_args()
    release = build(SnapshotStore(args.store), args.run, args.destination, args.release_id)
    print(
        json.dumps(
            {k: release[k] for k in ["extracted_versions", "pages", "text_pages", "failed"]},
            ensure_ascii=False,
        )
    )


if __name__ == "__main__":
    main()
