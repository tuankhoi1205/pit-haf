"""Select a bounded, decision-linked full-text corpus from the HOSE catalog."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import unicodedata
from collections import Counter
from collections.abc import Mapping, Sequence
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import pandas as pd

STANDALONE_FINANCIAL_MARKERS = (
    " rieng ",
    " rieng le ",
    " cong ty me ",
    " cty me ",
    " bctc me ",
    " ctm ",
    " rl ",
)
OUTPUT_FIELDS = (
    "schema_version",
    "document_id",
    "ticker",
    "document_kind",
    "title",
    "summary_text",
    "available_at",
    "source_url",
    "file_url",
    "attachment_catalog_url",
    "report_type",
    "report_period",
    "source_snapshot_sha256",
    "selection_reasons",
    "decision_reference_count",
    "download_status",
)


class CorpusSelectionError(ValueError):
    """Raised when a selection input cannot satisfy the audit contract."""


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _normalize_title(value: str) -> str:
    ascii_text = (
        unicodedata.normalize("NFKD", value)
        .encode("ascii", "ignore")
        .decode("ascii")
        .casefold()
    )
    return f" {re.sub(r'[^a-z0-9]+', ' ', ascii_text).strip()} "


def is_core_financial_report(record: Mapping[str, Any]) -> bool:
    """Keep consolidated/combined/unspecified reports, excluding explicit parent-only files."""
    if record.get("document_kind") != "financial_report":
        return False
    title = record.get("title")
    if not isinstance(title, str) or not title.strip():
        raise CorpusSelectionError("Financial report has no title.")
    normalized = _normalize_title(title)
    return not any(marker in normalized for marker in STANDALONE_FINANCIAL_MARKERS)


def load_catalog(path: str | Path) -> dict[str, dict[str, Any]]:
    catalog_path = Path(path)
    if not catalog_path.is_file():
        raise CorpusSelectionError(f"Catalog does not exist: {catalog_path}")
    records: dict[str, dict[str, Any]] = {}
    with catalog_path.open("r", encoding="utf-8") as handle:
        for line_number, line in enumerate(handle, start=1):
            try:
                record = json.loads(line)
            except json.JSONDecodeError as exc:
                raise CorpusSelectionError(
                    f"Catalog line {line_number} is invalid JSON."
                ) from exc
            if not isinstance(record, dict):
                raise CorpusSelectionError(f"Catalog line {line_number} must be an object.")
            document_id = record.get("document_id")
            if not isinstance(document_id, str) or not document_id:
                raise CorpusSelectionError(f"Catalog line {line_number} has no document_id.")
            if document_id in records:
                raise CorpusSelectionError(f"Duplicate catalog document_id: {document_id}.")
            ticker = record.get("ticker")
            available_at = record.get("available_at")
            if not isinstance(ticker, str) or not ticker:
                raise CorpusSelectionError(f"Catalog line {line_number} has no ticker.")
            if not isinstance(available_at, str):
                raise CorpusSelectionError(
                    f"Catalog line {line_number} has no available_at."
                )
            try:
                parsed = datetime.fromisoformat(available_at)
            except ValueError as exc:
                raise CorpusSelectionError(
                    f"Catalog line {line_number} has invalid available_at."
                ) from exc
            if parsed.tzinfo is None:
                raise CorpusSelectionError(
                    f"Catalog line {line_number} available_at needs a timezone."
                )
            records[document_id] = record
    if not records:
        raise CorpusSelectionError("Catalog is empty.")
    return records


def load_retrieval_references(
    path: str | Path,
) -> tuple[Counter[str], int, int]:
    """Count documents actually returned by PiT top-k retrieval."""
    audit_path = Path(path)
    try:
        frame = pd.read_csv(audit_path, dtype=str, keep_default_na=False)
    except (OSError, ValueError) as exc:
        raise CorpusSelectionError(f"Cannot read retrieval audit: {audit_path}") from exc
    required = {"decision_id", "pit_passed", "pit_top_document_ids"}
    if missing := required - set(frame.columns):
        raise CorpusSelectionError(f"Retrieval audit lacks {sorted(missing)}.")
    if frame.empty or frame["decision_id"].duplicated().any():
        raise CorpusSelectionError("Retrieval audit must contain unique decision IDs.")
    references: Counter[str] = Counter()
    covered = 0
    for row in frame.to_dict(orient="records"):
        if str(row["pit_passed"]).casefold() != "true":
            raise CorpusSelectionError(
                f"Retrieval audit failed for decision {row['decision_id']}."
            )
        document_ids = [
            value.strip()
            for value in str(row["pit_top_document_ids"]).split("|")
            if value.strip()
        ]
        if document_ids:
            covered += 1
            references.update(document_ids)
    return references, len(frame), covered


def select_corpus(
    catalog: Mapping[str, Mapping[str, Any]],
    *,
    retrieval_references: Mapping[str, int],
) -> list[dict[str, Any]]:
    """Union core financial reports with documents used by historical retrieval."""
    missing_references = sorted(set(retrieval_references) - set(catalog))
    if missing_references:
        raise CorpusSelectionError(
            f"Retrieval references unknown document: {missing_references[0]}."
        )
    selected: list[dict[str, Any]] = []
    for document_id, source in catalog.items():
        reasons: list[str] = []
        if is_core_financial_report(source):
            reasons.append("core_financial_report")
        reference_count = int(retrieval_references.get(document_id, 0))
        if reference_count:
            reasons.append("pit_top5_retrieval")
        if not reasons:
            continue

        kind = source.get("document_kind")
        file_url = source.get("file_url")
        attachment_url = source.get("attachment_catalog_url")
        if kind == "financial_report":
            if not isinstance(file_url, str) or not file_url.startswith("https://"):
                raise CorpusSelectionError(
                    f"Selected financial report {document_id} has no direct HTTPS file URL."
                )
            download_status = "direct_pdf_ready"
        else:
            if not isinstance(attachment_url, str) or not attachment_url.startswith(
                "https://"
            ):
                raise CorpusSelectionError(
                    f"Selected disclosure {document_id} has no attachment catalog URL."
                )
            download_status = "attachment_resolution_required"

        selected.append(
            {
                "schema_version": 1,
                "document_id": document_id,
                "ticker": source.get("ticker"),
                "document_kind": kind,
                "title": source.get("title"),
                "summary_text": source.get("summary_text") or "",
                "available_at": source.get("available_at"),
                "source_url": source.get("source_url"),
                "file_url": file_url,
                "attachment_catalog_url": attachment_url,
                "report_type": source.get("report_type"),
                "report_period": source.get("report_period"),
                "source_snapshot_sha256": source.get("source_snapshot_sha256"),
                "selection_reasons": reasons,
                "decision_reference_count": reference_count,
                "download_status": download_status,
            }
        )
    if not selected:
        raise CorpusSelectionError("Corpus selection is empty.")
    return sorted(
        selected,
        key=lambda item: (
            str(item["ticker"]),
            str(item["available_at"]),
            str(item["document_id"]),
        ),
    )


def write_selection(
    selected: Sequence[Mapping[str, Any]],
    *,
    output_path: Path,
    summary_path: Path,
    catalog_path: Path,
    retrieval_audit_path: Path,
    decision_count: int,
    covered_decision_count: int,
) -> dict[str, Any]:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    temporary = output_path.with_suffix(output_path.suffix + ".tmp")
    with temporary.open("w", encoding="utf-8", newline="\n") as handle:
        for record in selected:
            handle.write(
                json.dumps(
                    {field: record.get(field) for field in OUTPUT_FIELDS},
                    ensure_ascii=False,
                    sort_keys=True,
                    separators=(",", ":"),
                )
                + "\n"
            )
    os.replace(temporary, output_path)

    kind_counts = Counter(str(record["document_kind"]) for record in selected)
    status_counts = Counter(str(record["download_status"]) for record in selected)
    ticker_counts = Counter(str(record["ticker"]) for record in selected)
    reason_counts = Counter(
        str(reason)
        for record in selected
        for reason in record.get("selection_reasons", [])
    )
    host_counts = Counter()
    for record in selected:
        locator = record.get("file_url") or record.get("attachment_catalog_url")
        hostname = urlparse(str(locator)).hostname
        if hostname:
            host_counts[hostname] += 1
    payload = {
        "schema_version": 1,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "selection_policy": (
            "union(core financial reports excluding explicit standalone/parent-only titles, "
            "documents returned by Point-in-Time top-5 retrieval)"
        ),
        "selected_document_count": len(selected),
        "ticker_count": len(ticker_counts),
        "decision_count": decision_count,
        "covered_decision_count": covered_decision_count,
        "document_kind_counts": dict(sorted(kind_counts.items())),
        "selection_reason_counts": dict(sorted(reason_counts.items())),
        "download_status_counts": dict(sorted(status_counts.items())),
        "download_host_counts": dict(sorted(host_counts.items())),
        "per_ticker_counts": dict(sorted(ticker_counts.items())),
        "input_sha256": {
            "catalog": _sha256(catalog_path),
            "retrieval_audit": _sha256(retrieval_audit_path),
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
    parser = argparse.ArgumentParser(description="Select the thesis full-text corpus")
    parser.add_argument(
        "--catalog", default="data/documents/hose_vn30_catalog_2022_2025.jsonl"
    )
    parser.add_argument(
        "--retrieval-audit",
        default="data/experiments/vn30_full_retrieval_audit.csv",
    )
    parser.add_argument(
        "--output", default="data/documents/vn30_selected_corpus_2022_2025.jsonl"
    )
    parser.add_argument(
        "--summary",
        default="data/documents/vn30_selected_corpus_2022_2025_summary.json",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    catalog_path = Path(args.catalog)
    retrieval_path = Path(args.retrieval_audit)
    catalog = load_catalog(catalog_path)
    references, decision_count, covered = load_retrieval_references(retrieval_path)
    selected = select_corpus(catalog, retrieval_references=references)
    summary = write_selection(
        selected,
        output_path=Path(args.output),
        summary_path=Path(args.summary),
        catalog_path=catalog_path,
        retrieval_audit_path=retrieval_path,
        decision_count=decision_count,
        covered_decision_count=covered,
    )
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
