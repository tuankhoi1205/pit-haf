"""Temporal gate, gated lexical retrieval and price summaries for the final protocol.

The gate admits a report version only through the sealed publication-evidence registry
(``available_at`` at or before ``decision_at``) and a news article only from 00:00 +07:00 on
the day after its provider date, within a fixed lookback. Retrieval statistics are computed
over admitted text only. The ungated pool (diagnostic D2) is the same ticker pool without
any time condition; it is never a valid forecast input.
"""

import csv
import hashlib
import io
import json
import math
from datetime import date, datetime, timedelta
from decimal import Decimal
from functools import lru_cache

from pit_haf.data.catalog import Catalog
from pit_haf.data.evidence import EvidencePage
from pit_haf.ui.workspace import Corpus, search_passages

VN = "+07:00"


def instant(value):
    return datetime.fromisoformat(value)


def news_available_at(publication_date):
    day = date.fromisoformat(str(publication_date)[:10]) + timedelta(days=1)
    return f"{day.isoformat()}T00:00:00{VN}"


class Pool:
    """Document metadata and verified page texts of the pinned catalogues for the universe."""

    def __init__(self, root, catalog_pins, registry_rows, tickers, news_kinds, report_kinds):
        self.catalogs = []
        for pin in catalog_pins:
            catalog = Catalog(root, root / pin["summary"])
            if catalog.pointer["catalog_sha256"] != pin["catalog_sha256"]:
                raise ValueError("Pinned catalogue differs: " + pin["summary"])
            self.catalogs.append(catalog)
        evidence = {r["version_id"]: r for r in registry_rows}
        self.documents = {}
        for index, catalog in enumerate(self.catalogs):
            with catalog.connect() as db:
                rows = db.execute(
                    "SELECT d.version_id, d.metadata_json, d.text_pages, l.ticker FROM documents d "
                    "JOIN links l ON l.version_id = d.version_id"
                ).fetchall()
            for version_id, raw, text_pages, ticker in rows:
                if ticker not in tickers or not text_pages:
                    continue
                meta = json.loads(raw)
                kind = meta["document_type"]
                if kind in report_kinds:
                    row = evidence.get(version_id)
                    if row is None or row["ticker"] != ticker:
                        continue
                    available = row["available_at"]
                    family = "report"
                elif kind in news_kinds:
                    if not meta.get("publication_date"):
                        continue
                    available = news_available_at(meta["publication_date"])
                    family = "news"
                else:
                    continue
                key = (version_id, ticker)
                if key in self.documents:
                    continue
                self.documents[key] = {
                    "catalog": index,
                    "version_id": version_id,
                    "ticker": ticker,
                    "family": family,
                    "kind": kind,
                    "period": meta.get("reporting_period") or "",
                    "publication_date": str(meta.get("publication_date") or "")[:10],
                    "available_at": available,
                    "title": meta.get("title") or "",
                    "source_url": meta.get("source_url"),
                }

    def for_ticker(self, ticker):
        return [d for (v, t), d in sorted(self.documents.items()) if t == ticker]

    @lru_cache(maxsize=512)  # noqa: B019 - one pool per run; pages are immutable
    def pages(self, catalog_index, version_id):
        catalog = self.catalogs[catalog_index]
        with catalog.connect() as db:
            rows = db.execute(
                "SELECT page, page_json FROM pages WHERE version_id=? ORDER BY page", (version_id,)
            ).fetchall()
        result = []
        for number, raw in rows:
            page = EvidencePage.model_validate_json(raw)
            if (
                page.page != number
                or page.version_id != version_id
                or hashlib.sha256(page.text.encode()).hexdigest() != page.text_hash
            ):
                raise ValueError("Catalogue page text identity or hash mismatch")
            result.append(page)
        return tuple(result)


def admitted(pool, ticker, decision_at, rules, *, gated=True):
    """Report and news versions the gate admits (or, ungated, the whole ticker pool)."""
    moment = instant(decision_at)
    year = moment.year
    chosen = []
    for doc in pool.for_ticker(ticker):
        if doc["family"] == "report":
            period_year = int(doc["period"][:4]) if doc["period"][:4].isdigit() else 0
            if period_year < year - rules["report_period_years_back"]:
                continue
            if gated and (doc["available_at"] is None or instant(doc["available_at"]) > moment):
                continue
        else:
            if gated:
                if instant(doc["available_at"]) > moment:
                    continue
                published = date.fromisoformat(doc["publication_date"])
                if (moment.date() - published).days > rules["news_lookback_days"]:
                    continue
        chosen.append(doc)
    return chosen


def retrieve(pool, docs, ticker, query, limit, decision_at=None):
    """BM25 over the given documents only; each hit keeps its version, page and offsets."""
    if not docs:
        return []
    pages = [p for d in docs for p in pool.pages(d["catalog"], d["version_id"])]
    corpus = Corpus((), tuple(pages), snapshot="final-pool")
    allowed = {d["version_id"] for d in docs}
    hits = search_passages(corpus, query, ticker=ticker, allowed_versions=allowed, limit=limit)
    meta = {d["version_id"]: d for d in docs}
    result = []
    for hit in hits:
        doc = meta[hit.version_id]
        future = None
        if decision_at is not None:
            future = doc["available_at"] is None or instant(doc["available_at"]) > instant(
                decision_at
            )
        result.append(
            {
                "version_id": hit.version_id,
                "family": doc["family"],
                "kind": doc["kind"],
                "period": doc["period"],
                "title": doc["title"][:160],
                "page": hit.page,
                "start": hit.start,
                "end": hit.end,
                "text": hit.text,
                "page_text_hash": hit.page_text_hash,
                "score": round(hit.score, 6),
                "available_at": doc["available_at"],
                "future_or_unproven": future,
            }
        )
    return result


def load_bars(raw):
    bars = {}
    for row in csv.DictReader(io.StringIO(raw.decode("utf-8"))):
        bars.setdefault(row["code"], []).append(row)
    for code in bars:
        bars[code].sort(key=lambda r: r["session"])
    return bars


def price_summary(bars, ticker, index_code, decision_session):
    """Features from bars up to and including the decision session close."""
    rows = [r for r in bars[ticker] if r["session"] <= decision_session]
    index = [r for r in bars[index_code] if r["session"] <= decision_session]
    if not rows or rows[-1]["session"] != decision_session:
        return {"available": False, "reason": "no_bar_at_decision_session"}
    closes = [Decimal(r["adjusted_close"]) for r in rows]

    def ret(series, n):
        if len(series) <= n or series[-1 - n] <= 0:
            return None
        return float(series[-1] / series[-1 - n] - 1)

    logs = [
        math.log(closes[i] / closes[i - 1]) for i in range(max(1, len(closes) - 20), len(closes))
    ]
    volatility = (
        math.sqrt(sum((x - sum(logs) / len(logs)) ** 2 for x in logs) / (len(logs) - 1))
        if len(logs) >= 2
        else None
    )
    index_closes = [Decimal(r["close"]) for r in index]
    return {
        "available": True,
        "session": decision_session,
        "close_vnd": rows[-1]["close"],
        "return_5": ret(closes, 5),
        "return_20": ret(closes, 20),
        "return_60": ret(closes, 60),
        "volatility_20": volatility,
        "vnindex_return_20": ret(index_closes, 20),
        "basis": "vendor adjusted close for ticker ratios inside the lookback; VNINDEX points",
    }


def statement_lines(tool_rows, docs):
    """Resolved statement lines of the newest admitted annual document with a located block."""
    by_version = {r["version_id"]: r for r in tool_rows}
    candidates = [
        (d["period"], d["version_id"]) for d in docs
        if d["family"] == "report" and d["version_id"] in by_version
        and by_version[d["version_id"]]["status"] == "statement_block_located"
    ]  # fmt: skip
    if not candidates:
        return None
    _, version_id = max(candidates)
    row = by_version[version_id]
    lines = {
        name: {k: line[k] for k in ["value", "unit", "page", "label", "line_code"]}
        for name, line in sorted(row["lines"].items())
        if line["status"] == "resolved"
    }
    return {"version_id": version_id, "year": row["year"], "lines": lines} if lines else None
