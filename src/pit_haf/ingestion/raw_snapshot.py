"""Download immutable raw snapshots for documents in the official manifest."""

from __future__ import annotations

import argparse
import hashlib
import html
import json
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
    parser.add_argument("--limit", type=int)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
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
    if args.document_id:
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
    batch_time = datetime.now(timezone.utc)
    snapshots: list[RawSnapshot] = []
    failures: list[dict[str, str]] = []
    for document in documents:
        try:
            snapshots.append(
                capture_document_snapshot(
                    document,
                    args.output,
                    allowed_hosts=allowed_hosts,
                    retrieved_at=batch_time,
                )
            )
        except RawSnapshotError as exc:
            failures.append(
                {
                    "document_id": document.document_id,
                    "source_url": document.source_url or "",
                    "error": str(exc),
                }
            )
    print(
        json.dumps(
            {
                "retrieved_at": batch_time.isoformat(),
                "snapshots": [
                    {
                        "document_id": snapshot.document_id,
                        "content_type": snapshot.content_type,
                        "content_validation": snapshot.content_validation,
                        "byte_length": snapshot.byte_length,
                        "raw_sha256": snapshot.raw_sha256,
                        "blob_path": str(snapshot.blob_path),
                        "metadata_path": str(snapshot.metadata_path),
                    }
                    for snapshot in snapshots
                ],
                "failures": failures,
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
