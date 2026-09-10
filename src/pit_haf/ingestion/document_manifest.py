"""Load a checked-in manifest of timestamped source documents."""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from urllib.parse import urlparse

from pit_haf.retrieval.temporal_store import TemporalDocument

REQUIRED_FIELDS = {
    "document_id",
    "version",
    "ticker",
    "title",
    "text",
    "source",
    "event_time",
    "available_at",
    "retrieved_at",
    "source_url",
    "availability_evidence",
    "is_synthetic",
}


class DocumentManifestError(ValueError):
    """Raised when a document manifest cannot satisfy its audit contract."""


def _parse_timestamp(value: object, field_name: str, line_number: int) -> datetime:
    if not isinstance(value, str):
        raise DocumentManifestError(f"Line {line_number}: {field_name} must be an ISO timestamp.")
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise DocumentManifestError(
            f"Line {line_number}: {field_name} must be an ISO timestamp."
        ) from exc


def _validate_source_url(
    value: object,
    allowed_hosts: frozenset[str] | None,
    line_number: int,
) -> str:
    if not isinstance(value, str) or not value.strip():
        raise DocumentManifestError(f"Line {line_number}: source_url is required.")
    source_url = value.strip()
    parsed = urlparse(source_url)
    if parsed.scheme != "https" or not parsed.hostname:
        raise DocumentManifestError(f"Line {line_number}: source_url must be an HTTPS URL.")
    if allowed_hosts is not None and parsed.hostname.casefold() not in allowed_hosts:
        raise DocumentManifestError(
            f"Line {line_number}: source host {parsed.hostname!r} is not allowed."
        )
    return source_url


def load_document_manifest(
    path: str | Path,
    *,
    allowed_hosts: set[str] | frozenset[str] | None = None,
    expected_ticker: str | None = None,
) -> list[TemporalDocument]:
    """Load strict JSONL records and convert them to temporal documents."""
    manifest_path = Path(path)
    if not manifest_path.is_file():
        raise DocumentManifestError(f"Document manifest does not exist: {manifest_path}")
    normalized_hosts = (
        frozenset(host.casefold() for host in allowed_hosts) if allowed_hosts is not None else None
    )
    normalized_ticker = expected_ticker.upper() if expected_ticker is not None else None
    documents: list[TemporalDocument] = []
    seen_versions: set[tuple[str, int]] = set()

    for line_number, raw_line in enumerate(
        manifest_path.read_text(encoding="utf-8").splitlines(),
        start=1,
    ):
        if not raw_line.strip():
            continue
        try:
            payload = json.loads(raw_line)
        except json.JSONDecodeError as exc:
            raise DocumentManifestError(f"Line {line_number}: invalid JSON.") from exc
        if not isinstance(payload, dict):
            raise DocumentManifestError(f"Line {line_number}: each record must be an object.")
        missing = REQUIRED_FIELDS - payload.keys()
        unknown = payload.keys() - REQUIRED_FIELDS
        if missing:
            raise DocumentManifestError(
                f"Line {line_number}: missing fields {', '.join(sorted(missing))}."
            )
        if unknown:
            raise DocumentManifestError(
                f"Line {line_number}: unknown fields {', '.join(sorted(unknown))}."
            )
        if not isinstance(payload["is_synthetic"], bool):
            raise DocumentManifestError(f"Line {line_number}: is_synthetic must be boolean.")
        source_url = _validate_source_url(payload["source_url"], normalized_hosts, line_number)

        try:
            document = TemporalDocument(
                document_id=payload["document_id"],
                version=payload["version"],
                ticker=payload["ticker"],
                title=payload["title"],
                text=payload["text"],
                source=payload["source"],
                event_time=_parse_timestamp(payload["event_time"], "event_time", line_number),
                available_at=_parse_timestamp(
                    payload["available_at"], "available_at", line_number
                ),
                retrieved_at=_parse_timestamp(
                    payload["retrieved_at"], "retrieved_at", line_number
                ),
                source_url=source_url,
                availability_evidence=payload["availability_evidence"],
                is_synthetic=payload["is_synthetic"],
            )
        except (TypeError, ValueError) as exc:
            raise DocumentManifestError(f"Line {line_number}: {exc}") from exc

        if normalized_ticker is not None and document.ticker != normalized_ticker:
            raise DocumentManifestError(
                f"Line {line_number}: expected ticker {normalized_ticker}, got {document.ticker}."
            )
        identity = (document.document_id, document.version)
        if identity in seen_versions:
            raise DocumentManifestError(f"Line {line_number}: duplicate document version {identity}.")
        seen_versions.add(identity)
        documents.append(document)

    if not documents:
        raise DocumentManifestError("Document manifest is empty.")
    return documents
