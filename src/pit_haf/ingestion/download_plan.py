"""Build a deterministic, decision-linked download plan for HOSE attachments."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
from collections import Counter
from collections.abc import Mapping, Sequence
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

PLAN_COLUMNS = (
    "download_order",
    "document_id",
    "parent_document_id",
    "ticker",
    "priority_tier",
    "decision_reference_count",
    "document_kind",
    "available_at",
)


class DownloadPlanError(ValueError):
    """Raised when resolved attachments cannot form a complete download plan."""


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def load_resolved_attachments(path: str | Path) -> list[dict[str, Any]]:
    source_path = Path(path)
    if not source_path.is_file():
        raise DownloadPlanError(f"Resolved attachment manifest does not exist: {source_path}")
    rows: list[dict[str, Any]] = []
    identities: set[str] = set()
    with source_path.open("r", encoding="utf-8") as handle:
        for line_number, line in enumerate(handle, start=1):
            try:
                row = json.loads(line)
            except json.JSONDecodeError as exc:
                raise DownloadPlanError(
                    f"Resolved line {line_number} is invalid JSON."
                ) from exc
            if not isinstance(row, dict):
                raise DownloadPlanError(f"Resolved line {line_number} must be an object.")
            document_id = row.get("attachment_id")
            if not isinstance(document_id, str) or not document_id:
                raise DownloadPlanError(
                    f"Resolved line {line_number} has no attachment_id."
                )
            if document_id in identities:
                raise DownloadPlanError(f"Duplicate attachment_id: {document_id}.")
            identities.add(document_id)
            if row.get("resolution_status") != "resolved":
                raise DownloadPlanError(f"Attachment {document_id} is not resolved.")
            rows.append(row)
    if not rows:
        raise DownloadPlanError("Resolved attachment manifest is empty.")
    return rows


def build_download_plan(
    attachments: Sequence[Mapping[str, Any]],
) -> list[dict[str, Any]]:
    """Prioritize decision evidence, then order remaining core reports."""
    prepared: list[dict[str, Any]] = []
    identities: set[str] = set()
    for row in attachments:
        document_id = row.get("attachment_id")
        if not isinstance(document_id, str) or not document_id:
            raise DownloadPlanError("Every attachment needs a non-empty attachment_id.")
        if document_id in identities:
            raise DownloadPlanError(f"Duplicate attachment_id: {document_id}.")
        identities.add(document_id)
        if row.get("resolution_status") != "resolved":
            raise DownloadPlanError(f"Attachment {document_id} is not resolved.")
        reasons = row.get("selection_reasons")
        if not isinstance(reasons, list) or not all(
            isinstance(reason, str) for reason in reasons
        ):
            raise DownloadPlanError(f"Attachment {document_id} has invalid selection_reasons.")
        try:
            reference_count = int(row.get("decision_reference_count", 0))
        except (TypeError, ValueError) as exc:
            raise DownloadPlanError(
                f"Attachment {document_id} has invalid decision_reference_count."
            ) from exc
        if reference_count < 0:
            raise DownloadPlanError(
                f"Attachment {document_id} has negative decision_reference_count."
            )
        if "pit_top5_retrieval" in reasons:
            priority_tier = 1
            if reference_count < 1:
                raise DownloadPlanError(
                    f"Attachment {document_id} is PiT evidence without references."
                )
        elif "core_financial_report" in reasons:
            priority_tier = 2
        else:
            raise DownloadPlanError(
                f"Attachment {document_id} has no recognized selection reason."
            )
        prepared.append(
            {
                "document_id": document_id,
                "parent_document_id": str(row.get("parent_document_id") or ""),
                "ticker": str(row.get("ticker") or ""),
                "priority_tier": priority_tier,
                "decision_reference_count": reference_count,
                "document_kind": str(row.get("document_kind") or ""),
                "available_at": str(row.get("available_at") or ""),
            }
        )
    ordered = sorted(
        prepared,
        key=lambda item: (
            int(item["priority_tier"]),
            -int(item["decision_reference_count"]),
            str(item["ticker"]),
            str(item["available_at"]),
            str(item["document_id"]),
        ),
    )
    return [
        {"download_order": order, **row}
        for order, row in enumerate(ordered, start=1)
    ]


def write_download_plan(
    plan: Sequence[Mapping[str, Any]],
    *,
    output_path: Path,
    summary_path: Path,
    resolved_path: Path,
) -> dict[str, Any]:
    if not plan:
        raise DownloadPlanError("Download plan is empty.")
    output_path.parent.mkdir(parents=True, exist_ok=True)
    temporary = output_path.with_suffix(output_path.suffix + ".tmp")
    with temporary.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=PLAN_COLUMNS, lineterminator="\n")
        writer.writeheader()
        for row in plan:
            writer.writerow({field: row.get(field, "") for field in PLAN_COLUMNS})
    os.replace(temporary, output_path)
    tier_counts = Counter(str(row["priority_tier"]) for row in plan)
    kind_counts = Counter(str(row["document_kind"]) for row in plan)
    payload = {
        "schema_version": 1,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "ordering_policy": (
            "PiT top-5 evidence first; descending decision reference count; "
            "then ticker, available_at, document_id; remaining core reports second"
        ),
        "document_count": len(plan),
        "priority_tier_counts": dict(sorted(tier_counts.items())),
        "document_kind_counts": dict(sorted(kind_counts.items())),
        "input_sha256": {"resolved_attachments": _sha256(resolved_path)},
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
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--resolved",
        default="data/documents/vn30_resolved_attachments_2022_2025.jsonl",
    )
    parser.add_argument(
        "--output", default="data/documents/vn30_snapshot_download_plan_2022_2025.csv"
    )
    parser.add_argument(
        "--summary",
        default="data/documents/vn30_snapshot_download_plan_2022_2025_summary.json",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    resolved_path = Path(args.resolved)
    plan = build_download_plan(load_resolved_attachments(resolved_path))
    payload = write_download_plan(
        plan,
        output_path=Path(args.output),
        summary_path=Path(args.summary),
        resolved_path=resolved_path,
    )
    print(json.dumps(payload, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
