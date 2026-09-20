"""Download immutable raw snapshots for documents in the official manifest."""

from __future__ import annotations

import argparse
import csv
import hashlib
import html
import json
import os
import re
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from pit_haf.ingestion.document_manifest import load_document_manifest
from pit_haf.retrieval.temporal_store import TemporalDocument

DEFAULT_MAX_BYTES = 30 * 1024 * 1024
DEFAULT_TIMEOUT_SECONDS = 30.0
SAFE_PATH_COMPONENT = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*")
SUPPORTED_MEDIA_TYPES = {
    "application/pdf": "pdf",
    "text/html": "html",
}


class RawSnapshotError(RuntimeError):
    """Raised when a source cannot be captured without breaking the audit contract."""


@dataclass(frozen=True)
class DownloadedResource:
    """Raw HTTP response returned by an injectable transport."""

    final_url: str
    status_code: int
    headers: Mapping[str, str]
    content: bytes


@dataclass(frozen=True)
class RawSnapshot:
    """Paths and identifiers for one immutable retrieval event."""

    document_id: str
    version: int
    retrieved_at: datetime
    content_type: str
    content_validation: str
    byte_length: int
    raw_sha256: str
    source_url: str
    final_url: str
    blob_path: Path
    metadata_path: Path


@dataclass(frozen=True)
class SnapshotFailure:
    """One explicit failure in a resumable snapshot batch."""

    document_id: str
    source_url: str
    error: str


@dataclass(frozen=True)
class SnapshotBatchResult:
    """Captured, reused, failed and quota-deferred work for one batch."""

    retrieved_at: datetime
    captured: tuple[RawSnapshot, ...]
    reused: tuple[RawSnapshot, ...]
    failures: tuple[SnapshotFailure, ...]
    deferred_document_ids: tuple[str, ...]
    new_bytes: int
    max_total_bytes: int | None


SnapshotTransport = Callable[
    [str, frozenset[str], float, int],
    DownloadedResource,
]


def _validate_https_url(url: str, allowed_hosts: frozenset[str]) -> str:
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme.casefold() != "https" or not parsed.hostname:
        raise RawSnapshotError("Snapshot URL must be an absolute HTTPS URL.")
    if parsed.username is not None or parsed.password is not None:
        raise RawSnapshotError("Snapshot URL must not contain credentials.")
    if parsed.hostname.casefold() not in allowed_hosts:
        raise RawSnapshotError(f"Snapshot source host {parsed.hostname!r} is not allowed.")
    return url


class _AllowlistRedirectHandler(urllib.request.HTTPRedirectHandler):
    def __init__(self, allowed_hosts: frozenset[str]) -> None:
        self.allowed_hosts = allowed_hosts

    def redirect_request(
        self,
        req: urllib.request.Request,
        fp: Any,
        code: int,
        msg: str,
        headers: Mapping[str, str],
        newurl: str,
    ) -> urllib.request.Request | None:
        absolute_url = urllib.parse.urljoin(req.full_url, newurl)
        _validate_https_url(absolute_url, self.allowed_hosts)
        return super().redirect_request(req, fp, code, msg, headers, absolute_url)


def _default_transport(
    url: str,
    allowed_hosts: frozenset[str],
    timeout_seconds: float,
    max_bytes: int,
) -> DownloadedResource:
    parsed_url = urllib.parse.urlsplit(url)
    request_url = urllib.parse.urlunsplit(
        (
            parsed_url.scheme,
            parsed_url.netloc,
            urllib.parse.quote(urllib.parse.unquote(parsed_url.path), safe="/%:@"),
            urllib.parse.quote_plus(
                urllib.parse.unquote_plus(parsed_url.query), safe="=&%:@"
            ),
            parsed_url.fragment,
        )
    )
    request = urllib.request.Request(
        request_url,
        headers={
            "Accept": "text/html,application/pdf;q=0.9,*/*;q=0.1",
            "User-Agent": "PiT-HAF-research-snapshot/0.1",
        },
    )
    opener = urllib.request.build_opener(_AllowlistRedirectHandler(allowed_hosts))
    try:
        with opener.open(request, timeout=timeout_seconds) as response:
            final_url = response.geturl()
            status_code = response.getcode()
            headers = {key.casefold(): value for key, value in response.headers.items()}
            announced_length = headers.get("content-length")
            if announced_length is not None:
                try:
                    if int(announced_length) > max_bytes:
                        raise RawSnapshotError(
                            f"Source announced {announced_length} bytes; limit is {max_bytes}."
                        )
                except ValueError as exc:
                    raise RawSnapshotError("Source returned an invalid Content-Length header.") from exc
            content = response.read(max_bytes + 1)
    except RawSnapshotError:
        raise
    except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError, OSError) as exc:
        raise RawSnapshotError(f"Cannot download {url}: {exc}") from exc

    return DownloadedResource(
        final_url=final_url,
        status_code=status_code,
        headers=headers,
        content=content,
    )


def _safe_component(value: str, field_name: str) -> str:
    if not SAFE_PATH_COMPONENT.fullmatch(value) or value in {".", ".."}:
        raise RawSnapshotError(f"{field_name} is not safe for a snapshot path.")
    return value


def _normalize_retrieved_at(value: datetime | None) -> datetime:
    retrieved_at = value or datetime.now(timezone.utc)
    if retrieved_at.tzinfo is None or retrieved_at.utcoffset() is None:
        raise RawSnapshotError("retrieved_at must include a timezone.")
    return retrieved_at.astimezone(timezone.utc)


def _media_type(headers: Mapping[str, str], content: bytes) -> str:
    raw_content_type = next(
        (value for key, value in headers.items() if key.casefold() == "content-type"),
        "",
    )
    media_type = raw_content_type.split(";", 1)[0].strip().casefold()
    if media_type == "application/octet-stream" and content.startswith(b"%PDF-"):
        return "application/pdf"
    if media_type not in SUPPORTED_MEDIA_TYPES:
        raise RawSnapshotError(f"Unsupported snapshot Content-Type: {media_type or 'missing'}.")
    return media_type


def _validate_resource_identity(
    document: TemporalDocument,
    content_type: str,
    content: bytes,
) -> str:
    if content_type == "application/pdf":
        if not content.startswith(b"%PDF-"):
            raise RawSnapshotError("PDF snapshot does not start with the PDF signature.")
        return "pdf_signature_present"

    decoded_html = content.decode("utf-8", errors="replace")
    normalized_html = re.sub(r"\s+", " ", html.unescape(decoded_html)).casefold()
    normalized_title = re.sub(r"\s+", " ", html.unescape(document.title)).casefold()
    if normalized_title not in normalized_html:
        raise RawSnapshotError(
            f"HTML snapshot does not contain the expected title: {document.title!r}."
        )
    return "manifest_title_present"


def _write_immutable(path: Path, content: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        with path.open("xb") as stream:
            stream.write(content)
    except FileExistsError:
        if path.read_bytes() != content:
            raise RawSnapshotError(f"Immutable snapshot path has different content: {path}")


def load_existing_snapshot(
    document: TemporalDocument,
    output_root: str | Path,
    *,
    allowed_hosts: set[str] | frozenset[str],
) -> RawSnapshot | None:
    """Return the newest verified local snapshot, or None when none was captured."""
    root = Path(output_root).resolve()
    ticker = _safe_component(document.ticker, "ticker")
    document_id = _safe_component(document.document_id, "document_id")
    records_dir = root / ticker / document_id / f"v{document.version}" / "records"
    metadata_paths = sorted(records_dir.glob("*.json")) if records_dir.is_dir() else []
    if not metadata_paths:
        return None
    normalized_hosts = frozenset(host.casefold() for host in allowed_hosts)
    if not normalized_hosts:
        raise RawSnapshotError("At least one allowed source host is required.")
    candidates: list[tuple[datetime, Path, dict[str, Any]]] = []
    try:
        for metadata_path in metadata_paths:
            payload = json.loads(metadata_path.read_text(encoding="utf-8"))
            if not isinstance(payload, dict):
                raise RawSnapshotError(
                    f"Snapshot metadata must be an object: {metadata_path}"
                )
            retrieved_value = payload.get("retrieved_at")
            if not isinstance(retrieved_value, str):
                raise RawSnapshotError(f"Snapshot has no retrieved_at: {metadata_path}")
            retrieved_at = datetime.fromisoformat(retrieved_value)
            if retrieved_at.tzinfo is None or retrieved_at.utcoffset() is None:
                raise RawSnapshotError(
                    f"Snapshot retrieved_at needs timezone: {metadata_path}"
                )
            candidates.append(
                (retrieved_at.astimezone(timezone.utc), metadata_path, payload)
            )
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        raise RawSnapshotError(f"Cannot validate existing snapshot: {exc}") from exc

    retrieved_at, metadata_path, metadata = max(candidates, key=lambda item: item[0])
    if metadata.get("document_id") != document.document_id:
        raise RawSnapshotError("Existing snapshot document_id mismatch.")
    if metadata.get("document_version") != document.version:
        raise RawSnapshotError("Existing snapshot document_version mismatch.")
    if metadata.get("manifest_content_hash") != document.content_hash:
        raise RawSnapshotError("Existing snapshot manifest content hash mismatch.")
    source_url = metadata.get("source_url")
    final_url = metadata.get("final_url")
    if source_url != document.source_url:
        raise RawSnapshotError("Existing snapshot source URL mismatch.")
    if not isinstance(source_url, str) or not isinstance(final_url, str):
        raise RawSnapshotError("Existing snapshot has invalid source URLs.")
    _validate_https_url(source_url, normalized_hosts)
    _validate_https_url(final_url, normalized_hosts)
    content_type = metadata.get("content_type")
    if not isinstance(content_type, str) or content_type not in SUPPORTED_MEDIA_TYPES:
        raise RawSnapshotError("Existing snapshot has unsupported content type.")
    relative_value = metadata.get("blob_path")
    if not isinstance(relative_value, str) or not relative_value:
        raise RawSnapshotError("Existing snapshot has no blob_path.")
    relative_path = Path(relative_value)
    if relative_path.is_absolute():
        raise RawSnapshotError("Existing snapshot blob_path must be relative.")
    blob_path = (root / relative_path).resolve()
    if not blob_path.is_relative_to(root):
        raise RawSnapshotError("Existing snapshot blob_path escapes raw root.")
    try:
        content = blob_path.read_bytes()
    except OSError as exc:
        raise RawSnapshotError(f"Cannot read existing snapshot blob: {exc}") from exc
    byte_length = metadata.get("byte_length")
    if (
        not isinstance(byte_length, int)
        or isinstance(byte_length, bool)
        or byte_length < 1
        or len(content) != byte_length
    ):
        raise RawSnapshotError("Existing snapshot byte length mismatch.")
    raw_sha256 = metadata.get("raw_sha256")
    actual_sha256 = hashlib.sha256(content).hexdigest()
    if not isinstance(raw_sha256, str) or raw_sha256 != actual_sha256:
        raise RawSnapshotError("Existing snapshot raw SHA-256 mismatch.")
    content_validation = _validate_resource_identity(document, content_type, content)
    if metadata.get("content_validation") != content_validation:
        raise RawSnapshotError("Existing snapshot content validation mismatch.")
    return RawSnapshot(
        document_id=document.document_id,
        version=document.version,
        retrieved_at=retrieved_at,
        content_type=content_type,
        content_validation=content_validation,
        byte_length=byte_length,
        raw_sha256=raw_sha256,
        source_url=source_url,
        final_url=final_url,
        blob_path=blob_path,
        metadata_path=metadata_path,
    )


def capture_document_snapshot(
    document: TemporalDocument,
    output_root: str | Path,
    *,
    allowed_hosts: set[str] | frozenset[str],
    retrieved_at: datetime | None = None,
    timeout_seconds: float = DEFAULT_TIMEOUT_SECONDS,
    max_bytes: int = DEFAULT_MAX_BYTES,
    transport: SnapshotTransport | None = None,
) -> RawSnapshot:
    """Download one document and record a content-addressed retrieval event."""
    if not document.source_url:
        raise RawSnapshotError(f"Document {document.document_id} has no source_url.")
    normalized_hosts = frozenset(host.casefold() for host in allowed_hosts)
    if not normalized_hosts:
        raise RawSnapshotError("At least one allowed source host is required.")
    if not isinstance(max_bytes, int) or isinstance(max_bytes, bool) or max_bytes < 1:
        raise RawSnapshotError("max_bytes must be a positive integer.")
    if timeout_seconds <= 0:
        raise RawSnapshotError("timeout_seconds must be positive.")

    source_url = _validate_https_url(document.source_url, normalized_hosts)
    downloaded = (transport or _default_transport)(
        source_url,
        normalized_hosts,
        timeout_seconds,
        max_bytes,
    )
    final_url = _validate_https_url(downloaded.final_url, normalized_hosts)
    if not 200 <= downloaded.status_code < 300:
        raise RawSnapshotError(f"Snapshot source returned HTTP {downloaded.status_code}.")
    if not downloaded.content:
        raise RawSnapshotError("Snapshot source returned an empty body.")
    if len(downloaded.content) > max_bytes:
        raise RawSnapshotError(
            f"Snapshot body has {len(downloaded.content)} bytes; limit is {max_bytes}."
        )

    content_type = _media_type(downloaded.headers, downloaded.content)
    content_validation = _validate_resource_identity(
        document,
        content_type,
        downloaded.content,
    )
    normalized_retrieved_at = _normalize_retrieved_at(retrieved_at)
    raw_sha256 = hashlib.sha256(downloaded.content).hexdigest()
    ticker = _safe_component(document.ticker, "ticker")
    document_id = _safe_component(document.document_id, "document_id")
    version = document.version
    root = Path(output_root).resolve()
    document_root = root / ticker / document_id / f"v{version}"
    extension = SUPPORTED_MEDIA_TYPES[content_type]
    blob_path = document_root / "blobs" / f"{raw_sha256}.{extension}"
    timestamp = normalized_retrieved_at.strftime("%Y%m%dT%H%M%S%fZ")
    metadata_path = document_root / "records" / f"{timestamp}__{raw_sha256}.json"

    metadata = {
        "schema_version": 1,
        "document_id": document.document_id,
        "document_version": version,
        "ticker": document.ticker,
        "manifest_content_hash": document.content_hash,
        "source_url": source_url,
        "final_url": final_url,
        "event_time": document.event_time.isoformat(),
        "available_at": document.available_at.isoformat(),
        "retrieved_at": normalized_retrieved_at.isoformat(),
        "status_code": downloaded.status_code,
        "content_type": content_type,
        "content_validation": content_validation,
        "byte_length": len(downloaded.content),
        "raw_sha256": raw_sha256,
        "blob_path": blob_path.relative_to(root).as_posix(),
        "etag": next(
            (value for key, value in downloaded.headers.items() if key.casefold() == "etag"),
            None,
        ),
        "last_modified": next(
            (
                value
                for key, value in downloaded.headers.items()
                if key.casefold() == "last-modified"
            ),
            None,
        ),
    }
    metadata_bytes = (
        json.dumps(metadata, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
    ).encode("utf-8")
    _write_immutable(blob_path, downloaded.content)
    _write_immutable(metadata_path, metadata_bytes)

    return RawSnapshot(
        document_id=document.document_id,
        version=version,
        retrieved_at=normalized_retrieved_at,
        content_type=content_type,
        content_validation=content_validation,
        byte_length=len(downloaded.content),
        raw_sha256=raw_sha256,
        source_url=source_url,
        final_url=final_url,
        blob_path=blob_path,
        metadata_path=metadata_path,
    )


def capture_document_snapshots(
    documents: Sequence[TemporalDocument],
    output_root: str | Path,
    *,
    allowed_hosts: set[str] | frozenset[str],
    retrieved_at: datetime | None = None,
    transport: SnapshotTransport | None = None,
) -> list[RawSnapshot]:
    """Capture every document using one retrieval timestamp for the batch."""
    batch_time = _normalize_retrieved_at(retrieved_at)
    return [
        capture_document_snapshot(
            document,
            output_root,
            allowed_hosts=allowed_hosts,
            retrieved_at=batch_time,
            transport=transport,
        )
        for document in documents
    ]


def capture_snapshot_batch(
    documents: Sequence[TemporalDocument],
    output_root: str | Path,
    *,
    allowed_hosts: set[str] | frozenset[str],
    retrieved_at: datetime | None = None,
    timeout_seconds: float = DEFAULT_TIMEOUT_SECONDS,
    max_bytes: int = DEFAULT_MAX_BYTES,
    max_total_bytes: int | None = None,
    refresh: bool = False,
    transport: SnapshotTransport | None = None,
) -> SnapshotBatchResult:
    """Capture an ordered batch, reusing verified files and respecting a soft quota.

    The quota is checked before each new download. Because the response size is only
    known after download, new_bytes may exceed max_total_bytes by at most one file.
    """
    if max_total_bytes is not None and (
        not isinstance(max_total_bytes, int)
        or isinstance(max_total_bytes, bool)
        or max_total_bytes < 1
    ):
        raise RawSnapshotError("max_total_bytes must be a positive integer.")
    batch_time = _normalize_retrieved_at(retrieved_at)
    captured: list[RawSnapshot] = []
    reused: list[RawSnapshot] = []
    failures: list[SnapshotFailure] = []
    deferred: list[str] = []
    new_bytes = 0
    for document in documents:
        try:
            if not refresh:
                existing = load_existing_snapshot(
                    document,
                    output_root,
                    allowed_hosts=allowed_hosts,
                )
                if existing is not None:
                    reused.append(existing)
                    continue
            if max_total_bytes is not None and new_bytes >= max_total_bytes:
                deferred.append(document.document_id)
                continue
            snapshot = capture_document_snapshot(
                document,
                output_root,
                allowed_hosts=allowed_hosts,
                retrieved_at=batch_time,
                timeout_seconds=timeout_seconds,
                max_bytes=max_bytes,
                transport=transport,
            )
            captured.append(snapshot)
            new_bytes += snapshot.byte_length
        except RawSnapshotError as exc:
            failures.append(
                SnapshotFailure(
                    document_id=document.document_id,
                    source_url=document.source_url or "",
                    error=str(exc),
                )
            )
    return SnapshotBatchResult(
        retrieved_at=batch_time,
        captured=tuple(captured),
        reused=tuple(reused),
        failures=tuple(failures),
        deferred_document_ids=tuple(deferred),
        new_bytes=new_bytes,
        max_total_bytes=max_total_bytes,
    )


def _load_ordered_document_ids(path: Path) -> list[str]:
    try:
        with path.open("r", encoding="utf-8-sig", newline="") as handle:
            reader = csv.DictReader(handle)
            if reader.fieldnames is None or "document_id" not in reader.fieldnames:
                raise RawSnapshotError("ID file must contain a document_id column.")
            identities = [str(row.get("document_id") or "").strip() for row in reader]
    except OSError as exc:
        raise RawSnapshotError(f"Cannot read ID file {path}: {exc}") from exc
    if not identities or any(not identity for identity in identities):
        raise RawSnapshotError("ID file contains no usable document IDs.")
    if len(identities) != len(set(identities)):
        raise RawSnapshotError("ID file contains duplicate document IDs.")
    return identities


def _snapshot_payload(snapshot: RawSnapshot) -> dict[str, object]:
    return {
        "document_id": snapshot.document_id,
        "content_type": snapshot.content_type,
        "content_validation": snapshot.content_validation,
        "byte_length": snapshot.byte_length,
        "raw_sha256": snapshot.raw_sha256,
        "blob_path": str(snapshot.blob_path),
        "metadata_path": str(snapshot.metadata_path),
    }


def _batch_payload(batch: SnapshotBatchResult) -> dict[str, object]:
    return {
        "schema_version": 1,
        "retrieved_at": batch.retrieved_at.isoformat(),
        "quota_policy": (
            "soft quota checked before each new download; may exceed by one file"
            if batch.max_total_bytes is not None
            else "unlimited"
        ),
        "max_total_bytes": batch.max_total_bytes,
        "new_bytes": batch.new_bytes,
        "captured_count": len(batch.captured),
        "reused_count": len(batch.reused),
        "failure_count": len(batch.failures),
        "deferred_count": len(batch.deferred_document_ids),
        "captured": [_snapshot_payload(snapshot) for snapshot in batch.captured],
        "reused": [_snapshot_payload(snapshot) for snapshot in batch.reused],
        "failures": [
            {
                "document_id": failure.document_id,
                "source_url": failure.source_url,
                "error": failure.error,
            }
            for failure in batch.failures
        ],
        "deferred_document_ids": list(batch.deferred_document_ids),
    }


def _write_json_atomic(path: Path, payload: Mapping[str, object]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    os.replace(temporary, path)


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--manifest",
        type=Path,
        default=Path("data/documents/fpt_official_2024.jsonl"),
    )
    parser.add_argument("--output", type=Path, default=Path("data/raw"))
    parser.add_argument("--ticker")
    parser.add_argument("--allowed-host", action="append", default=["fpt.com"])
    parser.add_argument("--document-id", action="append", default=[])
    parser.add_argument("--id-file", type=Path)
    parser.add_argument("--limit", type=int)
    parser.add_argument("--max-bytes", type=int, default=DEFAULT_MAX_BYTES)
    parser.add_argument("--max-total-bytes", type=int)
    parser.add_argument("--timeout-seconds", type=float, default=DEFAULT_TIMEOUT_SECONDS)
    parser.add_argument("--refresh", action="store_true")
    parser.add_argument("--summary", type=Path)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    if args.document_id and args.id_file:
        raise RawSnapshotError("Use either --document-id or --id-file, not both.")
    allowed_hosts = set(args.allowed_host)
    documents = load_document_manifest(
        args.manifest,
        allowed_hosts=allowed_hosts,
    )
    if args.ticker:
        ticker = args.ticker.strip().upper()
        documents = [document for document in documents if document.ticker == ticker]
        if not documents:
            raise RawSnapshotError(f"Manifest has no documents for ticker {ticker}.")
    if args.id_file:
        ordered_ids = _load_ordered_document_ids(args.id_file)
        documents_by_id = {document.document_id: document for document in documents}
        missing = set(ordered_ids) - set(documents_by_id)
        if missing:
            raise RawSnapshotError(
                f"Requested document_id not found: {', '.join(sorted(missing))}."
            )
        documents = [documents_by_id[document_id] for document_id in ordered_ids]
    elif args.document_id:
        wanted = set(args.document_id)
        documents = [document for document in documents if document.document_id in wanted]
        missing = wanted - {document.document_id for document in documents}
        if missing:
            raise RawSnapshotError(
                f"Requested document_id not found: {', '.join(sorted(missing))}."
            )
    if args.limit is not None:
        if args.limit < 1:
            raise RawSnapshotError("limit must be positive.")
        documents = documents[: args.limit]
    batch = capture_snapshot_batch(
        documents,
        args.output,
        allowed_hosts=allowed_hosts,
        timeout_seconds=args.timeout_seconds,
        max_bytes=args.max_bytes,
        max_total_bytes=args.max_total_bytes,
        refresh=args.refresh,
    )
    payload = _batch_payload(batch)
    if args.summary:
        _write_json_atomic(args.summary, payload)
    console_payload = {
        key: payload[key]
        for key in (
            "retrieved_at",
            "quota_policy",
            "max_total_bytes",
            "new_bytes",
            "captured_count",
            "reused_count",
            "failure_count",
            "deferred_count",
        )
    }
    console_payload["failures"] = payload["failures"]
    if args.summary:
        console_payload["summary_path"] = args.summary.as_posix()
    print(json.dumps(console_payload, ensure_ascii=False, indent=2))
    return 1 if batch.failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
