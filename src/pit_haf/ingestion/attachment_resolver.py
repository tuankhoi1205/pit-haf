"""Resolve selected HOSE disclosures into auditable direct attachment URLs."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import urllib.parse
from collections import Counter
from collections.abc import Mapping, Sequence
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from pit_haf.ingestion.hose_catalog import HoseCatalogError, HoseClient

SAFE_DOCUMENT_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*")
STATIC_FILE_HOST = "staticfile.hsx.vn"
OUTPUT_FIELDS = (
    "schema_version",
    "attachment_id",
    "parent_document_id",
    "ticker",
    "document_kind",
    "title",
    "summary_text",
    "parent_available_at",
    "available_at",
    "source_url",
    "attachment_catalog_url",
    "file_name",
    "file_url",
    "reported_file_type",
    "selection_reasons",
    "decision_reference_count",
    "resolution_status",
    "resolution_error",
)


class AttachmentResolverError(ValueError):
    """Raised when an attachment response cannot satisfy the audit contract."""


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _aware(value: object, field: str) -> datetime:
    if not isinstance(value, str):
        raise AttachmentResolverError(f"{field} must be an ISO timestamp.")
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError as exc:
        raise AttachmentResolverError(f"{field} is invalid.") from exc
    if parsed.tzinfo is None:
        raise AttachmentResolverError(f"{field} must include a timezone.")
    return parsed.astimezone(timezone.utc)


def _official_file_url(value: object) -> str:
    if not isinstance(value, str) or not value.strip():
        raise AttachmentResolverError("HOSE attachment has no filePath.")
    path = value.strip()
    if path.startswith("~/"):
        return "https://staticfile.hsx.vn" + path[1:]
    parsed = urllib.parse.urlparse(path)
    if parsed.scheme == "https" and parsed.hostname == STATIC_FILE_HOST:
        return path
    raise AttachmentResolverError(f"Unsupported HOSE attachment path: {path!r}.")


def _attachment_available_at(parent_available_at: str, item: Mapping[str, Any]) -> str:
    candidates = [_aware(parent_available_at, "parent available_at")]
    for field in ("publishDate", "createdDate"):
        value = item.get(field)
        if value is None:
            continue
        if isinstance(value, bool) or not isinstance(value, (int, float)) or value <= 0:
            raise AttachmentResolverError(f"Attachment {field} must be a Unix timestamp.")
        candidates.append(datetime.fromtimestamp(int(value), tz=timezone.utc))
    return max(candidates).isoformat()


def load_selection(path: str | Path) -> list[dict[str, Any]]:
    manifest_path = Path(path)
    if not manifest_path.is_file():
        raise AttachmentResolverError(f"Selection manifest does not exist: {manifest_path}")
    records: list[dict[str, Any]] = []
    identities: set[str] = set()
    with manifest_path.open("r", encoding="utf-8") as handle:
        for line_number, line in enumerate(handle, start=1):
            try:
                record = json.loads(line)
            except json.JSONDecodeError as exc:
                raise AttachmentResolverError(
                    f"Selection line {line_number} is invalid JSON."
                ) from exc
            if not isinstance(record, dict):
                raise AttachmentResolverError(
                    f"Selection line {line_number} must be an object."
                )
            document_id = record.get("document_id")
            if not isinstance(document_id, str) or not SAFE_DOCUMENT_ID.fullmatch(
                document_id
            ):
                raise AttachmentResolverError(
                    f"Selection line {line_number} has an unsafe document_id."
                )
            if document_id in identities:
                raise AttachmentResolverError(f"Duplicate selected document: {document_id}.")
            identities.add(document_id)
            _aware(record.get("available_at"), f"Selection line {line_number} available_at")
            records.append(record)
    if not records:
        raise AttachmentResolverError("Selection manifest is empty.")
    return records


def _write_json_atomic(path: Path, payload: Mapping[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    os.replace(temporary, path)


def _load_or_fetch_attachment_catalog(
    record: Mapping[str, Any],
    *,
    cache_dir: Path,
    client: HoseClient,
) -> tuple[list[dict[str, Any]], str]:
    document_id = str(record["document_id"])
    catalog_url = record.get("attachment_catalog_url")
    if not isinstance(catalog_url, str) or not catalog_url.startswith("https://api.hsx.vn/"):
        raise AttachmentResolverError(
            f"{document_id}: attachment catalog must use the official HOSE API."
        )
    cache_path = cache_dir / f"{document_id}.json"
    if cache_path.is_file():
        try:
            cached = json.loads(cache_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise AttachmentResolverError(f"Invalid attachment cache: {cache_path}") from exc
        if cached.get("attachment_catalog_url") != catalog_url:
            raise AttachmentResolverError(f"Attachment cache URL mismatch: {cache_path}")
        items = cached.get("items")
        if not isinstance(items, list) or any(not isinstance(item, dict) for item in items):
            raise AttachmentResolverError(f"Attachment cache has invalid items: {cache_path}")
        return items, "reused"

    try:
        items, source_urls = client.paged_list(catalog_url, page_size=100)
    except HoseCatalogError as exc:
        raise AttachmentResolverError(f"{document_id}: {exc}") from exc
    payload = {
        "schema_version": 1,
        "parent_document_id": document_id,
        "attachment_catalog_url": catalog_url,
        "retrieved_at": datetime.now(timezone.utc).isoformat(),
        "source_urls": list(source_urls),
        "items": items,
    }
    _write_json_atomic(cache_path, payload)
    return items, "downloaded"


def _base_output(record: Mapping[str, Any]) -> dict[str, Any]:
    return {
        "schema_version": 1,
        "parent_document_id": record.get("document_id"),
        "ticker": record.get("ticker"),
        "document_kind": record.get("document_kind"),
        "title": record.get("title"),
        "summary_text": record.get("summary_text") or "",
        "parent_available_at": record.get("available_at"),
        "source_url": record.get("source_url"),
        "attachment_catalog_url": record.get("attachment_catalog_url"),
        "selection_reasons": record.get("selection_reasons") or [],
        "decision_reference_count": int(record.get("decision_reference_count") or 0),
    }


def resolve_attachments(
    selected: Sequence[Mapping[str, Any]],
    *,
    cache_dir: Path,
    client: HoseClient,
) -> tuple[list[dict[str, Any]], Counter[str]]:
    """Resolve every selected item while keeping metadata-only and error rows explicit."""
    rows: list[dict[str, Any]] = []
    cache_actions: Counter[str] = Counter()
    for record in selected:
        base = _base_output(record)
        document_id = str(record.get("document_id"))
        if record.get("download_status") == "direct_pdf_ready":
            file_url = record.get("file_url")
            if not isinstance(file_url, str) or not file_url.startswith(
                "https://staticfile.hsx.vn/"
            ):
                raise AttachmentResolverError(
                    f"{document_id}: direct PDF URL is not an official static file."
                )
            attachment_id = f"{document_id}__{hashlib.sha256(file_url.encode()).hexdigest()[:16]}"
            rows.append(
                {
                    **base,
                    "attachment_id": attachment_id,
                    "available_at": record.get("available_at"),
                    "file_name": record.get("title"),
                    "file_url": file_url,
                    "reported_file_type": "application/pdf",
                    "resolution_status": "resolved",
                    "resolution_error": "",
                }
            )
            cache_actions["direct"] += 1
            continue

        try:
            items, cache_action = _load_or_fetch_attachment_catalog(
                record, cache_dir=cache_dir, client=client
            )
            cache_actions[cache_action] += 1
            seen_urls: set[str] = set()
            for item in items:
                file_url = _official_file_url(item.get("filePath"))
                if file_url in seen_urls:
                    continue
                seen_urls.add(file_url)
                attachment_id = (
                    f"{document_id}__{hashlib.sha256(file_url.encode()).hexdigest()[:16]}"
                )
                rows.append(
                    {
                        **base,
                        "attachment_id": attachment_id,
                        "available_at": _attachment_available_at(
                            str(record.get("available_at")), item
                        ),
                        "file_name": item.get("fileName"),
                        "file_url": file_url,
                        "reported_file_type": item.get("fileType") or "",
                        "resolution_status": "resolved",
                        "resolution_error": "",
                    }
                )
            if not seen_urls:
                rows.append(
                    {
                        **base,
                        "attachment_id": f"{document_id}__metadata_only",
                        "available_at": record.get("available_at"),
                        "file_name": None,
                        "file_url": None,
                        "reported_file_type": "",
                        "resolution_status": "metadata_only",
                        "resolution_error": "HOSE attachment catalog returned no files.",
                    }
                )
        except AttachmentResolverError as exc:
            cache_actions["error"] += 1
            rows.append(
                {
                    **base,
                    "attachment_id": f"{document_id}__resolution_error",
                    "available_at": record.get("available_at"),
                    "file_name": None,
                    "file_url": None,
                    "reported_file_type": "",
                    "resolution_status": "error",
                    "resolution_error": str(exc),
                }
            )
    return sorted(
        rows,
        key=lambda row: (
            str(row["ticker"]),
            str(row["available_at"]),
            str(row["attachment_id"]),
        ),
    ), cache_actions


def write_resolution(
    rows: Sequence[Mapping[str, Any]],
    *,
    output_path: Path,
    summary_path: Path,
    selection_path: Path,
    selected_document_count: int,
    cache_actions: Mapping[str, int],
) -> dict[str, Any]:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    temporary = output_path.with_suffix(output_path.suffix + ".tmp")
    with temporary.open("w", encoding="utf-8", newline="\n") as handle:
        for row in rows:
            handle.write(
                json.dumps(
                    {field: row.get(field) for field in OUTPUT_FIELDS},
                    ensure_ascii=False,
                    sort_keys=True,
                    separators=(",", ":"),
                )
                + "\n"
            )
    os.replace(temporary, output_path)
    status_counts = Counter(str(row["resolution_status"]) for row in rows)
    resolved_parent_count = len(
        {
            str(row["parent_document_id"])
            for row in rows
            if row["resolution_status"] == "resolved"
        }
    )
    payload = {
        "schema_version": 1,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "selected_document_count": selected_document_count,
        "resolved_parent_document_count": resolved_parent_count,
        "attachment_manifest_row_count": len(rows),
        "resolution_status_counts": dict(sorted(status_counts.items())),
        "cache_action_counts": dict(sorted(cache_actions.items())),
        "input_sha256": {"selection_manifest": _sha256(selection_path)},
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
    parser = argparse.ArgumentParser(description="Resolve selected HOSE attachments")
    parser.add_argument(
        "--selection", default="data/documents/vn30_selected_corpus_2022_2025.jsonl"
    )
    parser.add_argument("--cache-dir", default="data/cache/hose_attachments")
    parser.add_argument(
        "--output", default="data/documents/vn30_resolved_attachments_2022_2025.jsonl"
    )
    parser.add_argument(
        "--summary",
        default="data/documents/vn30_resolved_attachments_2022_2025_summary.json",
    )
    parser.add_argument("--delay-seconds", type=float, default=0.15)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    selection_path = Path(args.selection)
    selected = load_selection(selection_path)
    rows, cache_actions = resolve_attachments(
        selected,
        cache_dir=Path(args.cache_dir),
        client=HoseClient(delay_seconds=args.delay_seconds),
    )
    summary = write_resolution(
        rows,
        output_path=Path(args.output),
        summary_path=Path(args.summary),
        selection_path=selection_path,
        selected_document_count=len(selected),
        cache_actions=cache_actions,
    )
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 1 if summary["resolution_status_counts"].get("error", 0) else 0


if __name__ == "__main__":
    raise SystemExit(main())
