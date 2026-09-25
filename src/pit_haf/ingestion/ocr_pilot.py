"""Run an auditable Vietnamese OCR pilot without admitting its text to production RAG."""

from __future__ import annotations

import argparse
import csv
import hashlib
import importlib.metadata
import importlib.util
import json
import os
import re
import unicodedata
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import pypdfium2 as pdfium
from rapidocr import LangRec, ModelType, OCRVersion, RapidOCR

from pit_haf.ingestion.document_manifest import load_document_manifest
from pit_haf.ingestion.raw_corpus import RawCorpusError, split_retrieval_chunks
from pit_haf.ingestion.raw_snapshot import RawSnapshotError, load_existing_snapshot
from pit_haf.retrieval.temporal_store import TemporalDocument

DEFAULT_SCALE = 2.0
DEFAULT_MIN_LINE_SCORE = 0.5
DEFAULT_MAX_CHUNK_CHARS = 1_600
DEFAULT_QUALITY_GATE_CER = 0.1
RAPIDOCR_VERSION = importlib.metadata.version("rapidocr")
RAPIDOCR_SPEC = importlib.util.find_spec("rapidocr")
if RAPIDOCR_SPEC is None or RAPIDOCR_SPEC.origin is None:
    raise RuntimeError("Cannot locate the installed rapidocr package.")
RAPIDOCR_MODEL_ROOT = Path(RAPIDOCR_SPEC.origin).parent / "models"
VIETNAMESE_LATIN = frozenset(
    "abcdefghijklmnopqrstuvwxyz"
    "àáạảãâầấậẩẫăằắặẳẵ"
    "èéẹẻẽêềếệểễ"
    "ìíịỉĩ"
    "òóọỏõôồốộổỗơờớợởỡ"
    "ùúụủũưừứựửữ"
    "ỳýỵỷỹđ"
)
AUDIT_COLUMNS = (
    "document_id",
    "ticker",
    "page_number",
    "status",
    "line_count",
    "accepted_line_count",
    "character_count",
    "mean_score",
    "min_score",
    "suspicious_character_count",
    "raw_sha256",
    "error",
)
EVALUATION_COLUMNS = (
    "document_id",
    "page_number",
    "line_index",
    "expected_text",
    "actual_text",
    "character_errors",
    "character_count",
    "cer",
    "accent_insensitive_cer",
    "word_errors",
    "word_count",
    "wer",
    "exact_match",
)


class OcrPilotError(RuntimeError):
    """Raised when the OCR pilot cannot preserve its audit contract."""


@dataclass(frozen=True)
class OcrLine:
    index: int
    text: str
    score: float


@dataclass(frozen=True)
class OcrPage:
    document_id: str
    ticker: str
    page_number: int
    status: str
    lines: tuple[OcrLine, ...]
    accepted_text: str
    suspicious_character_count: int
    raw_sha256: str
    chunks: tuple[TemporalDocument, ...]
    error: str = ""

    @property
    def scores(self) -> tuple[float, ...]:
        return tuple(line.score for line in self.lines)

    @property
    def mean_score(self) -> float:
        return sum(self.scores) / len(self.scores) if self.scores else 0.0


OcrEngine = Callable[[np.ndarray], Any]


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def build_vietnamese_ocr_engine() -> RapidOCR:
    """Build the pinned offline engine using PP-OCRv5's Latin/Vietnamese model."""
    return RapidOCR(
        params={
            "Rec.lang_type": LangRec.LATIN,
            "Rec.model_type": ModelType.MOBILE,
            "Rec.ocr_version": OCRVersion.PPOCRV5,
        }
    )


def suspicious_character_count(text: str) -> int:
    """Count alphabetic OCR output outside the English/Vietnamese Latin alphabet."""
    return sum(
        1
        for character in unicodedata.normalize("NFC", text).casefold()
        if character.isalpha() and character not in VIETNAMESE_LATIN
    )


def _page_chunks(
    document: TemporalDocument,
    *,
    page_number: int,
    page_text: str,
    raw_sha256: str,
    retrieved_at: datetime,
    mean_score: float,
    max_chunk_chars: int,
) -> tuple[TemporalDocument, ...]:
    try:
        texts = split_retrieval_chunks(page_text, max_chars=max_chunk_chars)
    except RawCorpusError as exc:
        raise OcrPilotError(str(exc)) from exc
    chunks: list[TemporalDocument] = []
    for chunk_number, text in enumerate(texts, start=1):
        chunks.append(
            TemporalDocument(
                document_id=(
                    f"{document.document_id}__ocr_page_{page_number:04d}"
                    f"__chunk_{chunk_number:04d}"
                ),
                version=document.version,
                ticker=document.ticker,
                title=(
                    f"{document.title} [OCR pilot, trang {page_number}, "
                    f"đoạn {chunk_number}]"
                ),
                text=text,
                source="HOSE_OFFICIAL_PDF_OCR_PILOT",
                event_time=document.event_time,
                available_at=document.available_at,
                retrieved_at=retrieved_at,
                source_url=document.source_url,
                availability_evidence=(
                    f"{document.availability_evidence}; raw_sha256={raw_sha256}; "
                    f"page={page_number}; extractor=RapidOCR-{RAPIDOCR_VERSION}; "
                    f"rec_model=latin_PP-OCRv5_mobile; mean_score={mean_score:.6f}; "
                    "review_status=not_approved"
                ),
                is_synthetic=False,
            )
        )
    return tuple(chunks)


def recognize_page(
    image: np.ndarray,
    document: TemporalDocument,
    *,
    page_number: int,
    raw_sha256: str,
    retrieved_at: datetime,
    engine: OcrEngine,
    min_line_score: float = DEFAULT_MIN_LINE_SCORE,
    max_chunk_chars: int = DEFAULT_MAX_CHUNK_CHARS,
) -> OcrPage:
    """Recognize one rendered page and retain every line for later audit."""
    if not 0 <= min_line_score <= 1:
        raise OcrPilotError("min_line_score must be between zero and one.")
    try:
        output = engine(image)
        texts = [str(value).strip() for value in (output.txts or [])]
        scores = [float(value) for value in (output.scores or [])]
    except Exception as exc:
        return OcrPage(
            document_id=document.document_id,
            ticker=document.ticker,
            page_number=page_number,
            status="error",
            lines=(),
            accepted_text="",
            suspicious_character_count=0,
            raw_sha256=raw_sha256,
            chunks=(),
            error=str(exc),
        )
    if len(texts) != len(scores):
        raise OcrPilotError("OCR engine returned different text and score counts.")
    lines = tuple(
        OcrLine(index=index, text=text, score=score)
        for index, (text, score) in enumerate(zip(texts, scores, strict=True))
        if text
    )
    accepted_text = "\n".join(
        line.text for line in lines if line.score >= min_line_score
    ).strip()
    mean_score = sum(line.score for line in lines) / len(lines) if lines else 0.0
    chunks = (
        _page_chunks(
            document,
            page_number=page_number,
            page_text=accepted_text,
            raw_sha256=raw_sha256,
            retrieved_at=retrieved_at,
            mean_score=mean_score,
            max_chunk_chars=max_chunk_chars,
        )
        if accepted_text
        else ()
    )
    return OcrPage(
        document_id=document.document_id,
        ticker=document.ticker,
        page_number=page_number,
        status="review_required" if accepted_text else "empty",
        lines=lines,
        accepted_text=accepted_text,
        suspicious_character_count=suspicious_character_count(accepted_text),
        raw_sha256=raw_sha256,
        chunks=chunks,
    )


def run_ocr_pilot(
    documents: Mapping[str, TemporalDocument],
    queue: pd.DataFrame,
    raw_root: str | Path,
    *,
    engine: OcrEngine,
    allowed_hosts: set[str] | frozenset[str],
    document_limit: int,
    scale: float = DEFAULT_SCALE,
    min_line_score: float = DEFAULT_MIN_LINE_SCORE,
    max_chunk_chars: int = DEFAULT_MAX_CHUNK_CHARS,
) -> list[OcrPage]:
    """OCR the first prioritized queue entries while verifying each raw snapshot."""
    required = {"document_id", "page_count"}
    if missing := required - set(queue.columns):
        raise OcrPilotError(f"OCR queue lacks {sorted(missing)}.")
    if queue["document_id"].duplicated().any():
        raise OcrPilotError("OCR queue contains duplicate document IDs.")
    if document_limit < 1:
        raise OcrPilotError("document_limit must be positive.")
    if scale <= 0:
        raise OcrPilotError("scale must be positive.")
    results: list[OcrPage] = []
    root = Path(raw_root)
    for row in queue.head(document_limit).to_dict(orient="records"):
        document_id = str(row["document_id"])
        document = documents.get(document_id)
        if document is None:
            raise OcrPilotError(f"OCR queue document is absent from manifest: {document_id}.")
        try:
            snapshot = load_existing_snapshot(
                document,
                root,
                allowed_hosts=allowed_hosts,
            )
            if snapshot is None:
                raise OcrPilotError("OCR queue raw snapshot is missing.")
            pdf = pdfium.PdfDocument(snapshot.blob_path)
            expected_pages = int(row["page_count"])
            if len(pdf) != expected_pages:
                raise OcrPilotError(
                    f"PDF page count changed: expected {expected_pages}, got {len(pdf)}."
                )
            for page_number, pdf_page in enumerate(pdf, start=1):
                try:
                    image = np.asarray(pdf_page.render(scale=scale).to_pil())
                    results.append(
                        recognize_page(
                            image,
                            document,
                            page_number=page_number,
                            raw_sha256=snapshot.raw_sha256,
                            retrieved_at=snapshot.retrieved_at,
                            engine=engine,
                            min_line_score=min_line_score,
                            max_chunk_chars=max_chunk_chars,
                        )
                    )
                except Exception as exc:
                    results.append(
                        OcrPage(
                            document_id=document.document_id,
                            ticker=document.ticker,
                            page_number=page_number,
                            status="error",
                            lines=(),
                            accepted_text="",
                            suspicious_character_count=0,
                            raw_sha256=snapshot.raw_sha256,
                            chunks=(),
                            error=str(exc),
                        )
                    )
        except (OcrPilotError, RawSnapshotError, ValueError) as exc:
            results.append(
                OcrPage(
                    document_id=document.document_id,
                    ticker=document.ticker,
                    page_number=0,
                    status="error",
                    lines=(),
                    accepted_text="",
                    suspicious_character_count=0,
                    raw_sha256="",
                    chunks=(),
                    error=str(exc),
                )
            )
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


def _write_pilot_outputs(
    pages: Sequence[OcrPage],
    *,
    page_path: Path,
    chunk_path: Path,
    audit_path: Path,
    min_line_score: float,
) -> None:
    page_path.parent.mkdir(parents=True, exist_ok=True)
    temporary_pages = page_path.with_suffix(page_path.suffix + ".tmp")
    with temporary_pages.open("w", encoding="utf-8", newline="\n") as handle:
        for page in pages:
            handle.write(
                json.dumps(
                    {
                        "schema_version": 1,
                        "document_id": page.document_id,
                        "ticker": page.ticker,
                        "page_number": page.page_number,
                        "status": page.status,
                        "lines": [
                            {"index": line.index, "text": line.text, "score": line.score}
                            for line in page.lines
                        ],
                        "accepted_text": page.accepted_text,
                        "suspicious_character_count": page.suspicious_character_count,
                        "raw_sha256": page.raw_sha256,
                        "error": page.error,
                    },
                    ensure_ascii=False,
                    sort_keys=True,
                    separators=(",", ":"),
                )
                + "\n"
            )
    os.replace(temporary_pages, page_path)

    temporary_chunks = chunk_path.with_suffix(chunk_path.suffix + ".tmp")
    with temporary_chunks.open("w", encoding="utf-8", newline="\n") as handle:
        for page in pages:
            for chunk in page.chunks:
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

    rows = []
    for page in pages:
        accepted_lines = [line for line in page.lines if line.score >= min_line_score]
        rows.append(
            {
                "document_id": page.document_id,
                "ticker": page.ticker,
                "page_number": page.page_number,
                "status": page.status,
                "line_count": len(page.lines),
                "accepted_line_count": len(accepted_lines),
                "character_count": len(page.accepted_text),
                "mean_score": page.mean_score,
                "min_score": min(page.scores) if page.scores else 0.0,
                "suspicious_character_count": page.suspicious_character_count,
                "raw_sha256": page.raw_sha256,
                "error": page.error,
            }
        )
    audit_path.parent.mkdir(parents=True, exist_ok=True)
    temporary_audit = audit_path.with_suffix(audit_path.suffix + ".tmp")
    pd.DataFrame(rows, columns=AUDIT_COLUMNS).to_csv(
        temporary_audit, index=False, lineterminator="\n"
    )
    os.replace(temporary_audit, audit_path)


def _edit_distance(left: Sequence[Any], right: Sequence[Any]) -> int:
    previous = list(range(len(right) + 1))
    for left_index, left_value in enumerate(left, start=1):
        current = [left_index]
        for right_index, right_value in enumerate(right, start=1):
            current.append(
                min(
                    current[-1] + 1,
                    previous[right_index] + 1,
                    previous[right_index - 1] + (left_value != right_value),
                )
            )
        previous = current
    return previous[-1]


def _normalized_text(value: str) -> str:
    return re.sub(r"\s+", " ", unicodedata.normalize("NFC", value)).strip()


def _accent_fold(value: str) -> str:
    decomposed = unicodedata.normalize("NFKD", value.replace("đ", "d").replace("Đ", "D"))
    return "".join(character for character in decomposed if not unicodedata.combining(character))


def evaluate_ground_truth(
    pages: Sequence[OcrPage],
    ground_truth_path: Path,
    output_path: Path,
    *,
    quality_gate_cer: float = DEFAULT_QUALITY_GATE_CER,
) -> dict[str, object]:
    """Measure CER/WER against manually transcribed lines from visually reviewed pages."""
    lookup = {
        (page.document_id, page.page_number, line.index): line.text
        for page in pages
        for line in page.lines
    }
    with ground_truth_path.open("r", encoding="utf-8-sig", newline="") as handle:
        annotations = list(csv.DictReader(handle))
    if not annotations:
        raise OcrPilotError("OCR ground truth is empty.")
    rows: list[dict[str, object]] = []
    total_character_errors = 0
    total_accent_folded_errors = 0
    total_characters = 0
    total_word_errors = 0
    total_words = 0
    exact_matches = 0
    for annotation in annotations:
        try:
            key = (
                annotation["document_id"],
                int(annotation["page_number"]),
                int(annotation["line_index"]),
            )
            expected = _normalized_text(annotation["expected_text"])
        except (KeyError, TypeError, ValueError) as exc:
            raise OcrPilotError("OCR ground truth has an invalid row.") from exc
        if key not in lookup:
            raise OcrPilotError(f"Ground-truth OCR line is absent from output: {key}.")
        actual = _normalized_text(lookup[key])
        character_errors = _edit_distance(expected, actual)
        folded_errors = _edit_distance(_accent_fold(expected), _accent_fold(actual))
        expected_words = expected.split()
        actual_words = actual.split()
        word_errors = _edit_distance(expected_words, actual_words)
        total_character_errors += character_errors
        total_accent_folded_errors += folded_errors
        total_characters += len(expected)
        total_word_errors += word_errors
        total_words += len(expected_words)
        exact_matches += expected == actual
        rows.append(
            {
                "document_id": key[0],
                "page_number": key[1],
                "line_index": key[2],
                "expected_text": expected,
                "actual_text": actual,
                "character_errors": character_errors,
                "character_count": len(expected),
                "cer": character_errors / max(len(expected), 1),
                "accent_insensitive_cer": folded_errors / max(len(expected), 1),
                "word_errors": word_errors,
                "word_count": len(expected_words),
                "wer": word_errors / max(len(expected_words), 1),
                "exact_match": expected == actual,
            }
        )
    output_path.parent.mkdir(parents=True, exist_ok=True)
    temporary = output_path.with_suffix(output_path.suffix + ".tmp")
    pd.DataFrame(rows, columns=EVALUATION_COLUMNS).to_csv(
        temporary, index=False, lineterminator="\n"
    )
    os.replace(temporary, output_path)
    aggregate_cer = total_character_errors / max(total_characters, 1)
    return {
        "annotated_line_count": len(rows),
        "character_count": total_characters,
        "character_errors": total_character_errors,
        "cer": aggregate_cer,
        "accent_insensitive_cer": total_accent_folded_errors
        / max(total_characters, 1),
        "wer": total_word_errors / max(total_words, 1),
        "exact_line_rate": exact_matches / len(rows),
        "quality_gate_cer": quality_gate_cer,
        "quality_gate_passed": aggregate_cer <= quality_gate_cer,
        "output_path": output_path.as_posix(),
        "output_sha256": _sha256(output_path),
    }


def _write_summary(
    pages: Sequence[OcrPage],
    evaluation: Mapping[str, object],
    *,
    output_path: Path,
    queue_path: Path,
    manifest_path: Path,
    ground_truth_path: Path,
    page_path: Path,
    chunk_path: Path,
    audit_path: Path,
    document_limit: int,
    scale: float,
    min_line_score: float,
) -> dict[str, object]:
    status_counts = pd.Series([page.status for page in pages]).value_counts().sort_index()
    payload = {
        "schema_version": 1,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "pilot_policy": {
            "document_limit": document_limit,
            "render_scale": scale,
            "min_line_score": min_line_score,
            "production_rag_admission": "blocked pending quality gate and review",
        },
        "engine": {
            "rapidocr": RAPIDOCR_VERSION,
            "pypdfium2": importlib.metadata.version("pypdfium2"),
            "onnxruntime": importlib.metadata.version("onnxruntime"),
            "detector": "PP-OCRv6-small",
            "recognizer": "latin_PP-OCRv5-mobile",
            "model_sha256": {
                "detector": _sha256(RAPIDOCR_MODEL_ROOT / "PP-OCRv6_det_small.onnx"),
                "classifier": _sha256(
                    RAPIDOCR_MODEL_ROOT / "ch_ppocr_mobile_v2.0_cls_mobile.onnx"
                ),
                "recognizer": _sha256(
                    RAPIDOCR_MODEL_ROOT / "latin_PP-OCRv5_rec_mobile.onnx"
                ),
            },
        },
        "document_count": len({page.document_id for page in pages}),
        "page_count": len(pages),
        "status_counts": {str(key): int(value) for key, value in status_counts.items()},
        "line_count": sum(len(page.lines) for page in pages),
        "character_count": sum(len(page.accepted_text) for page in pages),
        "chunk_count": sum(len(page.chunks) for page in pages),
        "suspicious_character_count": sum(
            page.suspicious_character_count for page in pages
        ),
        "manual_evaluation": dict(evaluation),
        "input_sha256": {
            "ocr_queue": _sha256(queue_path),
            "snapshot_manifest": _sha256(manifest_path),
            "ground_truth": _sha256(ground_truth_path),
        },
        "output": {
            "pages_path": page_path.as_posix(),
            "pages_sha256": _sha256(page_path),
            "chunks_path": chunk_path.as_posix(),
            "chunks_sha256": _sha256(chunk_path),
            "audit_path": audit_path.as_posix(),
            "audit_sha256": _sha256(audit_path),
        },
    }
    output_path.parent.mkdir(parents=True, exist_ok=True)
    temporary = output_path.with_suffix(output_path.suffix + ".tmp")
    temporary.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    os.replace(temporary, output_path)
    return payload


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--manifest", default="data/documents/vn30_snapshot_manifest_2022_2025.jsonl"
    )
    parser.add_argument("--raw-root", default="data/raw/vn30_2022_2025")
    parser.add_argument("--queue", default="data/documents/vn30_ocr_queue_2022_2025.csv")
    parser.add_argument(
        "--ground-truth", default="data/annotations/vn30_ocr_pilot_ground_truth.csv"
    )
    parser.add_argument(
        "--pages", default="data/extracted/vn30_ocr_pilot_pages.jsonl"
    )
    parser.add_argument(
        "--chunks", default="data/extracted/vn30_ocr_pilot_chunks.jsonl"
    )
    parser.add_argument(
        "--audit", default="data/documents/vn30_ocr_pilot_audit.csv"
    )
    parser.add_argument(
        "--evaluation", default="data/documents/vn30_ocr_pilot_evaluation.csv"
    )
    parser.add_argument(
        "--summary", default="data/documents/vn30_ocr_pilot_summary.json"
    )
    parser.add_argument("--document-limit", type=int, default=3)
    parser.add_argument("--scale", type=float, default=DEFAULT_SCALE)
    parser.add_argument("--min-line-score", type=float, default=DEFAULT_MIN_LINE_SCORE)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    manifest_path = Path(args.manifest)
    queue_path = Path(args.queue)
    ground_truth_path = Path(args.ground_truth)
    page_path = Path(args.pages)
    chunk_path = Path(args.chunks)
    audit_path = Path(args.audit)
    documents = load_document_manifest(
        manifest_path, allowed_hosts={"staticfile.hsx.vn"}
    )
    queue = pd.read_csv(queue_path, dtype=str, keep_default_na=False)
    engine = build_vietnamese_ocr_engine()
    pages = run_ocr_pilot(
        {document.document_id: document for document in documents},
        queue,
        args.raw_root,
        engine=engine,
        allowed_hosts={"staticfile.hsx.vn"},
        document_limit=args.document_limit,
        scale=args.scale,
        min_line_score=args.min_line_score,
    )
    _write_pilot_outputs(
        pages,
        page_path=page_path,
        chunk_path=chunk_path,
        audit_path=audit_path,
        min_line_score=args.min_line_score,
    )
    evaluation = evaluate_ground_truth(
        pages,
        ground_truth_path,
        Path(args.evaluation),
    )
    payload = _write_summary(
        pages,
        evaluation,
        output_path=Path(args.summary),
        queue_path=queue_path,
        manifest_path=manifest_path,
        ground_truth_path=ground_truth_path,
        page_path=page_path,
        chunk_path=chunk_path,
        audit_path=audit_path,
        document_limit=args.document_limit,
        scale=args.scale,
        min_line_score=args.min_line_score,
    )
    print(json.dumps(payload, ensure_ascii=True, indent=2))
    return 1 if payload["status_counts"].get("error", 0) else 0


if __name__ == "__main__":
    raise SystemExit(main())
