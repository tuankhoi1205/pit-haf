"""Build a Point-in-Time catalog of official HOSE company documents.

The catalog is intentionally metadata-first. It records the exchange timestamp and
the official source before any PDF is downloaded or passed to a retriever.
"""

from __future__ import annotations

import argparse
import hashlib
import html
import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable, Iterable, Mapping, Sequence
from datetime import date, datetime, timezone
from html.parser import HTMLParser
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from pit_haf.data.vn30_universe import historical_union, load_membership_history

LISTING_API = "https://api.hsx.vn/l/api/v1/1"
NEWS_API = "https://api.hsx.vn/n/api/v1/1"
MEDIA_API = "https://api.hsx.vn/m/api/v1/1"
STATIC_FILE_BASE = "https://staticfile.hsx.vn"
HOSE_TYPE_HEADER = "HJ2HNS3SKICV4FNE"
VIETNAM_TZ = ZoneInfo("Asia/Ho_Chi_Minh")
DEFAULT_PAGE_SIZE = 1000
MEDIA_KINDS = {5: "financial_report", 6: "annual_report"}


class HoseCatalogError(RuntimeError):
    """Raised when an official HOSE response violates the catalog contract."""


class _TextExtractor(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []

    def handle_data(self, data: str) -> None:
        value = " ".join(data.split())
        if value:
            self.parts.append(value)


def html_to_text(value: object) -> str:
    """Convert the small HTML summaries returned by HOSE to deterministic text."""
    if not isinstance(value, str) or not value.strip():
        return ""
    parser = _TextExtractor()
    parser.feed(value)
    parser.close()
    return html.unescape(" ".join(parser.parts)).strip()


def _build_url(base: str, params: Mapping[str, object] | None = None) -> str:
    if not params:
        return base
    return f"{base}?{urllib.parse.urlencode(params)}"


def _default_transport(url: str, timeout_seconds: float) -> dict[str, Any]:
    request = urllib.request.Request(
        url,
        headers={
            "type": HOSE_TYPE_HEADER,
            "Origin": "https://www.hsx.vn",
            "Referer": "https://www.hsx.vn/",
            "User-Agent": "pit-haf-thesis/0.1 (+official-HOSE-catalog)",
            "Accept": "application/json",
        },
    )
    with urllib.request.urlopen(request, timeout=timeout_seconds) as response:
        if response.status != 200:
            raise HoseCatalogError(f"HOSE returned HTTP {response.status} for {url}.")
        try:
            payload = json.loads(response.read())
        except json.JSONDecodeError as exc:
            raise HoseCatalogError(f"HOSE returned invalid JSON for {url}.") from exc
    if not isinstance(payload, dict):
        raise HoseCatalogError(f"HOSE returned a non-object payload for {url}.")
    return payload


class HoseClient:
    """Small retrying client for the three public HOSE API surfaces."""

    def __init__(
        self,
        *,
        transport: Callable[[str, float], dict[str, Any]] = _default_transport,
        timeout_seconds: float = 30.0,
        retries: int = 3,
        delay_seconds: float = 0.15,
    ) -> None:
        if timeout_seconds <= 0:
            raise ValueError("timeout_seconds must be positive.")
        if retries < 1:
            raise ValueError("retries must be positive.")
        if delay_seconds < 0:
            raise ValueError("delay_seconds must be non-negative.")
        self._transport = transport
        self._timeout_seconds = timeout_seconds
        self._retries = retries
        self._delay_seconds = delay_seconds

    def get(self, base: str, params: Mapping[str, object] | None = None) -> dict[str, Any]:
        url = _build_url(base, params)
        last_error: Exception | None = None
        for attempt in range(1, self._retries + 1):
            try:
                payload = self._transport(url, self._timeout_seconds)
                if payload.get("success") is not True:
                    raise HoseCatalogError(
                        f"HOSE marked the response unsuccessful for {url}: "
                        f"{payload.get('message')!r}."
                    )
                if not isinstance(payload.get("data"), dict):
                    raise HoseCatalogError(f"HOSE response has no data object for {url}.")
                if self._delay_seconds:
                    time.sleep(self._delay_seconds)
                return payload
            except (OSError, TimeoutError, urllib.error.URLError, HoseCatalogError) as exc:
                last_error = exc
                if attempt < self._retries:
                    time.sleep(min(2**attempt, 8))
        raise HoseCatalogError(
            f"HOSE request failed after {self._retries} attempts: {url}"
        ) from last_error

    def paged_list(
        self,
        base: str,
        *,
        params: Mapping[str, object] | None = None,
        page_size: int = DEFAULT_PAGE_SIZE,
    ) -> tuple[list[dict[str, Any]], tuple[str, ...]]:
        if page_size < 1:
            raise ValueError("page_size must be positive.")
        common = dict(params or {})
        page_index = 1
        result: list[dict[str, Any]] = []
        source_urls: list[str] = []
        expected_total: int | None = None
        while True:
            page_params = {"pageIndex": page_index, "pageSize": page_size, **common}
            source_urls.append(_build_url(base, page_params))
            payload = self.get(base, page_params)["data"]
            items = payload.get("list")
            paging = payload.get("paging")
            if not isinstance(items, list) or not isinstance(paging, dict):
                raise HoseCatalogError(f"HOSE page has invalid list/paging fields: {base}.")
            if any(not isinstance(item, dict) for item in items):
                raise HoseCatalogError(f"HOSE page contains a non-object item: {base}.")
            result.extend(items)
            try:
                total_count = int(paging["totalCount"])
                total_pages = int(paging["totalPages"])
            except (KeyError, TypeError, ValueError) as exc:
                raise HoseCatalogError(f"HOSE page has invalid paging counts: {base}.") from exc
            if expected_total is None:
                expected_total = total_count
            elif total_count != expected_total:
                raise HoseCatalogError(f"HOSE totalCount changed while paging {base}.")
            if page_index >= total_pages:
                break
            page_index += 1
        if expected_total != len(result):
            raise HoseCatalogError(
                f"HOSE paging mismatch for {base}: expected {expected_total}, got {len(result)}."
            )
        return result, tuple(source_urls)


def _unix_timestamp(value: object, field_name: str) -> int:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise HoseCatalogError(f"{field_name} must be a Unix timestamp.")
    timestamp = int(value)
    if timestamp <= 0:
        raise HoseCatalogError(f"{field_name} must be a positive Unix timestamp.")
    return timestamp


def _utc_iso(timestamp: int) -> str:
    return datetime.fromtimestamp(timestamp, tz=timezone.utc).isoformat()


def _local_date(timestamp: int) -> date:
    return datetime.fromtimestamp(timestamp, tz=timezone.utc).astimezone(VIETNAM_TZ).date()


def _ticker_token(value: object, ticker: str) -> bool:
    if not isinstance(value, str):
        return False
    pattern = rf"(?<![A-Z0-9]){re.escape(ticker)}(?![A-Z0-9])"
    return re.search(pattern, value.upper()) is not None


def _news_identity_matches(title: object, ticker: str) -> bool:
    if not isinstance(title, str):
        return False
    return re.match(rf"^\s*{re.escape(ticker)}\s*[:\-–]", title.upper()) is not None


def _official_file_url(file_path: object) -> str:
    if not isinstance(file_path, str) or not file_path.strip():
        raise HoseCatalogError("HOSE media item has no filePath.")
    path = file_path.strip()
    if path.startswith("~/"):
        return STATIC_FILE_BASE + path[1:]
    parsed = urllib.parse.urlparse(path)
    if parsed.scheme == "https" and parsed.hostname == "staticfile.hsx.vn":
        return path
    raise HoseCatalogError(f"Unsupported HOSE media path: {path!r}.")


def _sha256_json(value: object) -> str:
    encoded = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(encoded).hexdigest()


def resolve_security(client: HoseClient, ticker: str) -> dict[str, Any]:
    code = ticker.strip().upper()
    base = f"{LISTING_API}/securities/stock"
    payload = client.get(base, {"code": code})["data"]
    items = payload.get("list")
    if not isinstance(items, list):
        raise HoseCatalogError(f"Security lookup for {code} has no list.")
    exact = [item for item in items if isinstance(item, dict) and item.get("code") == code]
    if len(exact) != 1:
        raise HoseCatalogError(f"Expected one exact HOSE security for {code}; found {len(exact)}.")
    company_id = exact[0].get("id")
    if isinstance(company_id, bool) or not isinstance(company_id, int) or company_id <= 0:
        raise HoseCatalogError(f"HOSE security {code} has invalid id {company_id!r}.")
    return exact[0]


def fetch_company_snapshot(client: HoseClient, ticker: str) -> dict[str, Any]:
    """Fetch one company's raw metadata bundle from the official APIs."""
    security = resolve_security(client, ticker)
    company_id = int(security["id"])
    news_base = f"{NEWS_API}/news/relatedType/{company_id}/1"
    news, news_urls = client.paged_list(
        news_base,
        params={"startDate": "2022-01-01", "endDate": "2025-12-31"},
    )
    media: dict[str, list[dict[str, Any]]] = {}
    media_urls: dict[str, tuple[str, ...]] = {}
    for related_type in MEDIA_KINDS:
        base = f"{MEDIA_API}/mediafiles/{related_type}/{company_id}"
        items, urls = client.paged_list(base, params={"year": 0})
        media[str(related_type)] = items
        media_urls[str(related_type)] = urls
    return {
        "schema_version": 1,
        "ticker": ticker,
        "security": security,
        "news": news,
        "media": media,
        "source_urls": {
            "security": _build_url(f"{LISTING_API}/securities/stock", {"code": ticker}),
            "news": list(news_urls),
            "media": {key: list(value) for key, value in media_urls.items()},
        },
        "retrieved_at": datetime.now(timezone.utc).isoformat(),
    }


def _load_or_fetch_snapshot(
    *, ticker: str, cache_dir: Path, client: HoseClient, refresh: bool
) -> tuple[dict[str, Any], str]:
    path = cache_dir / f"{ticker}.json"
    if path.is_file() and not refresh:
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise HoseCatalogError(f"Invalid cached HOSE snapshot: {path}.") from exc
        if not isinstance(payload, dict) or payload.get("ticker") != ticker:
            raise HoseCatalogError(f"Cached HOSE snapshot identity mismatch: {path}.")
        return payload, "reused"

    snapshot = fetch_company_snapshot(client, ticker)
    cache_dir.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".json.tmp")
    temporary.write_text(
        json.dumps(snapshot, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    os.replace(temporary, path)
    return snapshot, "downloaded"


def normalize_snapshot(
    snapshot: Mapping[str, Any], *, start: date, end: date
) -> tuple[list[dict[str, Any]], dict[str, int]]:
    """Normalize a raw company bundle and reject cross-company contamination."""
    ticker = str(snapshot.get("ticker", "")).strip().upper()
    security = snapshot.get("security")
    if not ticker or not isinstance(security, dict) or security.get("code") != ticker:
        raise HoseCatalogError("Snapshot security identity does not match its ticker.")
    company_id = security.get("id")
    if isinstance(company_id, bool) or not isinstance(company_id, int):
        raise HoseCatalogError(f"Snapshot for {ticker} has an invalid security id.")
    snapshot_hash = _sha256_json(snapshot)
    counts = {
        "raw_news": 0,
        "raw_media": 0,
        "excluded_outside_range": 0,
        "excluded_identity_mismatch": 0,
        "accepted_news": 0,
        "accepted_financial_report": 0,
        "accepted_annual_report": 0,
    }
    records: list[dict[str, Any]] = []

    news = snapshot.get("news")
    if not isinstance(news, list):
        raise HoseCatalogError(f"Snapshot for {ticker} has no news list.")
    for item in news:
        counts["raw_news"] += 1
        if not isinstance(item, dict):
            raise HoseCatalogError(f"Snapshot for {ticker} contains invalid news metadata.")
        posted = _unix_timestamp(item.get("postedDate"), "postedDate")
        if not start <= _local_date(posted) <= end:
            counts["excluded_outside_range"] += 1
            continue
        title = item.get("title")
        if not _news_identity_matches(title, ticker):
            counts["excluded_identity_mismatch"] += 1
            continue
        news_id = item.get("id")
        if isinstance(news_id, bool) or not isinstance(news_id, int) or news_id <= 0:
            raise HoseCatalogError(f"News item for {ticker} has invalid id {news_id!r}.")
        records.append(
            {
                "schema_version": 1,
                "document_id": f"hose-news-{news_id}",
                "ticker": ticker,
                "company_id": company_id,
                "document_kind": "corporate_disclosure",
                "title": str(title).strip(),
                "summary_text": html_to_text(item.get("summary")),
                "available_at": _utc_iso(posted),
                "source_posted_at": _utc_iso(posted),
                "source_url": f"https://www.hsx.vn/tin-tuc/{news_id}",
                "source_api_url": f"{NEWS_API}/news/{news_id}",
                "attachment_catalog_url": f"{MEDIA_API}/mediafiles/1/{news_id}",
                "file_url": None,
                "file_name": None,
                "report_period": None,
                "report_type": None,
                "source_snapshot_sha256": snapshot_hash,
            }
        )
        counts["accepted_news"] += 1

    media = snapshot.get("media")
    if not isinstance(media, dict):
        raise HoseCatalogError(f"Snapshot for {ticker} has no media object.")
    for related_type, document_kind in MEDIA_KINDS.items():
        items = media.get(str(related_type))
        if not isinstance(items, list):
            raise HoseCatalogError(
                f"Snapshot for {ticker} has no media list for type {related_type}."
            )
        for item in items:
            counts["raw_media"] += 1
            if not isinstance(item, dict):
                raise HoseCatalogError(f"Snapshot for {ticker} contains invalid media metadata.")
            publish = _unix_timestamp(item.get("publishDate"), "publishDate")
            created = _unix_timestamp(item.get("createdDate"), "createdDate")
            available = max(publish, created)
            if not start <= _local_date(available) <= end:
                counts["excluded_outside_range"] += 1
                continue
            file_name = item.get("fileName")
            if not _ticker_token(file_name, ticker):
                counts["excluded_identity_mismatch"] += 1
                continue
            file_url = _official_file_url(item.get("filePath"))
            media_key = f"{ticker}|{related_type}|{file_url}|{created}"
            media_id = hashlib.sha256(media_key.encode()).hexdigest()[:24]
            records.append(
                {
                    "schema_version": 1,
                    "document_id": f"hose-media-{media_id}",
                    "ticker": ticker,
                    "company_id": company_id,
                    "document_kind": document_kind,
                    "title": str(file_name).strip(),
                    "summary_text": "",
                    "available_at": _utc_iso(available),
                    "source_posted_at": _utc_iso(publish),
                    "source_created_at": _utc_iso(created),
                    "source_url": file_url,
                    "source_api_url": f"{MEDIA_API}/mediafiles/{related_type}/{company_id}",
                    "attachment_catalog_url": None,
                    "file_url": file_url,
                    "file_name": str(file_name).strip(),
                    "report_period": str(item.get("time") or "").strip() or None,
                    "report_type": str(item.get("type") or "").strip() or None,
                    "source_snapshot_sha256": snapshot_hash,
                }
            )
            counts[f"accepted_{document_kind}"] += 1

    records.sort(key=lambda record: (record["available_at"], record["document_id"]))
    identifiers = [record["document_id"] for record in records]
    if len(identifiers) != len(set(identifiers)):
        raise HoseCatalogError(f"Snapshot for {ticker} produced duplicate document IDs.")
    return records, counts


def _write_jsonl_atomic(records: Iterable[Mapping[str, Any]], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    with temporary.open("w", encoding="utf-8", newline="\n") as handle:
        for record in records:
            handle.write(json.dumps(record, ensure_ascii=False, sort_keys=True) + "\n")
    os.replace(temporary, path)


def build_catalog(
    *,
    tickers: Sequence[str],
    start: date,
    end: date,
    cache_dir: Path,
    output_path: Path,
    summary_path: Path,
    client: HoseClient,
    refresh: bool = False,
) -> dict[str, Any]:
    """Fetch, validate, and persist the document catalog for all requested tickers."""
    if end < start:
        raise ValueError("end must not precede start.")
    normalized = tuple(sorted({ticker.strip().upper() for ticker in tickers if ticker.strip()}))
    if not normalized:
        raise ValueError("tickers must not be empty.")

    all_records: list[dict[str, Any]] = []
    ticker_summaries: dict[str, dict[str, Any]] = {}
    for position, ticker in enumerate(normalized, start=1):
        snapshot, cache_action = _load_or_fetch_snapshot(
            ticker=ticker,
            cache_dir=cache_dir,
            client=client,
            refresh=refresh,
        )
        records, counts = normalize_snapshot(snapshot, start=start, end=end)
        all_records.extend(records)
        ticker_summaries[ticker] = {"cache_action": cache_action, **counts}
        print(
            f"[{position}/{len(normalized)}] {ticker}: "
            f"news={counts['accepted_news']} "
            f"financial={counts['accepted_financial_report']} "
            f"annual={counts['accepted_annual_report']} "
            f"rejected_identity={counts['excluded_identity_mismatch']} ({cache_action})"
        )

    all_records.sort(
        key=lambda record: (record["ticker"], record["available_at"], record["document_id"])
    )
    document_ids = [record["document_id"] for record in all_records]
    if len(document_ids) != len(set(document_ids)):
        raise HoseCatalogError("Combined HOSE catalog contains duplicate document IDs.")
    _write_jsonl_atomic(all_records, output_path)

    kind_counts: dict[str, int] = {}
    for record in all_records:
        kind = str(record["document_kind"])
        kind_counts[kind] = kind_counts.get(kind, 0) + 1
    summary = {
        "schema_version": 1,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "period_start": start.isoformat(),
        "period_end": end.isoformat(),
        "ticker_count": len(normalized),
        "tickers": list(normalized),
        "document_count": len(all_records),
        "document_kind_counts": dict(sorted(kind_counts.items())),
        "identity_mismatches_excluded": sum(
            int(values["excluded_identity_mismatch"]) for values in ticker_summaries.values()
        ),
        "catalog_path": output_path.as_posix(),
        "catalog_sha256": hashlib.sha256(output_path.read_bytes()).hexdigest(),
        "news_attachment_policy": (
            "News metadata is cataloged first. Its attachment_catalog_url is resolved only "
            "when a disclosure is selected for a raw snapshot."
        ),
        "availability_policy": (
            "News uses postedDate. Media uses max(publishDate, createdDate), converted from "
            "the Unix timestamps supplied by HOSE."
        ),
        "ticker_summaries": ticker_summaries,
    }
    summary_path.parent.mkdir(parents=True, exist_ok=True)
    temporary = summary_path.with_suffix(summary_path.suffix + ".tmp")
    temporary.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.replace(temporary, summary_path)
    return summary


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Build the official HOSE document catalog")
    parser.add_argument("--universe", default="data/universe/vn30_membership_history.csv")
    parser.add_argument("--start", default="2022-01-01")
    parser.add_argument("--end", default="2025-12-31")
    parser.add_argument("--cache-dir", default="data/cache/hose_catalog")
    parser.add_argument(
        "--output", default="data/documents/hose_vn30_catalog_2022_2025.jsonl"
    )
    parser.add_argument(
        "--summary", default="data/documents/hose_vn30_catalog_2022_2025_summary.json"
    )
    parser.add_argument("--ticker", action="append", dest="tickers")
    parser.add_argument("--delay-seconds", type=float, default=0.15)
    parser.add_argument("--refresh", action="store_true")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    if args.tickers:
        tickers = tuple(args.tickers)
    else:
        tickers = historical_union(load_membership_history(args.universe))
    summary = build_catalog(
        tickers=tickers,
        start=date.fromisoformat(args.start),
        end=date.fromisoformat(args.end),
        cache_dir=Path(args.cache_dir),
        output_path=Path(args.output),
        summary_path=Path(args.summary),
        client=HoseClient(delay_seconds=args.delay_seconds),
        refresh=args.refresh,
    )
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
