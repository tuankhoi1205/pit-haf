"""Build time-aware retrieval chunks from verified raw source snapshots."""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from html.parser import HTMLParser
from pathlib import Path
from typing import Any

from pit_haf.retrieval.temporal_store import TemporalDocument

DEFAULT_CHUNK_CHARS = 1_600
BLOCK_TAGS = {
    "blockquote",
    "div",
    "h1",
    "h2",
    "h3",
    "h4",
    "h5",
    "h6",
    "li",
    "p",
    "section",
}
IGNORED_TAGS = {"noscript", "script", "style", "svg"}
STOP_BLOCK_PREFIXES = (
    "back to news",
    "latest news",
    "quay lại trang tin tức",
    "share this article",
    "tin mới nhất",
    "chia sẻ bài viết",
)
SHA256_PATTERN = re.compile(r"[0-9a-f]{64}")


class RawCorpusError(RuntimeError):
    """Raised when raw evidence cannot be trusted or converted into chunks."""


class RawCorpusMissingError(RawCorpusError):
    """Raised when no captured snapshot exists for a manifest document."""


@dataclass(frozen=True)
class RawSourceAudit:
    """Provenance of the raw snapshot used to create retrieval chunks."""

    document_id: str
    version: int
    retrieved_at: datetime
    content_type: str
    content_validation: str
    byte_length: int
    raw_sha256: str
    blob_path: Path
    metadata_path: Path
    chunk_count: int


@dataclass(frozen=True)
class RawCorpusBuild:
    """Generated temporal chunks and their source-level audit records."""

    documents: tuple[TemporalDocument, ...]
    sources: tuple[RawSourceAudit, ...]


class _ArticleBodyParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.capture_depth = 0
        self.ignored_depth = 0
        self.current_text: list[str] = []
        self.blocks: list[str] = []
        self.stopped = False

    def _flush(self) -> None:
        text = re.sub(r"\s+", " ", " ".join(self.current_text)).strip()
        if text.casefold().startswith(STOP_BLOCK_PREFIXES):
            self.stopped = True
            self.current_text.clear()
            return
        if self.stopped:
            self.current_text.clear()
            return
        if text and (not self.blocks or text != self.blocks[-1]):
            self.blocks.append(text)
        self.current_text.clear()

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        normalized_tag = tag.casefold()
        if self.capture_depth == 0:
            classes = dict(attrs).get("class") or ""
            if "article-body" in classes.split():
                self.capture_depth = 1
            return

        self.capture_depth += 1
        if self.ignored_depth:
            self.ignored_depth += 1
        elif normalized_tag in IGNORED_TAGS:
            self.ignored_depth = 1
        elif normalized_tag == "br":
            self._flush()

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if self.capture_depth and not self.ignored_depth and tag.casefold() == "br":
            self._flush()

    def handle_endtag(self, tag: str) -> None:
        if self.capture_depth == 0:
            return
        normalized_tag = tag.casefold()
        if self.ignored_depth:
            self.ignored_depth -= 1
        elif normalized_tag in BLOCK_TAGS:
            self._flush()
        self.capture_depth -= 1
        if self.capture_depth == 0:
            self._flush()

    def handle_data(self, data: str) -> None:
        if self.capture_depth and not self.ignored_depth and not self.stopped and data.strip():
            self.current_text.append(data)


def extract_fpt_article_text(content: bytes) -> str:
    """Extract only the FPT article body, excluding navigation and related news."""
    parser = _ArticleBodyParser()
    try:
        parser.feed(content.decode("utf-8", errors="strict"))
        parser.close()
    except (UnicodeDecodeError, ValueError) as exc:
        raise RawCorpusError(f"Cannot parse raw HTML as UTF-8: {exc}") from exc
    text = "\n\n".join(parser.blocks).strip()
    if not text:
        raise RawCorpusError("Raw HTML does not contain a non-empty article-body element.")
    return text


def _split_oversized_paragraph(paragraph: str, max_chars: int) -> list[str]:
    words = paragraph.split()
    pieces: list[str] = []
    current: list[str] = []
    current_length = 0
    for word in words:
        if len(word) > max_chars:
            if current:
                pieces.append(" ".join(current))
                current = []
                current_length = 0
            pieces.extend(word[index : index + max_chars] for index in range(0, len(word), max_chars))
            continue
        added_length = len(word) + (1 if current else 0)
        if current and current_length + added_length > max_chars:
            pieces.append(" ".join(current))
            current = [word]
            current_length = len(word)
        else:
            current.append(word)
            current_length += added_length
    if current:
        pieces.append(" ".join(current))
    return pieces


def split_retrieval_chunks(text: str, max_chars: int = DEFAULT_CHUNK_CHARS) -> list[str]:
    """Create deterministic paragraph-aware chunks with a strict size ceiling."""
    if not isinstance(max_chars, int) or isinstance(max_chars, bool) or max_chars < 100:
        raise RawCorpusError("max_chars must be an integer of at least 100.")
    paragraphs = [part.strip() for part in re.split(r"\n\s*\n", text) if part.strip()]
    units = [
        piece
        for paragraph in paragraphs
        for piece in (
            [paragraph]
            if len(paragraph) <= max_chars
            else _split_oversized_paragraph(paragraph, max_chars)
        )
    ]
    chunks: list[str] = []
    current: list[str] = []
    current_length = 0
    for unit in units:
        added_length = len(unit) + (2 if current else 0)
        if current and current_length + added_length > max_chars:
            chunks.append("\n\n".join(current))
            current = [unit]
            current_length = len(unit)
        else:
            current.append(unit)
            current_length += added_length
    if current:
        chunks.append("\n\n".join(current))
    if not chunks:
        raise RawCorpusError("Cannot create chunks from empty extracted text.")
    return chunks


def _load_json_object(path: Path) -> dict[str, Any]:
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise RawCorpusError(f"Cannot read snapshot metadata {path}: {exc}") from exc
    if not isinstance(payload, dict):
        raise RawCorpusError(f"Snapshot metadata must be a JSON object: {path}")
    return payload


def _parse_aware_datetime(value: Any, field_name: str, path: Path) -> datetime:
    if not isinstance(value, str):
        raise RawCorpusError(f"{field_name} must be an ISO timestamp in {path}.")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise RawCorpusError(f"{field_name} must be an ISO timestamp in {path}.") from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise RawCorpusError(f"{field_name} must include a timezone in {path}.")
    return parsed


def _latest_snapshot_metadata(
    document: TemporalDocument,
    raw_root: Path,
) -> tuple[Path, dict[str, Any], datetime]:
    records_root = (
        raw_root
        / document.ticker
        / document.document_id
        / f"v{document.version}"
        / "records"
    )
    metadata_paths = list(records_root.glob("*.json"))
    if not metadata_paths:
        raise RawCorpusMissingError(
            f"No raw snapshot record for {document.document_id} v{document.version}."
        )
    candidates = [
        (
            path,
            payload,
            _parse_aware_datetime(payload.get("retrieved_at"), "retrieved_at", path),
        )
        for path in metadata_paths
        for payload in [_load_json_object(path)]
    ]
    return max(candidates, key=lambda candidate: candidate[2])


def _verified_snapshot(
    document: TemporalDocument,
    raw_root: Path,
) -> tuple[bytes, dict[str, Any], Path, Path, datetime]:
    metadata_path, metadata, retrieved_at = _latest_snapshot_metadata(document, raw_root)
    if metadata.get("document_id") != document.document_id:
        raise RawCorpusError(f"Snapshot document_id mismatch in {metadata_path}.")
    if metadata.get("document_version") != document.version:
        raise RawCorpusError(f"Snapshot document_version mismatch in {metadata_path}.")
    if metadata.get("manifest_content_hash") != document.content_hash:
        raise RawCorpusError(f"Snapshot manifest hash mismatch in {metadata_path}.")
    if metadata.get("content_validation") not in {
        "manifest_title_present",
        "pdf_signature_present",
    }:
        raise RawCorpusError(f"Snapshot has no accepted content validation in {metadata_path}.")

    raw_sha256 = metadata.get("raw_sha256")
    if not isinstance(raw_sha256, str) or not SHA256_PATTERN.fullmatch(raw_sha256):
        raise RawCorpusError(f"Snapshot has an invalid SHA-256 in {metadata_path}.")
    relative_blob_path = metadata.get("blob_path")
    if not isinstance(relative_blob_path, str) or not relative_blob_path:
        raise RawCorpusError(f"Snapshot has no blob_path in {metadata_path}.")
    relative_path = Path(relative_blob_path)
    if relative_path.is_absolute():
        raise RawCorpusError(f"Snapshot blob_path must be relative in {metadata_path}.")
    blob_path = (raw_root / relative_path).resolve()
    if not blob_path.is_relative_to(raw_root):
        raise RawCorpusError(f"Snapshot blob_path escapes raw root in {metadata_path}.")
    try:
        content = blob_path.read_bytes()
    except OSError as exc:
        raise RawCorpusError(f"Cannot read snapshot blob {blob_path}: {exc}") from exc
    if len(content) != metadata.get("byte_length"):
        raise RawCorpusError(f"Snapshot byte length mismatch for {blob_path}.")
    if hashlib.sha256(content).hexdigest() != raw_sha256:
        raise RawCorpusError(f"Snapshot SHA-256 mismatch for {blob_path}.")
    return content, metadata, blob_path, metadata_path, retrieved_at


def build_raw_snapshot_corpus(
    source_documents: Sequence[TemporalDocument],
    raw_root: str | Path,
    *,
    max_chunk_chars: int = DEFAULT_CHUNK_CHARS,
) -> RawCorpusBuild:
    """Verify latest raw snapshots and convert their article bodies to temporal chunks."""
    root = Path(raw_root).resolve()
    chunks: list[TemporalDocument] = []
    audits: list[RawSourceAudit] = []
    for source_document in source_documents:
        content, metadata, blob_path, metadata_path, retrieved_at = _verified_snapshot(
            source_document,
            root,
        )
        content_type = metadata.get("content_type")
        if content_type != "text/html":
            raise RawCorpusError(
                f"Text extraction currently supports HTML, got {content_type!r} "
                f"for {source_document.document_id}."
            )
        extracted_text = extract_fpt_article_text(content)
        source_chunks = split_retrieval_chunks(extracted_text, max_chunk_chars)
        raw_sha256 = metadata["raw_sha256"]
        for chunk_number, chunk_text in enumerate(source_chunks, start=1):
            chunks.append(
                TemporalDocument(
                    document_id=(
                        f"{source_document.document_id}__chunk_{chunk_number:04d}"
                    ),
                    version=source_document.version,
                    ticker=source_document.ticker,
                    title=(
                        f"{source_document.title} "
                        f"[đoạn {chunk_number}/{len(source_chunks)}]"
                    ),
                    text=chunk_text,
                    source=source_document.source,
                    event_time=source_document.event_time,
                    available_at=source_document.available_at,
                    retrieved_at=retrieved_at,
                    source_url=source_document.source_url,
                    availability_evidence=(
                        f"{source_document.availability_evidence}; "
                        f"raw_sha256={raw_sha256}; "
                        f"chunk={chunk_number}/{len(source_chunks)}"
                    ),
                    is_synthetic=False,
                )
            )
        audits.append(
            RawSourceAudit(
                document_id=source_document.document_id,
                version=source_document.version,
                retrieved_at=retrieved_at,
                content_type=content_type,
                content_validation=metadata["content_validation"],
                byte_length=metadata["byte_length"],
                raw_sha256=raw_sha256,
                blob_path=blob_path,
                metadata_path=metadata_path,
                chunk_count=len(source_chunks),
            )
        )
    return RawCorpusBuild(documents=tuple(chunks), sources=tuple(audits))
