"""Publication evidence v1.1: v1.0 witnesses plus ACB CMS records and BIDV listing items.

v1.0 stays frozen; its news feed, listing rules, plausibility window and latest-witness
combination are reused unchanged. v1.1 adds two issuer evidence sources for the bank
supplement and a second registry. An ACB file whose CMS record was updated after creation may
have been replaced, so availability waits for the update date, as for a re-dated locator.
"""

import json
import re
from datetime import date, datetime, timedelta, timezone
from typing import Literal
from urllib.parse import unquote, urljoin, urlparse

from pydantic import Field, model_validator

from pit_haf.backtest.contracts import Contract
from pit_haf.data import publication_evidence as v10

PROTOCOL = "publication_evidence_v1.1"
RULES = {
    "acb.com.vn": "cms_post_created_updated",
    "bidv.com.vn": "embedded_item_publishdate",
}
CMS_STAMP = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{1,6})?Z")


class Registry(Contract):
    path: str
    sha256: str = Field(pattern=r"^[0-9a-f]{64}$")


class Plan(Contract):
    protocol: Literal["publication_evidence_capture_v1.1"]
    final_protocol: Literal["pit_haf_final_protocol_v1.0"]
    base_plan: str
    base_plan_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    base_captures: list[str] = Field(min_length=1, max_length=10)
    registries: list[Registry] = Field(min_length=1, max_length=5)
    listing_pages: list[str] = Field(min_length=1, max_length=20)
    listing_rules: dict[str, str]
    cms_utc_offset: Literal["+07:00"]
    evidence_classes: dict[str, str]
    inherits: str

    @model_validator(mode="after")
    def consistent(self):
        if self.listing_rules != RULES:
            raise ValueError("v1.1 listing rules differ from the implemented set")
        if any(
            urlparse(u).scheme != "https" or urlparse(u).netloc not in RULES
            for u in self.listing_pages
        ):
            raise ValueError("v1.1 listing pages must be HTTPS pages of a host with a v1.1 rule")
        if len({r.path for r in self.registries}) != len(self.registries):
            raise ValueError("Registries must be distinct")
        return self


def local_day(stamp, offset_hours=7):
    if not isinstance(stamp, str) or not CMS_STAMP.fullmatch(stamp):
        raise ValueError("CMS timestamp must be an explicit UTC instant")
    moment = datetime.fromisoformat(stamp.replace("Z", "+00:00"))
    return moment.astimezone(timezone(timedelta(hours=offset_hours))).date().isoformat()


def acb_posts(raw, page_url):
    """ACB posts API page: one row per post with a featured file."""
    data = json.loads(raw)
    if not isinstance(data, dict) or not isinstance(data.get("data"), list):
        raise ValueError("ACB posts response needs a data array")
    rows = []
    for post in data["data"]:
        image = post.get("featured_image") or {}
        link = image.get("path")
        if not isinstance(link, str) or not link.lower().endswith(".pdf"):
            continue
        created, updated = local_day(post["created_at"]), local_day(post["updated_at"])
        if updated < created:
            raise ValueError("CMS update precedes creation")
        rows.append(
            {
                "page_url": page_url,
                "link": link,
                "post_id": post["id"],
                "created_at": post["created_at"],
                "updated_at": post["updated_at"],
                "date": created,
                "updated_date": updated,
            }
        )
    return rows


BIDV_ITEM = re.compile(
    r"var itemTN = \{[^{}]*?\btitle: formatTitle\('([^']*)'\),\s*publishdate: '(\d{2})/(\d{2})/(20\d{2})',"
    r"\s*file_title: formatTitle\('([^']*)'\)[^{}]*?path: '([^']*)'\s*\}"
)


def bidv_items(raw, page_url):
    """Annual-report items embedded in the BIDV listing script: date, file and detail page."""
    body = raw.decode("utf-8")
    rows = []
    for match in BIDV_ITEM.finditer(body):
        title, day, month, year, file_title, path = match.groups()
        rows.append(
            {
                "page_url": page_url,
                "title": title,
                "date": v10.day_of(day, month, year),
                "link": urljoin(page_url, file_title.replace("&amp;", "&")),
                "detail": urljoin(page_url, path),
                "offset": match.start(),
            }
        )
    return rows


def same_page(left, right):
    if not left or not right:
        return False
    a, b = urlparse(left), urlparse(right)

    def norm(path):
        return unquote(path).replace("+", " ").rstrip("/")

    return a.netloc == b.netloc and norm(a.path) == norm(b.path)


def evidence(target, news_items, listing_rows, bidv_rows, acb_rows, plan10):
    """v1.0 evidence, then BIDV listing and ACB CMS witnesses and the CMS revision bound."""
    row = v10.evidence(target, news_items, listing_rows, plan10)
    witnesses, rejected = list(row["witnesses"]), list(row["rejected"])
    bidv = [
        r for r in bidv_rows
        if v10.same_document(r["link"], target) or same_page(r["detail"], target.get("listing_url"))
    ]  # fmt: skip
    for item in bidv:
        if not v10.plausible(target, item["date"], plan10):
            rejected.append({"class": "issuer_listing_date", "date": item["date"],
                             "page_url": item["page_url"], "reason": "outside_plausible_window"})  # fmt: skip
    accepted = [r for r in bidv if v10.plausible(target, r["date"], plan10)]
    if accepted:
        latest = max(accepted, key=lambda r: (r["date"], r["offset"]))
        witnesses.append(
            {
                "class": "issuer_listing_date",
                "date": latest["date"],
                "page_url": latest["page_url"],
                "basis": "file_link"
                if v10.same_document(latest["link"], target)
                else "detail_page",
                "item_title": latest["title"],
            }
        )
    cms = [r for r in acb_rows if v10.same_document(r["link"], target)]
    cms_bound = None
    if cms:
        record = max(cms, key=lambda r: (r["updated_date"], r["post_id"]))
        if v10.plausible(target, record["date"], plan10):
            witnesses.append(
                {
                    "class": "issuer_cms_record",
                    "date": record["date"],
                    "post_id": record["post_id"],
                    "created_at": record["created_at"],
                    "updated_at": record["updated_at"],
                }
            )
        else:
            rejected.append({"class": "issuer_cms_record", "date": record["date"],
                             "post_id": record["post_id"], "reason": "outside_plausible_window"})  # fmt: skip
        if record["updated_date"] > record["date"]:
            cms_bound = record["updated_date"]
    combined = max((w["date"] for w in witnesses), default=None)
    locator, precision, located_later = v10.revision_bound(combined, target["source_url"])
    cms_later = bool(combined and cms_bound and cms_bound > combined)
    bounds = [d for d in [combined, locator, cms_bound if cms_later else None] if d]
    usable = max(bounds) if combined else None
    return {
        **{k: target[k] for k in ["version_id", "ticker", "kind", "period", "scope", "language"]},
        "status": "evidenced" if combined else "quarantined_without_accepted_witness",
        "publication_date": combined,
        "locator_revision_bound": locator,
        "locator_precision": precision,
        "cms_revision_bound": cms_bound if cms_later else None,
        "byte_revision_warning": located_later or cms_later,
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
    """Feed minus issuer day gaps, where the feed and any issuer class both exist."""
    gaps = []
    for row in rows:
        feed = [w["date"] for w in row["witnesses"] if w["class"] == "broker_disclosure_feed"]
        issuer = [w["date"] for w in row["witnesses"] if w["class"] != "broker_disclosure_feed"]
        if feed and issuer:
            gaps.append((date.fromisoformat(feed[0]) - date.fromisoformat(max(issuer))).days)
    return {
        "documents_with_feed_and_issuer": len(gaps),
        "same_day": sum(g == 0 for g in gaps),
        "within_one_day": sum(abs(g) <= 1 for g in gaps),
        "feed_later": sum(g > 0 for g in gaps),
        "feed_earlier": sum(g < 0 for g in gaps),
        "max_abs_gap_days": max((abs(g) for g in gaps), default=None),
    }
