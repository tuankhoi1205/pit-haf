"""Convert resolved HOSE attachments into the strict immutable snapshot manifest."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from collections.abc import Sequence
from datetime import datetime
from pathlib import Path
from typing import Any

REQUIRED_RESOLVED_FIELDS = {
    "attachment_id",
    "parent_document_id",
    "ticker",
    "title",
    "summary_text",
    "parent_available_at",
    "available_at",
    "file_name",
    "file_url",
    "resolution_status",
}


class AttachmentManifestError(ValueError):
    """Raised when resolved attachments cannot become immutable documents."""


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _aware(value: object, field: str) -> datetime:
    if not isinstance(value, str):
        raise AttachmentManifestError(f"{field} must be an ISO timestamp.")
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError as exc:
        raise AttachmentManifestError(f"{field} is invalid.") from exc
    if parsed.tzinfo is None:
        raise AttachmentManifestError(f"{field} must include a timezone.")
    return parsed


def build_snapshot_manifest(
    resolved_path: str | Path,
    *,
    retrieved_at: str,
) -> list[dict[str, Any]]:
    """Build strict document records with stable timestamps and source URLs."""
    retrieval_time = _aware(retrieved_at, "retrieved_at")
    path = Path(resolved_path)
    if not path.is_file():
        raise AttachmentManifestError(f"Resolved manifest does not exist: {path}")
    records: list[dict[str, Any]] = []
    identities: set[str] = set()
    with path.open("r", encoding="utf-8") as handle:
        for line_number, line in enumerate(handle, start=1):
            try:
                source = json.loads(line)
            except json.JSONDecodeError as exc:
                raise AttachmentManifestError(
                    f"Resolved line {line_number} is invalid JSON."
                ) from exc
            if not isinstance(source, dict):
                raise AttachmentManifestError(
                    f"Resolved line {line_number} must be an object."
                )
            if missing := REQUIRED_RESOLVED_FIELDS - set(source):
                raise AttachmentManifestError(
                    f"Resolved line {line_number} lacks {sorted(missing)}."
                )
            if source["resolution_status"] != "resolved":
                raise AttachmentManifestError(
                    f"Resolved line {line_number} is not ready for download."
                )
            document_id = source["attachment_id"]
            if not isinstance(document_id, str) or not document_id:
                raise AttachmentManifestError(
                    f"Resolved line {line_number} has no attachment_id."
                )
            if document_id in identities:
                raise AttachmentManifestError(f"Duplicate attachment_id: {document_id}.")
            identities.add(document_id)
            event_time = _aware(source["parent_available_at"], "parent_available_at")
            available_at = _aware(source["available_at"], "available_at")
            if event_time > available_at:
                raise AttachmentManifestError(
                    f"Attachment {document_id} is available before its parent event."
                )
            if available_at > retrieval_time:
                raise AttachmentManifestError(
                    f"Attachment {document_id} is newer than retrieved_at."
                )
            title = str(source.get("file_name") or source.get("title") or "").strip()
            summary = str(source.get("summary_text") or "").strip()
            text = summary or title
            file_url = source.get("file_url")
            if not isinstance(file_url, str) or not file_url.startswith(
                "https://staticfile.hsx.vn/"
            ):
                raise AttachmentManifestError(
                    f"Attachment {document_id} has no official static file URL."
                )
            records.append(
                {
                    "document_id": document_id,
                    "version": 1,
                    "ticker": source["ticker"],
                    "title": title,
                    "text": text,
                    "source": "HOSE_OFFICIAL_ATTACHMENT",
                    "event_time": event_time.isoformat(),
                    "available_at": available_at.isoformat(),
                    "retrieved_at": retrieval_time.isoformat(),
                    "source_url": file_url,
                    "availability_evidence": (
                        "HOSE parent posted time and attachment max(parent available_at, "
                        "publishDate, createdDate); "
                        f"parent_document_id={source['parent_document_id']}"
                    ),
                    "is_synthetic": False,
                }
            )
    if not records:
        raise AttachmentManifestError("Snapshot manifest would be empty.")
    return records


def write_snapshot_manifest(
    records: Sequence[dict[str, Any]],
    *,
    output_path: Path,
    summary_path: Path,
    resolved_path: Path,
    catalog_summary_path: Path,
) -> dict[str, Any]:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    temporary = output_path.with_suffix(output_path.suffix + ".tmp")
    with temporary.open("w", encoding="utf-8", newline="\n") as handle:
        for record in records:
            handle.write(
                json.dumps(
                    record,
                    ensure_ascii=False,
                    sort_keys=True,
                    separators=(",", ":"),
                )
                + "\n"
            )
    os.replace(temporary, output_path)
    tickers = sorted({str(record["ticker"]) for record in records})
    payload = {
        "schema_version": 1,
        "document_count": len(records),
        "ticker_count": len(tickers),
        "tickers": tickers,
        "retrieved_at_policy": "frozen to source HOSE catalog build timestamp",
        "input_sha256": {
            "resolved_attachments": _sha256(resolved_path),
            "catalog_summary": _sha256(catalog_summary_path),
        },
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
    parser = argparse.ArgumentParser(description="Build the HOSE snapshot manifest")
    parser.add_argument(
        "--resolved",
        default="data/documents/vn30_resolved_attachments_2022_2025.jsonl",
    )
    parser.add_argument(
        "--catalog-summary",
        default="data/documents/hose_vn30_catalog_2022_2025_summary.json",
    )
    parser.add_argument(
        "--output", default="data/documents/vn30_snapshot_manifest_2022_2025.jsonl"
    )
    parser.add_argument(
        "--summary",
        default="data/documents/vn30_snapshot_manifest_2022_2025_summary.json",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    resolved_path = Path(args.resolved)
    catalog_summary_path = Path(args.catalog_summary)
    try:
        catalog_summary = json.loads(catalog_summary_path.read_text(encoding="utf-8"))
        retrieved_at = catalog_summary["generated_at"]
    except (OSError, json.JSONDecodeError, KeyError, TypeError) as exc:
        raise AttachmentManifestError("Catalog summary has no generated_at.") from exc
    records = build_snapshot_manifest(resolved_path, retrieved_at=retrieved_at)
    payload = write_snapshot_manifest(
        records,
        output_path=Path(args.output),
        summary_path=Path(args.summary),
        resolved_path=resolved_path,
        catalog_summary_path=catalog_summary_path,
    )
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
