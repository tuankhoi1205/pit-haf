"""Audit local raw snapshots against the frozen attachment manifest."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
from collections.abc import Sequence
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pandas as pd

from pit_haf.ingestion.document_manifest import load_document_manifest
from pit_haf.retrieval.temporal_store import TemporalDocument

SHA256_PATTERN = re.compile(r"[0-9a-f]{64}")
INVENTORY_COLUMNS = (
    "document_id",
    "ticker",
    "status",
    "retrieved_at",
    "content_type",
    "byte_length",
    "raw_sha256",
    "blob_path",
    "metadata_path",
    "error",
)


class SnapshotInventoryError(ValueError):
    """Raised when a snapshot inventory input is structurally invalid."""


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _record_time(payload: dict[str, Any], path: Path) -> datetime:
    value = payload.get("retrieved_at")
    if not isinstance(value, str):
        raise SnapshotInventoryError(f"Snapshot has no retrieved_at: {path}")
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError as exc:
        raise SnapshotInventoryError(f"Snapshot has invalid retrieved_at: {path}") from exc
    if parsed.tzinfo is None:
        raise SnapshotInventoryError(f"Snapshot retrieved_at needs timezone: {path}")
    return parsed.astimezone(timezone.utc)


def _audit_document(document: TemporalDocument, root: Path) -> dict[str, object]:
    base = {
        "document_id": document.document_id,
        "ticker": document.ticker,
        "status": "pending",
        "retrieved_at": "",
        "content_type": "",
        "byte_length": "",
        "raw_sha256": "",
        "blob_path": "",
        "metadata_path": "",
        "error": "",
    }
    records_dir = root / document.ticker / document.document_id / f"v{document.version}" / "records"
    metadata_paths = sorted(records_dir.glob("*.json")) if records_dir.is_dir() else []
    if not metadata_paths:
        return base
    try:
        candidates: list[tuple[datetime, Path, dict[str, Any]]] = []
        for path in metadata_paths:
            payload = json.loads(path.read_text(encoding="utf-8"))
            if not isinstance(payload, dict):
                raise SnapshotInventoryError(f"Snapshot metadata must be an object: {path}")
            candidates.append((_record_time(payload, path), path, payload))
        retrieved_at, metadata_path, metadata = max(candidates, key=lambda item: item[0])
        if metadata.get("document_id") != document.document_id:
            raise SnapshotInventoryError("document_id mismatch")
        if metadata.get("document_version") != document.version:
            raise SnapshotInventoryError("document_version mismatch")
        if metadata.get("manifest_content_hash") != document.content_hash:
            raise SnapshotInventoryError("manifest content hash mismatch")
        raw_sha256 = metadata.get("raw_sha256")
        if not isinstance(raw_sha256, str) or not SHA256_PATTERN.fullmatch(raw_sha256):
            raise SnapshotInventoryError("invalid raw SHA-256")
        relative_value = metadata.get("blob_path")
        if not isinstance(relative_value, str) or not relative_value:
            raise SnapshotInventoryError("missing blob_path")
        relative_path = Path(relative_value)
        if relative_path.is_absolute():
            raise SnapshotInventoryError("blob_path must be relative")
        blob_path = (root / relative_path).resolve()
        if not blob_path.is_relative_to(root):
            raise SnapshotInventoryError("blob_path escapes raw root")
        content = blob_path.read_bytes()
        if len(content) != metadata.get("byte_length"):
            raise SnapshotInventoryError("byte length mismatch")
        if hashlib.sha256(content).hexdigest() != raw_sha256:
            raise SnapshotInventoryError("raw SHA-256 mismatch")
        return {
            **base,
            "status": "captured",
            "retrieved_at": retrieved_at.isoformat(),
            "content_type": metadata.get("content_type") or "",
            "byte_length": len(content),
            "raw_sha256": raw_sha256,
            "blob_path": blob_path.relative_to(root).as_posix(),
            "metadata_path": metadata_path.relative_to(root).as_posix(),
        }
    except (OSError, json.JSONDecodeError, SnapshotInventoryError) as exc:
        return {**base, "status": "error", "error": str(exc)}


def build_snapshot_inventory(
    documents: Sequence[TemporalDocument], raw_root: str | Path
) -> pd.DataFrame:
    root = Path(raw_root).resolve()
    rows = [_audit_document(document, root) for document in documents]
    return pd.DataFrame(rows, columns=INVENTORY_COLUMNS)


def write_snapshot_inventory(
    inventory: pd.DataFrame,
    *,
    output_path: Path,
    summary_path: Path,
    manifest_path: Path,
) -> dict[str, Any]:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    temporary = output_path.with_suffix(output_path.suffix + ".tmp")
    inventory.to_csv(temporary, index=False, lineterminator="\n")
    os.replace(temporary, output_path)
    status_counts = {
        str(key): int(value)
        for key, value in inventory["status"].value_counts().sort_index().items()
    }
    captured_bytes = int(
        pd.to_numeric(
            inventory.loc[inventory["status"] == "captured", "byte_length"],
            errors="coerce",
        )
        .fillna(0)
        .sum()
    )
    payload = {
        "schema_version": 1,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "document_count": len(inventory),
        "status_counts": status_counts,
        "captured_bytes": captured_bytes,
        "captured_mib": captured_bytes / (1024 * 1024),
        "input_sha256": {"snapshot_manifest": _sha256(manifest_path)},
        "output_path": output_path.as_posix(),
        "output_sha256": _sha256(output_path),
    }
    summary_path.parent.mkdir(parents=True, exist_ok=True)
    temporary_summary = summary_path.with_suffix(summary_path.suffix + ".tmp")
    temporary_summary.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    os.replace(temporary_summary, summary_path)
    return payload


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Audit the VN30 raw snapshot inventory")
    parser.add_argument(
        "--manifest", default="data/documents/vn30_snapshot_manifest_2022_2025.jsonl"
    )
    parser.add_argument("--raw-root", default="data/raw/vn30_2022_2025")
    parser.add_argument(
        "--output", default="data/documents/vn30_snapshot_inventory_2022_2025.csv"
    )
    parser.add_argument(
        "--summary",
        default="data/documents/vn30_snapshot_inventory_2022_2025_summary.json",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    manifest_path = Path(args.manifest)
    documents = load_document_manifest(
        manifest_path, allowed_hosts={"staticfile.hsx.vn"}
    )
    inventory = build_snapshot_inventory(documents, args.raw_root)
    payload = write_snapshot_inventory(
        inventory,
        output_path=Path(args.output),
        summary_path=Path(args.summary),
        manifest_path=manifest_path,
    )
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    return 1 if payload["status_counts"].get("error", 0) else 0


if __name__ == "__main__":
    raise SystemExit(main())
