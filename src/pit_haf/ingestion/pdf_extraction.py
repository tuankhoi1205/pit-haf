"""Extract audited, page-addressable temporal chunks from captured HOSE PDFs."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
from collections import Counter
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pandas as pd
import pypdf
from pypdf import PdfReader

from pit_haf.ingestion.document_manifest import load_document_manifest
from pit_haf.ingestion.raw_corpus import RawCorpusError, split_retrieval_chunks
from pit_haf.ingestion.raw_snapshot import RawSnapshot, RawSnapshotError, load_existing_snapshot
from pit_haf.retrieval.temporal_store import TemporalDocument

DEFAULT_MIN_PAGE_CHARS = 40
DEFAULT_CHUNK_CHARS = 1_600
AUDIT_COLUMNS = (
    "document_id",
    "ticker",
    "status",
    "page_count",
    "text_page_count",
    "text_page_ratio",
    "page_error_count",
    "character_count",
    "chunk_count",
    "raw_sha256",
    "blob_path",
    "error",
)
OCR_QUEUE_COLUMNS = (
    "download_order",
    "document_id",
    "ticker",
    "priority_tier",
    "decision_reference_count",
    "page_count",
    "raw_sha256",
    "blob_path",
)


class PdfExtractionError(RuntimeError):
    """Raised when captured PDF evidence cannot be audited or extracted."""


@dataclass(frozen=True)
class PdfDocumentExtraction:
    """Page coverage and temporal chunks extracted from one verified PDF."""

    document_id: str
    ticker: str
    status: str
    page_count: int
    text_page_count: int
    page_error_count: int
    character_count: int
    raw_sha256: str
    blob_path: Path
    chunks: tuple[TemporalDocument, ...]
    error: str = ""

    @property
    def text_page_ratio(self) -> float:
        return self.text_page_count / self.page_count if self.page_count else 0.0


ReaderFactory = Callable[[Path], Any]


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def normalize_pdf_text(value: str | None) -> str:
    """Normalize layout whitespace while retaining explicit page line boundaries."""
    if not value:
        return ""
    lines = [re.sub(r"\s+", " ", line).strip() for line in value.splitlines()]
    return "\n".join(line for line in lines if line).strip()


def _temporal_chunks_for_page(
    document: TemporalDocument,
    snapshot: RawSnapshot,
    *,
    page_number: int,
    page_text: str,
    max_chunk_chars: int,
) -> list[TemporalDocument]:
    try:
        text_chunks = split_retrieval_chunks(page_text, max_chars=max_chunk_chars)
    except RawCorpusError as exc:
        raise PdfExtractionError(str(exc)) from exc
    chunks: list[TemporalDocument] = []
    for chunk_number, text in enumerate(text_chunks, start=1):
        chunks.append(
            TemporalDocument(
                document_id=(
                    f"{document.document_id}__page_{page_number:04d}"
                    f"__chunk_{chunk_number:04d}"
                ),
                version=document.version,
                ticker=document.ticker,
                title=(
                    f"{document.title} [trang {page_number}, đoạn {chunk_number}]"
                ),
                text=text,
                source="HOSE_OFFICIAL_PDF_TEXT",
                event_time=document.event_time,
                available_at=document.available_at,
                retrieved_at=snapshot.retrieved_at,
                source_url=document.source_url,
                availability_evidence=(
                    f"{document.availability_evidence}; raw_sha256={snapshot.raw_sha256}; "
                    f"page={page_number}; extractor=pypdf-{pypdf.__version__}"
                ),
                is_synthetic=False,
            )
        )
    return chunks


def extract_pdf_snapshot(
    document: TemporalDocument,
    snapshot: RawSnapshot,
    *,
    min_page_chars: int = DEFAULT_MIN_PAGE_CHARS,
    max_chunk_chars: int = DEFAULT_CHUNK_CHARS,
    reader_factory: ReaderFactory = PdfReader,
) -> PdfDocumentExtraction:
    """Extract text pages from a verified snapshot and preserve temporal provenance."""
    if snapshot.document_id != document.document_id:
        raise PdfExtractionError("Snapshot document_id does not match the manifest.")
    if snapshot.content_type != "application/pdf":
        raise PdfExtractionError(
            f"Expected application/pdf, got {snapshot.content_type!r}."
        )
    if (
        not isinstance(min_page_chars, int)
        or isinstance(min_page_chars, bool)
        or min_page_chars < 1
    ):
        raise PdfExtractionError("min_page_chars must be a positive integer.")
    try:
        reader = reader_factory(snapshot.blob_path)
        if bool(getattr(reader, "is_encrypted", False)):
            decrypt_result = reader.decrypt("")
            if not decrypt_result:
                raise PdfExtractionError("PDF is encrypted and has no empty password.")
        page_count = len(reader.pages)
    except PdfExtractionError:
        raise
    except Exception as exc:
        raise PdfExtractionError(f"Cannot open PDF: {exc}") from exc
    if page_count < 1:
        raise PdfExtractionError("PDF has no pages.")

    chunks: list[TemporalDocument] = []
    text_pages = 0
    page_errors = 0
    character_count = 0
    error_messages: list[str] = []
    for page_number, page in enumerate(reader.pages, start=1):
        try:
            page_text = normalize_pdf_text(page.extract_text())
        except Exception as exc:
            page_errors += 1
            error_messages.append(f"page {page_number}: {exc}")
            continue
        character_count += len(page_text)
        if len(page_text) < min_page_chars:
            continue
        text_pages += 1
        chunks.extend(
            _temporal_chunks_for_page(
                document,
                snapshot,
                page_number=page_number,
                page_text=page_text,
                max_chunk_chars=max_chunk_chars,
            )
        )

    if text_pages == 0:
        status = "ocr_required"
    elif text_pages / page_count < 0.5 or page_errors:
        status = "partial_text"
    else:
        status = "text_ready"
    return PdfDocumentExtraction(
        document_id=document.document_id,
        ticker=document.ticker,
        status=status,
        page_count=page_count,
        text_page_count=text_pages,
        page_error_count=page_errors,
        character_count=character_count,
        raw_sha256=snapshot.raw_sha256,
        blob_path=snapshot.blob_path,
        chunks=tuple(chunks),
        error="; ".join(error_messages),
    )


def _error_extraction(
    document: TemporalDocument,
    *,
    error: str,
    raw_sha256: str = "",
    blob_path: Path | None = None,
) -> PdfDocumentExtraction:
    return PdfDocumentExtraction(
        document_id=document.document_id,
        ticker=document.ticker,
        status="error",
        page_count=0,
        text_page_count=0,
        page_error_count=0,
        character_count=0,
        raw_sha256=raw_sha256,
        blob_path=blob_path or Path(),
        chunks=(),
        error=error,
    )


def extract_captured_manifest(
    documents: Sequence[TemporalDocument],
    inventory: pd.DataFrame,
    raw_root: str | Path,
    *,
    allowed_hosts: set[str] | frozenset[str],
    min_page_chars: int = DEFAULT_MIN_PAGE_CHARS,
    max_chunk_chars: int = DEFAULT_CHUNK_CHARS,
) -> list[PdfDocumentExtraction]:
    """Extract every inventory row marked captured, recording per-document failures."""
    required = {"document_id", "status"}
    if missing := required - set(inventory.columns):
        raise PdfExtractionError(f"Snapshot inventory lacks {sorted(missing)}.")
    if inventory["document_id"].duplicated().any():
        raise PdfExtractionError("Snapshot inventory contains duplicate document IDs.")
    captured_ids = set(
        inventory.loc[inventory["status"] == "captured", "document_id"].astype(str)
    )
    documents_by_id = {document.document_id: document for document in documents}
    if missing_ids := captured_ids - set(documents_by_id):
        raise PdfExtractionError(
            f"Captured inventory document is absent from manifest: {sorted(missing_ids)[0]}."
        )
    results: list[PdfDocumentExtraction] = []
    for document in documents:
        if document.document_id not in captured_ids:
            continue
        try:
            snapshot = load_existing_snapshot(
                document,
                raw_root,
                allowed_hosts=allowed_hosts,
            )
            if snapshot is None:
                raise PdfExtractionError("Inventory says captured but raw snapshot is missing.")
            results.append(
                extract_pdf_snapshot(
                    document,
                    snapshot,
                    min_page_chars=min_page_chars,
                    max_chunk_chars=max_chunk_chars,
                )
            )
        except (PdfExtractionError, RawSnapshotError) as exc:
            results.append(_error_extraction(document, error=str(exc)))
    return results


def _document_payload(document: TemporalDocument) -> dict[str, object]:
    return {
        "document_id": document.document_id,
        "version": document.version,
        "ticker": document.ticker,
        "title": document.title,
        "text": document.text,
        "source": document.source,
        "event_time": document.event_time.isoformat(),
        "available_at": document.available_at.isoformat(),
        "retrieved_at": document.retrieved_at.isoformat(),
        "source_url": document.source_url,
        "availability_evidence": document.availability_evidence,
        "is_synthetic": document.is_synthetic,
    }


def write_extraction_outputs(
    results: Sequence[PdfDocumentExtraction],
    *,
    raw_root: Path,
    chunk_path: Path,
    audit_path: Path,
    summary_path: Path,
    manifest_path: Path,
    inventory_path: Path,
    download_plan_path: Path,
    ocr_queue_path: Path,
    min_page_chars: int,
    max_chunk_chars: int,
) -> dict[str, Any]:
    root = raw_root.resolve()
    chunk_path.parent.mkdir(parents=True, exist_ok=True)
    temporary_chunks = chunk_path.with_suffix(chunk_path.suffix + ".tmp")
    with temporary_chunks.open("w", encoding="utf-8", newline="\n") as handle:
        for result in results:
            for chunk in result.chunks:
                handle.write(
                    json.dumps(
                        _document_payload(chunk),
                        ensure_ascii=False,
                        sort_keys=True,
                        separators=(",", ":"),
                    )
                    + "\n"
                )
    os.replace(temporary_chunks, chunk_path)

    audit_rows: list[dict[str, object]] = []
    for result in results:
        blob_path = ""
        if result.blob_path != Path():
            resolved_blob = result.blob_path.resolve()
            blob_path = (
                resolved_blob.relative_to(root).as_posix()
                if resolved_blob.is_relative_to(root)
                else resolved_blob.as_posix()
            )
        audit_rows.append(
            {
                "document_id": result.document_id,
                "ticker": result.ticker,
                "status": result.status,
                "page_count": result.page_count,
                "text_page_count": result.text_page_count,
                "text_page_ratio": result.text_page_ratio,
                "page_error_count": result.page_error_count,
                "character_count": result.character_count,
                "chunk_count": len(result.chunks),
                "raw_sha256": result.raw_sha256,
                "blob_path": blob_path,
                "error": result.error,
            }
        )
    audit = pd.DataFrame(audit_rows, columns=AUDIT_COLUMNS)
    audit_path.parent.mkdir(parents=True, exist_ok=True)
    temporary_audit = audit_path.with_suffix(audit_path.suffix + ".tmp")
    audit.to_csv(temporary_audit, index=False, lineterminator="\n")
    os.replace(temporary_audit, audit_path)

    plan = pd.read_csv(download_plan_path, dtype=str, keep_default_na=False)
    required_plan_columns = {
        "download_order",
        "document_id",
        "ticker",
        "priority_tier",
        "decision_reference_count",
    }
    if missing := required_plan_columns - set(plan.columns):
        raise PdfExtractionError(f"Download plan lacks {sorted(missing)}.")
    if plan["document_id"].duplicated().any():
        raise PdfExtractionError("Download plan contains duplicate document IDs.")
    ocr_audit = audit.loc[
        audit["status"] == "ocr_required",
        ["document_id", "page_count", "raw_sha256", "blob_path"],
    ]
    ocr_queue = plan.merge(ocr_audit, on="document_id", how="inner", validate="one_to_one")
    if len(ocr_queue) != len(ocr_audit):
        raise PdfExtractionError("OCR-required document is absent from the download plan.")
    ocr_queue = ocr_queue.sort_values("download_order", key=lambda values: values.astype(int))
    ocr_queue_path.parent.mkdir(parents=True, exist_ok=True)
    temporary_ocr = ocr_queue_path.with_suffix(ocr_queue_path.suffix + ".tmp")
    ocr_queue.to_csv(
        temporary_ocr,
        columns=OCR_QUEUE_COLUMNS,
        index=False,
        lineterminator="\n",
    )
    os.replace(temporary_ocr, ocr_queue_path)

    status_counts = Counter(result.status for result in results)
    payload = {
        "schema_version": 1,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "extractor": f"pypdf-{pypdf.__version__}",
        "extraction_policy": {
            "min_page_chars": min_page_chars,
            "text_ready_min_page_ratio": 0.5,
            "max_chunk_chars": max_chunk_chars,
            "partial_text_chunks_are_retained": True,
            "ocr_required_chunks_are_excluded": True,
        },
        "document_count": len(results),
        "status_counts": dict(sorted(status_counts.items())),
        "page_count": sum(result.page_count for result in results),
        "text_page_count": sum(result.text_page_count for result in results),
        "page_error_count": sum(result.page_error_count for result in results),
        "character_count": sum(result.character_count for result in results),
        "chunk_count": sum(len(result.chunks) for result in results),
        "input_sha256": {
            "snapshot_manifest": _sha256(manifest_path),
            "snapshot_inventory": _sha256(inventory_path),
            "download_plan": _sha256(download_plan_path),
        },
        "output": {
            "chunks_path": chunk_path.as_posix(),
            "chunks_sha256": _sha256(chunk_path),
            "audit_path": audit_path.as_posix(),
            "audit_sha256": _sha256(audit_path),
            "ocr_queue_path": ocr_queue_path.as_posix(),
            "ocr_queue_sha256": _sha256(ocr_queue_path),
        },
    }
    summary_path.parent.mkdir(parents=True, exist_ok=True)
    temporary_summary = summary_path.with_suffix(summary_path.suffix + ".tmp")
    temporary_summary.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    os.replace(temporary_summary, summary_path)
    return payload


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--manifest", default="data/documents/vn30_snapshot_manifest_2022_2025.jsonl"
    )
    parser.add_argument(
        "--inventory", default="data/documents/vn30_snapshot_inventory_2022_2025.csv"
    )
    parser.add_argument("--raw-root", default="data/raw/vn30_2022_2025")
    parser.add_argument(
        "--chunks", default="data/extracted/vn30_fulltext_chunks_2022_2025.jsonl"
    )
    parser.add_argument(
        "--audit", default="data/documents/vn30_pdf_extraction_audit_2022_2025.csv"
    )
    parser.add_argument(
        "--summary", default="data/documents/vn30_pdf_extraction_summary_2022_2025.json"
    )
    parser.add_argument(
        "--download-plan",
        default="data/documents/vn30_snapshot_download_plan_2022_2025.csv",
    )
    parser.add_argument(
        "--ocr-queue", default="data/documents/vn30_ocr_queue_2022_2025.csv"
    )
    parser.add_argument("--min-page-chars", type=int, default=DEFAULT_MIN_PAGE_CHARS)
    parser.add_argument("--max-chunk-chars", type=int, default=DEFAULT_CHUNK_CHARS)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    manifest_path = Path(args.manifest)
    inventory_path = Path(args.inventory)
    raw_root = Path(args.raw_root)
    documents = load_document_manifest(
        manifest_path, allowed_hosts={"staticfile.hsx.vn"}
    )
    inventory = pd.read_csv(inventory_path, dtype=str, keep_default_na=False)
    results = extract_captured_manifest(
        documents,
        inventory,
        raw_root,
        allowed_hosts={"staticfile.hsx.vn"},
        min_page_chars=args.min_page_chars,
        max_chunk_chars=args.max_chunk_chars,
    )
    payload = write_extraction_outputs(
        results,
        raw_root=raw_root,
        chunk_path=Path(args.chunks),
        audit_path=Path(args.audit),
        summary_path=Path(args.summary),
        manifest_path=manifest_path,
        inventory_path=inventory_path,
        download_plan_path=Path(args.download_plan),
        ocr_queue_path=Path(args.ocr_queue),
        min_page_chars=args.min_page_chars,
        max_chunk_chars=args.max_chunk_chars,
    )
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    return 1 if payload["status_counts"].get("error", 0) else 0


if __name__ == "__main__":
    raise SystemExit(main())
