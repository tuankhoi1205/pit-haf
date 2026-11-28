"""Publication-date witnesses for universe reports and a conservative availability bound.

Two evidence classes are kept apart: a broker disclosure feed (Vietcap IQ news titles with a
provider timestamp) and the date printed beside the exact document link on an issuer listing.
The combined date is the latest accepted witness, so disagreement can only delay availability.
A document without an accepted witness stays quarantined. When the document locator carries
a date after the witnessed publication (a re-uploaded file), availability waits for that date
because the held bytes may not be the ones first published.
"""

import gzip
import html
import json
import re
import unicodedata
from datetime import date, datetime, timedelta
from typing import Literal
from urllib.parse import unquote, urlencode, urlparse

from pydantic import Field, model_validator

from pit_haf.backtest.contracts import Contract
from pit_haf.data import event_catalog

PROTOCOL = "publication_evidence_v1.0"
NEWS_API = "https://iq.vietcap.com.vn/api/iq-insight-service/v1/news"
ROMAN = {1: "i", 2: "ii", 3: "iii", 4: "iv"}
RULES = {
    "www.hoaphat.com.vn": "item_link_then_time_cell",
    "www.pnj.com.vn": "inline_parenthesized_date_before_link",
    "techcombank.com": "category_title_issue_date",
}


class Plan(Contract):
    protocol: Literal["publication_evidence_capture_v1.0"]
    final_protocol: Literal["pit_haf_final_protocol_v1.0"]
    corpus_registry: str
    corpus_registry_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    tickers: list[str] = Field(min_length=1, max_length=30)
    document_types: list[Literal["annual_report", "financial_statement"]]
    first_period_year: int = Field(ge=2015, le=2030)
    last_period_year: int = Field(ge=2015, le=2030)
    news_years: list[int]
    news_page_size: Literal[100]
    max_news_pages: int = Field(ge=1, le=20)
    listing_pages: list[str] = Field(max_length=40)
    listing_rules: dict[str, str]
    plausible_days_after_period_end: list[int] = Field(min_length=2, max_length=2)
    combination: Literal["latest_accepted_witness_date"]
    available_at: str
    evidence_classes: dict[str, str]
    protocol_note: str

    @model_validator(mode="after")
    def consistent(self):
        if (
            len(set(self.tickers)) != len(self.tickers)
            or self.first_period_year > self.last_period_year
        ):
            raise ValueError("Require unique tickers and an ordered period range")
        if self.news_years != sorted(set(self.news_years)) or not self.news_years:
            raise ValueError("News years must be unique and ascending")
        if self.listing_rules != RULES:
            raise ValueError("Listing date rules differ from the implemented set")
        if any(
            urlparse(u).scheme != "https" or urlparse(u).netloc not in RULES
            for u in self.listing_pages
        ):
            raise ValueError("Listing pages must be HTTPS pages of a host with a registered rule")
        low, high = self.plausible_days_after_period_end
        if not 0 < low < high <= 730:
            raise ValueError("Invalid plausibility window")
        return self


def text(value):
    return re.sub(r"\s+", " ", unicodedata.normalize("NFC", html.unescape(value))).strip().lower()


def news_url(ticker, year, page, plan):
    if (
        ticker not in plan.tickers
        or year not in plan.news_years
        or not 0 <= page < plan.max_news_pages
    ):
        raise ValueError("News request is outside the capture plan")
    query = {
        "ticker": ticker,
        "fromDate": f"{year}0101",
        "toDate": f"{year}1231",
        "page": page,
        "size": plan.news_page_size,
    }
    return NEWS_API + "?" + urlencode(query)


def period_end(kind, period):
    match = re.fullmatch(r"(20\d{2})(?:-(Q[1-4]|H1))?", period or "")
    if match is None:
        raise ValueError("Unsupported reporting period: " + str(period))
    year, part = int(match[1]), match[2] or "FY"
    if kind == "annual_report" and part != "FY":
        raise ValueError("Annual reports must have a fiscal-year period")
    ends = {
        "FY": (12, 31),
        "H1": (6, 30),
        "Q1": (3, 31),
        "Q2": (6, 30),
        "Q3": (9, 30),
        "Q4": (12, 31),
    }
    month, day = ends[part]
    return year, part, date(year, month, day)


def targets(registry_raw, plan):
    """Universe report versions from the pinned corpus registry, one target per version."""
    rows = []
    for line in gzip.decompress(registry_raw).decode("utf-8").splitlines():
        meta = json.loads(line)["metadata"]
        period = meta.get("reporting_period")
        if (
            meta.get("ticker") not in plan.tickers
            or meta.get("document_type") not in plan.document_types
            or meta.get("data_kind") != "real_document"
            or not period
            or not plan.first_period_year <= int(period[:4]) <= plan.last_period_year
        ):
            continue
        year, part, end = period_end(meta["document_type"], period)
        english = "english" in meta["title"].lower() or "/en/" in (meta.get("listing_url") or "")
        rows.append(
            {
                "version_id": meta["version_id"],
                "ticker": meta["ticker"],
                "kind": meta["document_type"],
                "period": period,
                "year": year,
                "part": part,
                "period_end": end.isoformat(),
                "scope": meta.get("statement_scope") or "unknown",
                "language": "en" if english else "vi",
                "source_url": meta["source_url"],
                "listing_url": meta.get("listing_url"),
                "title": meta["title"],
            }
        )
    ids = [r["version_id"] for r in rows]
    if len(ids) != len(set(ids)):
        raise ValueError("Duplicate corpus version in registry")
    return sorted(
        rows, key=lambda r: (r["ticker"], r["period"], r["kind"], r["scope"], r["version_id"])
    )


def provider_time(value):
    if not isinstance(value, str) or not re.fullmatch(
        r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}", value
    ):
        raise ValueError("News public date must be a naive second-precision timestamp")
    return datetime.strptime(value, "%Y-%m-%dT%H:%M:%S").isoformat()


def decode_news(raw, ticker, year, page, plan, *, encoding):
    news_url(ticker, year, page, plan)
    payload = event_catalog.json_payload(raw, encoding)
    if (
        not isinstance(payload, dict)
        or payload.get("status") != 200
        or payload.get("successful") is not True
        or payload.get("code") != 0
        or not isinstance(payload.get("data"), dict)
    ):
        raise ValueError("News response is not a successful provider page")
    data = payload["data"]
    rows = data.get("content")
    if (
        not isinstance(rows, list)
        or any(
            type(data.get(k)) is not int for k in ["totalElements", "totalPages", "number", "size"]
        )
        or data["number"] != page
        or data["size"] != plan.news_page_size
        or data["totalPages"]
        != (data["totalElements"] + plan.news_page_size - 1) // plan.news_page_size
        or len(rows)
        != max(0, min(plan.news_page_size, data["totalElements"] - page * plan.news_page_size))
        or type(data.get("last")) is not bool
    ):
        raise ValueError("News pagination metadata is inconsistent")
    items = []
    for index, row in enumerate(rows):
        if not isinstance(row, dict) or not isinstance(row.get("ticker"), (str, type(None))):
            raise ValueError("News item needs an object with an optional ticker")
        title = row.get("newsTitle")
        if not isinstance(title, str) or not 0 < len(title) <= 1000:
            raise ValueError("News item needs a bounded title")
        stamp = provider_time(row.get("publicDate"))
        if stamp[:4] != str(year):
            raise ValueError("News item lies outside the requested year")
        items.append(
            {
                "news_id": str(row.get("id")),
                "ticker": ticker,
                "item_ticker": row.get("ticker"),
                "public_time": stamp,
                "title": title,
                "page": page,
                "json_pointer": f"/data/content/{index}",
            }
        )
    return {
        "total": data["totalElements"],
        "pages": data["totalPages"],
        "last": data["last"],
        "items": items,
    }


def quarter_token(title, quarter):
    roman = ROMAN[quarter]
    return re.search(rf"(?:quý|q)\s*0?(?:{quarter}|{roman})(?![0-9a-z])", title) is not None


def year_token(title, year):
    return re.search(rf"(?<![0-9]){year}(?![0-9])", title) is not None


AR = re.compile(r"báo cáo thường niên|\bbctn\b")
FS = re.compile(r"báo cáo tài chính|\bbctc\b")
NOT_PUBLICATION = re.compile(
    r"nghị quyết|biên bản|tài liệu họp|đhđcđ|đhcđ|đại hội|hợp đồng kiểm toán|lựa chọn|gia hạn|chậm|"
    r"đính chính|bổ sung|làm rõ|đăng ký|ngày đkcc"
)


def issuer_item(item, ticker):
    """A disclosure relayed for the issuer: ``TICKER:`` title prefix and no other ticker tag."""
    return item["item_ticker"] in (None, ticker) and item["title"].lstrip().startswith(ticker + ":")


def news_names(target, title):
    """Whether a feed title announces this document; rules are fixed before matching."""
    title = text(title)
    if NOT_PUBLICATION.search(title) or not year_token(title, target["year"]):
        return False
    english = "tiếng anh" in title or "english" in title
    if (target["language"] == "en") != english:
        return False
    if target["kind"] == "annual_report":
        return AR.search(title) is not None
    if FS.search(title) is None:
        return False
    part = target["part"]
    quarters = [q for q in ROMAN if quarter_token(title, q)]
    if part == "FY":
        named = not quarters and "kiểm toán" in title and "soát xét" not in title
    elif part == "H1":
        named = (
            not quarters and re.search(r"bán niên|soát xét|6 tháng|sáu tháng", title) is not None
        )
    else:
        named = int(part[1]) in quarters
    if not named:
        return False
    consolidated = re.search(r"hợp nhất|\bhn\b", title) is not None
    parent = re.search(r"riêng|công ty mẹ", title) is not None
    if target["scope"] == "consolidated" and parent and not consolidated:
        return False
    if target["scope"] == "parent" and consolidated and not parent:
        return False
    return True


def plausible(target, day, plan):
    low, high = plan.plausible_days_after_period_end
    gap = (date.fromisoformat(day) - date.fromisoformat(target["period_end"])).days
    return low <= gap <= high


def same_document(link, target):
    """Exact document locator match after percent-decoding; query strings are ignored."""
    left, right = urlparse(link), urlparse(target["source_url"])
    return left.netloc == right.netloc and unquote(left.path) == unquote(right.path)


DMY = r"(\d{2})/(\d{2})/(20\d{2})"


def day_of(day, month, year):
    return date(int(year), int(month), int(day)).isoformat()


def listing_dates(host, raw, page_url):
    """Return (link, date, offset) triples for one listing page under the host's fixed rule."""
    body = raw.decode("utf-8")
    found = []
    if RULES.get(host) == "item_link_then_time_cell":
        pattern = re.compile(
            r'<div class="name">\s*<a[^>]*href="([^"]+)"[^>]*>.*?</a>\s*</div>\s*'
            r'<div class="time">\s*' + DMY + r"\s*</div>",
            re.S,
        )
        found = [
            (html.unescape(m[1]), day_of(m[2], m[3], m[4]), m.start())
            for m in pattern.finditer(body)
        ]
    elif RULES.get(host) == "inline_parenthesized_date_before_link":
        pattern = re.compile(r"\(" + DMY + r"\)\s*:\s*((?:<a[^>]*>.*?</a>\s*\|?\s*)+)", re.S)
        for m in pattern.finditer(body):
            day = day_of(m[1], m[2], m[3])
            first = re.search(r'<a[^>]*href="([^"]+)"', m[4])
            if first:
                found.append((html.unescape(first[1]), day, m.start()))
    elif RULES.get(host) == "category_title_issue_date":
        data = json.loads(body)
        items = data["data"]["listViewDocumentFragmentList"]["items"]
        for index, item in enumerate(items):
            title = (item.get("categoryTitle") or {}).get("plaintext") or ""
            issued = re.search(r"phát hành ngày\s*" + DMY, unicodedata.normalize("NFC", title))
            if not issued:
                continue
            day = day_of(issued[1], issued[2], issued[3])
            for doc in item.get("documentItems") or []:
                link = ((doc.get("documentPath") or {}).get("_publishUrl")) or ""
                if link:
                    found.append((link, day, index))
    else:
        raise ValueError("No registered listing rule for host")
    return [
        {"page_url": page_url, "link": link, "date": day, "offset": offset}
        for link, day, offset in found
    ]


def locator_date(source_url):
    """Latest date encoded in the document locator: /YYYY/MM/ (month) or a YYYYMMDD file prefix.

    Returns (last possible upload day, precision) or (None, None). A month-precision folder
    only proves upload within that month, so its bound is the last day of the month.
    """
    path = unquote(urlparse(source_url).path)
    found = []
    for match in re.finditer(r"/(20\d{2})/(\d{2})(?:-(\d{2}))?/", path):
        year, month, day = int(match[1]), int(match[2]), match[3]
        if not 1 <= month <= 12:
            continue
        if day is not None and 1 <= int(day) <= 31:
            found.append((date(year, month, int(day)), "day"))
        else:
            following = date(year + month // 12, month % 12 + 1, 1)
            found.append((following - timedelta(days=1), "month"))
    name = path.rsplit("/", 1)[-1]
    prefix = re.match(r"(?:[0-9]{1,3}[a-z]?-)?(20\d{2})(\d{2})(\d{2})[-_]", name)
    if prefix:
        try:
            found.append((date(int(prefix[1]), int(prefix[2]), int(prefix[3])), "day"))
        except ValueError:
            pass
    if not found:
        return None, None
    days = [d for d, precision in found if precision == "day"]
    months = [d for d, precision in found if precision == "month"]
    if days and all((m.year, m.month) <= (max(days).year, max(days).month) for m in months):
        return max(days).isoformat(), "day"
    return max(d for d, _ in found).isoformat(), "month" if max(found)[1] == "month" else "day"


def revision_bound(publication, source_url):
    """A locator dated after the witnessed publication means the held bytes may be a later upload."""
    bound, precision = locator_date(source_url)
    if publication is None or bound is None:
        return None, precision, False
    published = date.fromisoformat(publication)
    located = date.fromisoformat(bound)
    later = (
        (located.year, located.month) > (published.year, published.month)
        if precision == "month"
        else located > published
    )
    return (bound if later else None), precision, later


def evidence(target, news_items, listing_rows, plan):
    """Accepted witnesses for one document and the conservative availability bound."""
    witnesses, rejected = [], []
    named = sorted(
        (
            i
            for i in news_items
            if issuer_item(i, target["ticker"]) and news_names(target, i["title"])
        ),
        key=lambda i: (i["public_time"], i["news_id"]),
    )
    accepted_news = [i for i in named if plausible(target, i["public_time"][:10], plan)]
    rejected += [
        {"class": "broker_disclosure_feed", "date": i["public_time"][:10], "news_id": i["news_id"],
         "reason": "outside_plausible_window"}
        for i in named
        if i not in accepted_news
    ]  # fmt: skip
    if accepted_news:
        first = accepted_news[0]
        witnesses.append(
            {
                "class": "broker_disclosure_feed",
                "date": first["public_time"][:10],
                "provider_time": first["public_time"],
                "news_id": first["news_id"],
                "title": first["title"],
                "matching_items": len(accepted_news),
            }
        )
    links = [r for r in listing_rows if same_document(r["link"], target)]
    accepted_links = [r for r in links if plausible(target, r["date"], plan)]
    rejected += [
        {"class": "issuer_listing_date", "date": r["date"], "page_url": r["page_url"],
         "reason": "outside_plausible_window"}
        for r in links
        if r not in accepted_links
    ]  # fmt: skip
    if accepted_links:
        latest = max(accepted_links, key=lambda r: (r["date"], r["page_url"], r["offset"]))
        witnesses.append(
            {
                "class": "issuer_listing_date",
                "date": latest["date"],
                "page_url": latest["page_url"],
                "offset": latest["offset"],
                "distinct_dates": sorted({r["date"] for r in accepted_links}),
            }
        )
    combined = max((w["date"] for w in witnesses), default=None)
    bound, precision, revised = revision_bound(combined, target["source_url"])
    usable = max(d for d in [combined, bound] if d) if combined else None
    return {
        **{k: target[k] for k in ["version_id", "ticker", "kind", "period", "scope", "language"]},
        "status": "evidenced" if combined else "quarantined_without_accepted_witness",
        "publication_date": combined,
        "locator_revision_bound": bound,
        "locator_precision": precision,
        "byte_revision_warning": revised,
        "availability_date": usable,
        "available_at": (
            (date.fromisoformat(usable) + timedelta(days=1)).isoformat() + "T00:00:00+07:00"
            if usable
            else None
        ),
        "witness_classes": sorted(w["class"] for w in witnesses),
        "witnesses": witnesses,
        "rejected": rejected,
    }


def agreement(rows):
    """Day gaps between the two classes where both exist (feed minus issuer)."""
    gaps = []
    for row in rows:
        dates = {w["class"]: w["date"] for w in row["witnesses"]}
        if len(dates) == 2:
            gap = (
                date.fromisoformat(dates["broker_disclosure_feed"])
                - date.fromisoformat(dates["issuer_listing_date"])
            ).days
            gaps.append(gap)
    return {
        "documents_with_both": len(gaps),
        "same_day": sum(g == 0 for g in gaps),
        "within_one_day": sum(abs(g) <= 1 for g in gaps),
        "feed_later": sum(g > 0 for g in gaps),
        "feed_earlier": sum(g < 0 for g in gaps),
        "max_abs_gap_days": max((abs(g) for g in gaps), default=None),
    }
