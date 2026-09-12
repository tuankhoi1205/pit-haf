"""A small, auditable Point-in-Time document store.

The temporal constraint is applied in SQL before lexical ranking. A document
that was not public at ``decision_at`` therefore cannot influence its score,
the returned evidence, or later prompts.
"""

from __future__ import annotations

import hashlib
import json
import math
import re
import sqlite3
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

TOKEN_PATTERN = re.compile(r"[^\W_]+", flags=re.UNICODE)


def _required_text(value: str, field_name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{field_name} must be a non-empty string.")
    return value.strip()


def _aware_utc(value: datetime, field_name: str) -> datetime:
    if not isinstance(value, datetime):
        raise TypeError(f"{field_name} must be a datetime.")
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError(f"{field_name} must include a timezone.")
    return value.astimezone(timezone.utc)


def _database_time(value: datetime) -> str:
    return value.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def _parse_database_time(value: str) -> datetime:
    return datetime.strptime(value, "%Y-%m-%dT%H:%M:%S.%fZ").replace(tzinfo=timezone.utc)


def _tokens(value: str) -> list[str]:
    return [token.casefold() for token in TOKEN_PATTERN.findall(value)]


@dataclass(frozen=True)
class TemporalDocument:
    """One immutable version of a timestamped financial document."""

    document_id: str
    version: int
    ticker: str
    title: str
    text: str
    source: str
    event_time: datetime
    available_at: datetime
    retrieved_at: datetime
    source_url: str | None = None
    availability_evidence: str = "unspecified"
    is_synthetic: bool = False
    content_hash: str = field(init=False)

    def __post_init__(self) -> None:
        object.__setattr__(self, "document_id", _required_text(self.document_id, "document_id"))
        object.__setattr__(self, "ticker", _required_text(self.ticker, "ticker").upper())
        object.__setattr__(self, "title", _required_text(self.title, "title"))
        object.__setattr__(self, "text", _required_text(self.text, "text"))
        object.__setattr__(self, "source", _required_text(self.source, "source"))
        object.__setattr__(
            self,
            "availability_evidence",
            _required_text(self.availability_evidence, "availability_evidence"),
        )
        if not isinstance(self.version, int) or isinstance(self.version, bool) or self.version < 1:
            raise ValueError("version must be a positive integer.")
        if self.source_url is not None:
            object.__setattr__(
                self,
                "source_url",
                _required_text(self.source_url, "source_url"),
            )

        event_time = _aware_utc(self.event_time, "event_time")
        available_at = _aware_utc(self.available_at, "available_at")
        retrieved_at = _aware_utc(self.retrieved_at, "retrieved_at")
        if event_time > available_at:
            raise ValueError("available_at cannot be earlier than event_time.")
        if available_at > retrieved_at:
            raise ValueError("retrieved_at cannot be earlier than available_at.")
        object.__setattr__(self, "event_time", event_time)
        object.__setattr__(self, "available_at", available_at)
        object.__setattr__(self, "retrieved_at", retrieved_at)

        canonical = json.dumps(
            {
                "document_id": self.document_id,
                "version": self.version,
                "ticker": self.ticker,
                "title": self.title,
                "text": self.text,
                "source": self.source,
                "event_time": event_time.isoformat(),
                "available_at": available_at.isoformat(),
                "retrieved_at": retrieved_at.isoformat(),
                "source_url": self.source_url,
                "availability_evidence": self.availability_evidence,
                "is_synthetic": self.is_synthetic,
            },
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        )
        object.__setattr__(
            self,
            "content_hash",
            hashlib.sha256(canonical.encode("utf-8")).hexdigest(),
        )


@dataclass(frozen=True)
class RetrievalResult:
    """A ranked eligible document with enough provenance for an audit."""

    document: TemporalDocument
    score: float
    matched_terms: tuple[str, ...]
    snippet: str


@dataclass(frozen=True)
class RetrievalAudit:
    """Results and counts recorded for one historical retrieval decision."""

    query: str
    ticker: str
    decision_at: datetime
    total_candidates: int
    eligible_candidates: int
    excluded_future_candidates: int
    superseded_candidates: int
    results: tuple[RetrievalResult, ...]
    temporal_filter: str = "available_at <= decision_at"

    @property
    def passed(self) -> bool:
        return all(result.document.available_at <= self.decision_at for result in self.results)


@dataclass(frozen=True)
class NaiveRetrievalAudit:
    """Deliberately time-unsafe retrieval output used only as an ablation control."""

    query: str
    ticker: str
    decision_at: datetime
    total_candidates: int
    historically_available_candidates: int
    future_candidates: int
    superseded_candidates: int
    results: tuple[RetrievalResult, ...]
    retrieval_policy: str = "NO available_at filter (ablation control)"

    @property
    def passed(self) -> bool:
        """The intentionally unsafe control can never satisfy the PiT contract."""
        return False

    @property
    def leaked_results(self) -> tuple[RetrievalResult, ...]:
        return tuple(
            result
            for result in self.results
            if result.document.available_at > self.decision_at
        )

    @property
    def leaked_result_count(self) -> int:
        return len(self.leaked_results)

    @property
    def leakage_detected(self) -> bool:
        return bool(self.leaked_results)


class TemporalDocumentStore:
    """SQLite document store whose primary retrieval invariant is time gating."""

    def __init__(self, database: str | Path = ":memory:") -> None:
        self.database = str(database)
        self._connection = sqlite3.connect(self.database)
        self._connection.row_factory = sqlite3.Row
        self._create_schema()

    def _create_schema(self) -> None:
        self._connection.executescript(
            """
            CREATE TABLE IF NOT EXISTS temporal_documents (
                document_id TEXT NOT NULL,
                version INTEGER NOT NULL,
                ticker TEXT NOT NULL,
                title TEXT NOT NULL,
                text TEXT NOT NULL,
                source TEXT NOT NULL,
                event_time TEXT NOT NULL,
                available_at TEXT NOT NULL,
                retrieved_at TEXT NOT NULL,
                source_url TEXT,
                availability_evidence TEXT NOT NULL,
                is_synthetic INTEGER NOT NULL,
                content_hash TEXT NOT NULL,
                PRIMARY KEY (document_id, version)
            );
            CREATE INDEX IF NOT EXISTS idx_temporal_documents_gate
            ON temporal_documents (ticker, available_at);
            """
        )
        self._connection.commit()

    def close(self) -> None:
        self._connection.close()

    def __enter__(self) -> TemporalDocumentStore:
        return self

    def __exit__(self, *_: object) -> None:
        self.close()

    def add(self, document: TemporalDocument) -> bool:
        """Append a document version; reject mutation of an existing version."""
        existing = self._connection.execute(
            """
            SELECT content_hash FROM temporal_documents
            WHERE document_id = ? AND version = ?
            """,
            (document.document_id, document.version),
        ).fetchone()
        if existing is not None:
            if existing["content_hash"] == document.content_hash:
                return False
            raise ValueError("An immutable document version cannot be overwritten.")

        self._connection.execute(
            """
            INSERT INTO temporal_documents (
                document_id, version, ticker, title, text, source,
                event_time, available_at, retrieved_at, source_url,
                availability_evidence, is_synthetic, content_hash
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                document.document_id,
                document.version,
                document.ticker,
                document.title,
                document.text,
                document.source,
                _database_time(document.event_time),
                _database_time(document.available_at),
                _database_time(document.retrieved_at),
                document.source_url,
                document.availability_evidence,
                int(document.is_synthetic),
                document.content_hash,
            ),
        )
        self._connection.commit()
        return True

    def retrieve(
        self,
        query: str,
        ticker: str,
        decision_at: datetime,
        limit: int = 5,
    ) -> RetrievalAudit:
        """Time-gate documents in SQL, then rank eligible rows with BM25."""
        clean_query = _required_text(query, "query")
        clean_ticker = _required_text(ticker, "ticker").upper()
        decision = _aware_utc(decision_at, "decision_at")
        if not isinstance(limit, int) or isinstance(limit, bool) or limit < 1:
            raise ValueError("limit must be a positive integer.")

        total_candidates = self._connection.execute(
            "SELECT COUNT(*) FROM temporal_documents WHERE ticker = ?",
            (clean_ticker,),
        ).fetchone()[0]

        # This is the critical PiT boundary: future rows never enter the ranker.
        rows = self._connection.execute(
            """
            SELECT * FROM temporal_documents
            WHERE ticker = ? AND available_at <= ?
            ORDER BY available_at ASC, document_id ASC, version ASC
            """,
            (clean_ticker, _database_time(decision)),
        ).fetchall()
        eligible_versions = [self._document_from_row(row) for row in rows]
        current_by_id: dict[str, TemporalDocument] = {}
        for document in eligible_versions:
            current = current_by_id.get(document.document_id)
            if current is None or document.version > current.version:
                current_by_id[document.document_id] = document
        current_documents = list(current_by_id.values())
        ranked = self._rank_bm25(clean_query, current_documents, limit)
        eligible_candidates = len(eligible_versions)
        audit = RetrievalAudit(
            query=clean_query,
            ticker=clean_ticker,
            decision_at=decision,
            total_candidates=total_candidates,
            eligible_candidates=eligible_candidates,
            excluded_future_candidates=total_candidates - eligible_candidates,
            superseded_candidates=eligible_candidates - len(current_documents),
            results=tuple(ranked),
        )
        if not audit.passed:
            raise RuntimeError("Point-in-Time invariant failed after document filtering.")
        return audit

    def retrieve_without_time_gate(
        self,
        query: str,
        ticker: str,
        decision_at: datetime,
        limit: int = 5,
    ) -> NaiveRetrievalAudit:
        """Rank all documents regardless of availability for the naive-RAG control."""
        clean_query = _required_text(query, "query")
        clean_ticker = _required_text(ticker, "ticker").upper()
        decision = _aware_utc(decision_at, "decision_at")
        if not isinstance(limit, int) or isinstance(limit, bool) or limit < 1:
            raise ValueError("limit must be a positive integer.")

        rows = self._connection.execute(
            """
            SELECT * FROM temporal_documents
            WHERE ticker = ?
            ORDER BY available_at ASC, document_id ASC, version ASC
            """,
            (clean_ticker,),
        ).fetchall()
        all_versions = [self._document_from_row(row) for row in rows]
        current_by_id: dict[str, TemporalDocument] = {}
        for document in all_versions:
            current = current_by_id.get(document.document_id)
            if current is None or document.version > current.version:
                current_by_id[document.document_id] = document
        current_documents = list(current_by_id.values())
        ranked = self._rank_bm25(clean_query, current_documents, limit)
        historically_available = sum(
            document.available_at <= decision for document in all_versions
        )
        return NaiveRetrievalAudit(
            query=clean_query,
            ticker=clean_ticker,
            decision_at=decision,
            total_candidates=len(all_versions),
            historically_available_candidates=historically_available,
            future_candidates=len(all_versions) - historically_available,
            superseded_candidates=len(all_versions) - len(current_documents),
            results=tuple(ranked),
        )

    @staticmethod
    def _document_from_row(row: sqlite3.Row) -> TemporalDocument:
        return TemporalDocument(
            document_id=row["document_id"],
            version=row["version"],
            ticker=row["ticker"],
            title=row["title"],
            text=row["text"],
            source=row["source"],
            event_time=_parse_database_time(row["event_time"]),
            available_at=_parse_database_time(row["available_at"]),
            retrieved_at=_parse_database_time(row["retrieved_at"]),
            source_url=row["source_url"],
            availability_evidence=row["availability_evidence"],
            is_synthetic=bool(row["is_synthetic"]),
        )

    @staticmethod
    def _rank_bm25(
        query: str,
        documents: list[TemporalDocument],
        limit: int,
    ) -> list[RetrievalResult]:
        if not documents:
            return []
        query_terms = tuple(dict.fromkeys(_tokens(query)))
        weighted_tokens = [
            _tokens(f"{document.title} {document.title} {document.text}")
            for document in documents
        ]
        average_length = sum(map(len, weighted_tokens)) / len(weighted_tokens)
        k1, b = 1.5, 0.75
        document_frequency = {
            term: sum(term in tokens for tokens in weighted_tokens) for term in query_terms
        }

        results: list[RetrievalResult] = []
        for document, tokens in zip(documents, weighted_tokens, strict=True):
            score = 0.0
            matched: list[str] = []
            for term in query_terms:
                frequency = tokens.count(term)
                if not frequency:
                    continue
                matched.append(term)
                containing_documents = document_frequency[term]
                inverse_frequency = math.log(
                    1 + (len(documents) - containing_documents + 0.5) / (containing_documents + 0.5)
                )
                normalization = frequency + k1 * (
                    1 - b + b * len(tokens) / max(average_length, 1)
                )
                score += inverse_frequency * frequency * (k1 + 1) / normalization
            if score > 0:
                results.append(
                    RetrievalResult(
                        document=document,
                        score=score,
                        matched_terms=tuple(matched),
                        snippet=TemporalDocumentStore._snippet(document.text, tuple(matched)),
                    )
                )

        results.sort(
            key=lambda result: (
                -result.score,
                -result.document.available_at.timestamp(),
                result.document.document_id,
            )
        )
        return results[:limit]

    @staticmethod
    def _snippet(text: str, matched_terms: tuple[str, ...], length: int = 180) -> str:
        folded = text.casefold()
        positions = [folded.find(term) for term in matched_terms if folded.find(term) >= 0]
        start = max(0, min(positions) - 45) if positions else 0
        end = min(len(text), start + length)
        prefix = "…" if start else ""
        suffix = "…" if end < len(text) else ""
        return f"{prefix}{text[start:end].strip()}{suffix}"
