"""Run an end-to-end temporal retrieval pilot for FPT and HPG."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from collections.abc import Sequence
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pandas as pd

from pit_haf.retrieval.temporal_store import TemporalDocument, TemporalDocumentStore

DEFAULT_QUERY = (
    "doanh thu lợi nhuận kết quả kinh doanh báo cáo tài chính "
    "dòng tiền rủi ro cổ tức"
)
AUDIT_COLUMNS = [
    "decision_id",
    "ticker",
    "decision_at",
    "outcome_complete",
    "total_candidates",
    "pit_eligible_candidates",
    "pit_excluded_future_candidates",
    "pit_result_count",
    "pit_passed",
    "naive_future_candidates",
    "naive_topk_leaked_results",
    "pit_top_document_ids",
    "naive_top_document_ids",
]


class PilotRetrievalError(ValueError):
    """Raised when the pilot inputs or temporal audit are invalid."""


def _boolean(value: object, field: str) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, int) and value in {0, 1}:
        return bool(value)
    if isinstance(value, str) and value.casefold() in {"true", "false"}:
        return value.casefold() == "true"
    raise PilotRetrievalError(f"{field} must be boolean.")


def _aware(value: object, field: str) -> datetime:
    if not isinstance(value, str):
        raise PilotRetrievalError(f"{field} must be an ISO timestamp string.")
    try:
        result = datetime.fromisoformat(value)
    except ValueError as exc:
        raise PilotRetrievalError(f"{field} is not a valid ISO timestamp.") from exc
    if result.tzinfo is None:
        raise PilotRetrievalError(f"{field} must include a timezone.")
    return result.astimezone(timezone.utc)


def load_catalog_documents(
    path: str | Path, *, tickers: Sequence[str]
) -> tuple[TemporalDocument, ...]:
    """Convert official catalog metadata into non-synthetic retrieval documents."""
    wanted = {ticker.strip().upper() for ticker in tickers}
    if not wanted:
        raise ValueError("tickers must not be empty.")
    catalog_path = Path(path)
    if not catalog_path.is_file():
        raise PilotRetrievalError(f"Catalog does not exist: {catalog_path}")
    documents: list[TemporalDocument] = []
    identities: set[str] = set()
    with catalog_path.open("r", encoding="utf-8") as handle:
        for line_number, line in enumerate(handle, start=1):
            try:
                record = json.loads(line)
            except json.JSONDecodeError as exc:
                raise PilotRetrievalError(
                    f"Catalog line {line_number} is invalid JSON."
                ) from exc
            if not isinstance(record, dict) or record.get("ticker") not in wanted:
                continue
            document_id = record.get("document_id")
            if not isinstance(document_id, str) or not document_id:
                raise PilotRetrievalError(f"Catalog line {line_number} has no document_id.")
            if document_id in identities:
                raise PilotRetrievalError(f"Duplicate pilot document_id: {document_id}.")
            identities.add(document_id)
            available_at = _aware(
                record.get("available_at"), f"Catalog line {line_number} available_at"
            )
            title = record.get("title")
            summary = record.get("summary_text")
            if not isinstance(title, str) or not title.strip():
                raise PilotRetrievalError(f"Catalog line {line_number} has no title.")
            text = " ".join(
                value.strip()
                for value in (title, summary if isinstance(summary, str) else "")
                if value.strip()
            )
            kind = str(record.get("document_kind") or "official_document")
            evidence = (
                "HOSE postedDate"
                if kind == "corporate_disclosure"
                else "HOSE max(publishDate, createdDate)"
            )
            documents.append(
                TemporalDocument(
                    document_id=document_id,
                    version=1,
                    ticker=str(record["ticker"]),
                    title=title,
                    text=text,
                    source=f"HOSE official {kind}",
                    event_time=available_at,
                    available_at=available_at,
                    retrieved_at=available_at,
                    source_url=str(record.get("source_url") or record.get("source_api_url")),
                    availability_evidence=evidence,
                    is_synthetic=False,
                )
            )
    if not documents:
        raise PilotRetrievalError("No catalog documents matched the pilot tickers.")
    return tuple(documents)


def run_retrieval_pilot(
    *,
    decisions: pd.DataFrame,
    documents: Sequence[TemporalDocument],
    tickers: Sequence[str],
    query: str = DEFAULT_QUERY,
    limit: int = 5,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Run PiT and naive retrieval over every pilot decision point."""
    wanted = {ticker.strip().upper() for ticker in tickers}
    required = {"decision_id", "ticker", "decision_at", "outcome_complete"}
    missing = required - set(decisions.columns)
    if missing:
        raise PilotRetrievalError(f"Decision schedule is missing {sorted(missing)}.")
    pilot_decisions = decisions.loc[decisions["ticker"].isin(wanted)].copy()
    if pilot_decisions.empty:
        raise PilotRetrievalError("Decision schedule contains no pilot tickers.")
    if pilot_decisions["decision_id"].duplicated().any():
        raise PilotRetrievalError("Pilot decision IDs must be unique.")
    document_tickers = {document.ticker for document in documents}
    if not wanted <= document_tickers:
        raise PilotRetrievalError(
            f"Pilot catalog is missing tickers: {sorted(wanted - document_tickers)}."
        )

    rows: list[dict[str, object]] = []
    with TemporalDocumentStore() as store:
        for document in documents:
            store.add(document)
        for decision in pilot_decisions.sort_values(["decision_at", "ticker"]).to_dict(
            orient="records"
        ):
            decision_at = _aware(decision["decision_at"], "decision_at")
            ticker = str(decision["ticker"])
            pit = store.retrieve(query, ticker, decision_at, limit=limit)
            naive = store.retrieve_without_time_gate(query, ticker, decision_at, limit=limit)
            rows.append(
                {
                    "decision_id": decision["decision_id"],
                    "ticker": ticker,
                    "decision_at": decision["decision_at"],
                    "outcome_complete": _boolean(
                        decision["outcome_complete"], "outcome_complete"
                    ),
                    "total_candidates": pit.total_candidates,
                    "pit_eligible_candidates": pit.eligible_candidates,
                    "pit_excluded_future_candidates": pit.excluded_future_candidates,
                    "pit_result_count": len(pit.results),
                    "pit_passed": pit.passed,
                    "naive_future_candidates": naive.future_candidates,
                    "naive_topk_leaked_results": naive.leaked_result_count,
                    "pit_top_document_ids": "|".join(
                        result.document.document_id for result in pit.results
                    ),
                    "naive_top_document_ids": "|".join(
                        result.document.document_id for result in naive.results
                    ),
                }
            )
    audit = pd.DataFrame(rows, columns=AUDIT_COLUMNS)
    if not audit["pit_passed"].all():
        raise PilotRetrievalError("The PiT retrieval pilot returned future evidence.")
    return pilot_decisions.reset_index(drop=True), audit


def _write_csv_atomic(frame: pd.DataFrame, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    frame.to_csv(temporary, index=False, lineterminator="\n")
    os.replace(temporary, path)


def write_pilot_outputs(
    *,
    pilot_decisions: pd.DataFrame,
    audit: pd.DataFrame,
    documents: Sequence[TemporalDocument],
    decisions_path: Path,
    audit_path: Path,
    summary_path: Path,
    source_catalog_path: Path,
    source_decisions_path: Path,
    query: str,
    top_k: int,
) -> dict[str, Any]:
    _write_csv_atomic(pilot_decisions, decisions_path)
    _write_csv_atomic(audit, audit_path)
    unique_tickers = sorted(audit["ticker"].unique().tolist())
    by_ticker = {
        ticker: {
            "decision_points": int(len(group)),
            "documents": sum(document.ticker == ticker for document in documents),
            "pit_decisions_with_results": int((group["pit_result_count"] > 0).sum()),
            "naive_decisions_with_topk_leakage": int(
                (group["naive_topk_leaked_results"] > 0).sum()
            ),
        }
        for ticker, group in audit.groupby("ticker")
    }
    summary = {
        "schema_version": 1,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "run_scope": "pilot" if len(unique_tickers) <= 2 else "full",
        "tickers": unique_tickers,
        "decision_point_count": int(len(audit)),
        "complete_horizon_count": int(audit["outcome_complete"].sum()),
        "document_count": len(documents),
        "query": query,
        "top_k": top_k,
        "pit_temporal_violation_count": int((~audit["pit_passed"]).sum()),
        "pit_decisions_with_results": int((audit["pit_result_count"] > 0).sum()),
        "naive_decisions_with_topk_leakage": int(
            (audit["naive_topk_leaked_results"] > 0).sum()
        ),
        "naive_topk_leaked_result_count": int(audit["naive_topk_leaked_results"].sum()),
        "by_ticker": by_ticker,
        "outputs": {
            "decisions": decisions_path.as_posix(),
            "audit": audit_path.as_posix(),
        },
        "input_sha256": {
            "catalog": hashlib.sha256(source_catalog_path.read_bytes()).hexdigest(),
            "decisions": hashlib.sha256(source_decisions_path.read_bytes()).hexdigest(),
        },
        "output_sha256": {
            "decisions": hashlib.sha256(decisions_path.read_bytes()).hexdigest(),
            "audit": hashlib.sha256(audit_path.read_bytes()).hexdigest(),
        },
        "scope_note": (
            "This retrieval run validates universe selection, document availability, BM25 retrieval, "
            "and the no-future-evidence invariant. It does not call an LLM or score returns."
        ),
    }
    summary_path.parent.mkdir(parents=True, exist_ok=True)
    temporary = summary_path.with_suffix(summary_path.suffix + ".tmp")
    temporary.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(temporary, summary_path)
    return summary


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Run FPT/HPG temporal retrieval pilot")
    parser.add_argument(
        "--catalog", default="data/documents/hose_vn30_catalog_2022_2025.jsonl"
    )
    parser.add_argument(
        "--decisions", default="data/experiments/vn30_monthly_decision_points_2022_2025.csv"
    )
    parser.add_argument(
        "--pilot-decisions", default="data/experiments/pilot_fpt_hpg_decision_points.csv"
    )
    parser.add_argument(
        "--audit", default="data/experiments/pilot_fpt_hpg_retrieval_audit.csv"
    )
    parser.add_argument(
        "--summary", default="data/experiments/pilot_fpt_hpg_retrieval_summary.json"
    )
    parser.add_argument("--ticker", action="append", dest="tickers")
    parser.add_argument("--all-tickers", action="store_true")
    parser.add_argument("--query", default=DEFAULT_QUERY)
    parser.add_argument("--limit", type=int, default=5)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    catalog_path = Path(args.catalog)
    source_decisions_path = Path(args.decisions)
    source_decisions = pd.read_csv(source_decisions_path)
    if args.all_tickers and args.tickers:
        raise PilotRetrievalError("Use either --all-tickers or --ticker, not both.")
    if args.all_tickers:
        tickers = tuple(sorted(source_decisions["ticker"].dropna().unique().tolist()))
    else:
        tickers = tuple(args.tickers or ("FPT", "HPG"))
    documents = load_catalog_documents(catalog_path, tickers=tickers)
    pilot_decisions, audit = run_retrieval_pilot(
        decisions=source_decisions,
        documents=documents,
        tickers=tickers,
        query=args.query,
        limit=args.limit,
    )
    summary = write_pilot_outputs(
        pilot_decisions=pilot_decisions,
        audit=audit,
        documents=documents,
        decisions_path=Path(args.pilot_decisions),
        audit_path=Path(args.audit),
        summary_path=Path(args.summary),
        source_catalog_path=catalog_path,
        source_decisions_path=source_decisions_path,
        query=args.query,
        top_k=args.limit,
    )
    print(json.dumps(summary, ensure_ascii=True, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
