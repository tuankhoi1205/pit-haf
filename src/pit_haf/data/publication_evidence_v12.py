"""Publication evidence v1.2: Techcombank issue dates printed after a dash in list titles.

v1.0 reads a Techcombank list date only after the words "phát hành ngày". Most older items
print the date at the end of the title instead ("BCTC 9 tháng năm 2023 – 23/10/2023"). v1.2
adds that reading as a separate rule over the same captured lists; the date binds only to the
item's own document links, and the v1.0 plausibility window still applies at evidence time.
"""

import json
import re
import unicodedata
from typing import Literal

from pydantic import Field

from pit_haf.backtest.contracts import Contract
from pit_haf.data import publication_evidence as v10

PROTOCOL = "publication_evidence_v1.2"
RULES = {"techcombank.com": "category_title_trailing_date"}
TRAILING = re.compile(r"[–—-]\s*(?:phát hành ngày\s*)?(\d{1,2})/(\d{1,2})/(20\d{2})\s*$", re.I)


class Plan(Contract):
    protocol: Literal["publication_evidence_build_v1.2"]
    final_protocol: Literal["pit_haf_final_protocol_v1.0"]
    base_plan: str
    base_plan_sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    base_v11_captures: list[str] = Field(min_length=1, max_length=10)
    added_rules: dict[str, str]
    rule_note: str
    network_requests: Literal[0]


def trailing_date(title):
    match = TRAILING.search(unicodedata.normalize("NFC", title or "").strip())
    return v10.day_of(*match.groups()) if match else None


def tcb_items(raw, page_url):
    """(link, date) rows for list items whose title ends with a dash and a date."""
    items = json.loads(raw)["data"]["listViewDocumentFragmentList"]["items"]
    rows = []
    for index, item in enumerate(items):
        title = (item.get("categoryTitle") or {}).get("plaintext") or ""
        day = trailing_date(title)
        if day is None:
            continue
        for doc in item.get("documentItems") or []:
            link = (doc.get("documentPath") or {}).get("_publishUrl") or ""
            if link:
                rows.append(
                    {
                        "page_url": page_url,
                        "link": link,
                        "date": day,
                        "offset": index,
                        "title": title,
                    }
                )
    return rows
