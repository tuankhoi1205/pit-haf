"""Publication-date witnesses v1.0: title rules, listing rules, conservative bound, seal and replay."""

import gzip
import hashlib
import json
from pathlib import Path

import pytest

from pit_haf.data import publication_evidence as pub
from pit_haf.research import publication_evidence as runner

ROOT = Path(__file__).resolve().parents[1]
PLAN = json.loads((ROOT / runner.PROFILE).read_bytes())


def plan(**changes):
    return pub.Plan.model_validate({**PLAN, **changes})


def target(kind="annual_report", period="2023", scope="unknown", language="vi", **extra):
    year, part, end = pub.period_end(kind, period)
    return {
        "version_id": "v" + period + scope,
        "ticker": "FPT",
        "kind": kind,
        "period": period,
        "year": year,
        "part": part,
        "period_end": end.isoformat(),
        "scope": scope,
        "language": language,
        "source_url": "https://fpt.com/media/report.pdf",
        **extra,
    }


def test_plan_refuses_unregistered_rules_and_hosts():
    assert plan().tickers[0] == "ACB"
    for change in [
        {"listing_rules": {"www.hoaphat.com.vn": "item_link_then_time_cell"}},
        {"listing_pages": ["https://example.com/list"]},
        {"news_years": [2024, 2023]},
        {"plausible_days_after_period_end": [0, 400]},
    ]:
        with pytest.raises(ValueError):
            plan(**change)


@pytest.mark.parametrize(
    ("document", "title", "named"),
    [
        (target(), "FPT:  Báo cáo thường niên năm 2023", True),
        (target(), "HPG:  Công bố Báo cáo thường niên 2023", True),
        (target(), "FPT:  Báo cáo thường niên năm 2022", False),
        (target(), "FPT:  Nghị quyết HĐQT thông qua Báo cáo thường niên 2023", False),
        (target(), "FPT:  Báo cáo thường niên năm 2023 (bản tiếng Anh)", False),
        (target(language="en"), "FPT:  Báo cáo thường niên năm 2023 (bản tiếng Anh)", True),
        (
            target("financial_statement", "2024-Q1", "consolidated"),
            "VCB:  Công bố đường dẫn BCTC riêng và HN Q1/2024",
            True,
        ),
        (
            target("financial_statement", "2024-Q1", "parent"),
            "VCB:  Công bố đường dẫn BCTC riêng và HN Q1/2024",
            True,
        ),
        (
            target("financial_statement", "2023-Q2", "parent"),
            "HPG:  BCTC hợp nhất quý II năm 2023",
            False,
        ),
        (
            target("financial_statement", "2023-Q2", "consolidated"),
            "HPG:  BCTC hợp nhất quý II năm 2023",
            True,
        ),
        (
            target("financial_statement", "2023-Q3", "consolidated"),
            "HPG:  BCTC hợp nhất quý II năm 2023",
            False,
        ),
        (
            target("financial_statement", "2023", "consolidated"),
            "TCB:  BCTC hợp nhất năm 2023 đã kiểm toán",
            True,
        ),
        (target("financial_statement", "2023", "consolidated"), "TCB:  BCTC quý 4/2023", False),
        (
            target("financial_statement", "2023-H1", "consolidated"),
            "TCB:  BCTC bán niên 2023 đã soát xét",
            True,
        ),
        (
            target("financial_statement", "2024", "consolidated"),
            "TCB:  Thông báo ký hợp đồng kiểm toán BCTC 2024",
            False,
        ),
    ],
)
def test_feed_titles_name_documents_by_fixed_rules(document, title, named):
    assert pub.news_names(document, title) is named


HPG = b"""<div class="item item-child"><div class="name">
<a target="_blank" href="https://file.hoaphat.com.vn/2023/07/bctc-hn-q2.pdf">BCTC</a> </div>
<div class="time"> 28/07/2023 </div></div>"""
PNJ = (
    '- BCTC quý 1 năm 2024 (Hợp nhất) (22/04/2024): <a href="https://cdn.pnj.io/q1-hn.pdf">Tải về</a>'
    ' | <a href="https://cdn.pnj.io/q1-hn-en.pdf">English Version</a><br />'
).encode()
TCB = json.dumps(
    {
        "data": {
            "listViewDocumentFragmentList": {
                "items": [
                    {
                        "categoryTitle": {
                            "plaintext": "BCTC quý 3/2024 – phát hành ngày 21/10/2024"
                        },
                        "documentItems": [
                            {
                                "documentPath": {
                                    "_publishUrl": "https://techcombank.com/doc/3q24.pdf"
                                }
                            }
                        ],
                    }
                ]
            }
        }
    },
    ensure_ascii=False,
).encode()


def test_listing_rules_bind_dates_to_exact_links():
    assert [(r["link"], r["date"]) for r in pub.listing_dates("www.hoaphat.com.vn", HPG, "p")] == [
        ("https://file.hoaphat.com.vn/2023/07/bctc-hn-q2.pdf", "2023-07-28")
    ]
    assert [(r["link"], r["date"]) for r in pub.listing_dates("www.pnj.com.vn", PNJ, "p")] == [
        ("https://cdn.pnj.io/q1-hn.pdf", "2024-04-22")
    ]
    assert [(r["link"], r["date"]) for r in pub.listing_dates("techcombank.com", TCB, "p")] == [
        ("https://techcombank.com/doc/3q24.pdf", "2024-10-21")
    ]
    with pytest.raises(ValueError):
        pub.listing_dates("example.com", HPG, "p")


def news(title, stamp, ticker="FPT"):
    return {
        "ticker": "FPT",
        "item_ticker": ticker,
        "news_id": stamp,
        "public_time": stamp,
        "title": title,
    }


def test_latest_accepted_witness_sets_availability_and_missing_evidence_quarantines():
    current = plan()
    document = target(source_url="https://fpt.com/media/report.pdf")
    items = [
        news("FPT:  Báo cáo thường niên năm 2023", "2024-03-27T11:11:00"),
        news("FPT:  Báo cáo thường niên năm 2023", "2024-04-02T09:00:00", ticker=None),
        news("Tin FPT: Báo cáo thường niên năm 2023", "2024-03-01T08:00:00", ticker=None),
        news("VIC và FPT: Báo cáo thường niên 2023", "2024-03-01T09:00:00", ticker="VIC"),
        news("FPT:  Báo cáo thường niên năm 2023", "2023-06-01T09:00:00"),
    ]
    listing = [
        {
            "page_url": "p",
            "link": "https://fpt.com/media/report.pdf?v=2",
            "date": "2024-03-28",
            "offset": 1,
        }
    ]
    row = pub.evidence(document, items, listing, current)
    assert row["publication_date"] == "2024-03-28"
    assert row["available_at"] == "2024-03-29T00:00:00+07:00"
    assert row["witnesses"][0]["provider_time"] == "2024-03-27T11:11:00"
    assert row["rejected"] == [
        {"class": "broker_disclosure_feed", "date": "2023-06-01", "news_id": "2023-06-01T09:00:00",
         "reason": "outside_plausible_window"}
    ]  # fmt: skip
    empty = pub.evidence(document, [], [], current)
    assert (
        empty["status"] == "quarantined_without_accepted_witness" and empty["available_at"] is None
    )
    assert pub.agreement([row]) == {
        "documents_with_both": 1,
        "same_day": 0,
        "within_one_day": 1,
        "feed_later": 0,
        "feed_earlier": 1,
        "max_abs_gap_days": 1,
    }


def registry_bytes():
    rows = [
        {
            "metadata": {
                "version_id": "a" * 64,
                "ticker": "FPT",
                "document_type": "annual_report",
                "data_kind": "real_document",
                "reporting_period": "2023",
                "statement_scope": "unknown",
                "source_url": "https://fpt.com/media/report.pdf",
                "listing_url": "https://fpt.com/vi/nha-dau-tu",
                "title": "FPT annual report 2023 Vietnamese",
            }
        },
        {
            "metadata": {
                "version_id": "b" * 64,
                "ticker": "FPT",
                "document_type": "annual_report",
                "data_kind": "real_document",
                "reporting_period": "2019",
                "source_url": "https://fpt.com/media/old.pdf",
                "title": "FPT annual report 2019",
            }
        },
    ]
    return gzip.compress("\n".join(json.dumps(r) for r in rows).encode(), mtime=0)


def feed_page(ticker, year, page, items):
    return {
        "status": 200,
        "successful": True,
        "code": 0,
        "data": {
            "content": items,
            "totalElements": len(items),
            "totalPages": (len(items) + 99) // 100,
            "number": page,
            "size": 100,
            "last": True,
        },
    }


def fixture(tmp_path):
    root = tmp_path / "repo"
    (root / "configs").mkdir(parents=True)
    (root / "data").mkdir()
    registry = registry_bytes()
    (root / "data/registry.jsonl.gz").write_bytes(registry)
    config = {
        **PLAN,
        "tickers": ["FPT"],
        "news_years": [2024],
        "corpus_registry": "data/registry.jsonl.gz",
        "corpus_registry_sha256": hashlib.sha256(registry).hexdigest(),
        "listing_pages": [PLAN["listing_pages"][0]],
    }
    raw = json.dumps(config).encode()
    (root / runner.PROFILE).write_bytes(raw)
    return root, raw


def fetcher(url):
    if "iq.vietcap" in url:
        item = {"id": "n1", "ticker": "FPT", "newsTitle": "FPT:  Báo cáo thường niên năm 2023",
                "publicDate": "2024-03-27T11:11:00"}  # fmt: skip
        body = feed_page("FPT", 2024, 0, [item])
    else:
        raise OSError("synthetic listing outage")
    return json.dumps(body, ensure_ascii=False).encode(), {
        "final_url": url,
        "content_encoding": "identity",
    }


def test_capture_build_and_replay_keep_listing_outages_visible(tmp_path):
    root, _ = fixture(tmp_path)
    with pytest.raises(ValueError):
        runner.capture(root, fetcher=fetcher)
    capture = runner.capture(root, fetcher=fetcher, test_fixture=True)
    manifest = json.loads((capture / "manifest.json").read_bytes())
    assert manifest["not_captured"] == ["listing_00"]
    folder, summary = runner.build(root, [capture.name], test_fixture=True)
    assert summary["documents"] == 1 and summary["statuses"] == {"evidenced": 1}
    assert summary["listing_pages_not_captured"][0]["status"] == "not_captured_in_any_run"
    rows = json.loads((folder / "evidence.json").read_bytes())
    assert rows[0]["available_at"] == "2024-03-28T00:00:00+07:00"
    assert runner.replay(root, folder, test_fixture=True) == summary
    evidence = folder / "evidence.json"
    evidence.write_bytes(evidence.read_bytes().replace(b"2024-03-28T00", b"2024-03-20T00"))
    with pytest.raises(ValueError):
        runner.replay(root, folder, test_fixture=True)


def test_locator_dated_after_publication_delays_availability():
    hpg = "https://file.hoaphat.com.vn/hoaphat-com-vn/2025/03/bao-cao-thuong-nien-2023.pdf"
    assert pub.locator_date(hpg) == ("2025-03-31", "month")
    assert pub.locator_date("https://x.vn/2025/03/20250318-ree-ar-2024.pdf") == (
        "2025-03-18",
        "day",
    )
    assert pub.locator_date("https://fpt.com/api/media/fpt_ar_2024_63d63bc4cd.pdf") == (None, None)
    assert pub.revision_bound("2023-07-28", "https://x.vn/2023/07/q2.pdf") == (None, "month", False)
    document = target(source_url=hpg)
    items = [news("FPT:  Công bố Báo cáo thường niên 2023", "2024-04-10T17:45:00", ticker=None)]
    row = pub.evidence(document, items, [], plan())
    assert row["publication_date"] == "2024-04-10" and row["byte_revision_warning"] is True
    assert row["available_at"] == "2025-04-01T00:00:00+07:00"


def test_supplementing_capture_fetches_only_missing_groups_and_builds_from_both(tmp_path):
    root, _ = fixture(tmp_path)
    calls = []

    def flaky(url):
        calls.append(url)
        if "iq.vietcap" in url and len(calls) == 1:
            raise TimeoutError("synthetic timeout")
        return (
            fetcher(url)
            if "iq.vietcap" in url
            else (HPG, {"final_url": url, "content_encoding": "identity"})
        )

    first = runner.capture(root, fetcher=flaky, test_fixture=True)
    assert json.loads((first / "manifest.json").read_bytes())["not_captured"] == [
        "news_FPT_2024_p00"
    ]
    _, partial = runner.build(root, [first.name], test_fixture=True)
    assert partial["news_coverage"] == {"missing": 1}
    assert partial["statuses"] == {"quarantined_without_accepted_witness": 1}
    assert partial["rows_with_incomplete_feed_years"] == 1
    second = runner.capture(root, fetcher=flaky, test_fixture=True, supplements=[first.name])
    manifest = json.loads((second / "manifest.json").read_bytes())
    assert (
        manifest["skipped_complete_in_supplements"] == ["listing_00"] and manifest["captured"] == 1
    )
    assert len(calls) == 3
    folder, summary = runner.build(root, [first.name, second.name], test_fixture=True)
    provenance = json.loads((folder / "source_provenance.json").read_bytes())
    assert provenance["sources"] == {"news_FPT_2024": second.name, "listing_00": first.name}
    assert provenance["news_coverage"] == {"news_FPT_2024": {"status": "complete", "pages": 1}}
    assert summary["statuses"] == {"evidenced": 1} and summary["listing_rows"] == 1
    assert runner.replay(root, folder, test_fixture=True) == summary
    other = json.loads((root / runner.PROFILE).read_bytes())
    with pytest.raises(ValueError, match="identical plan"):
        runner.capture(
            root,
            json.dumps({**other, "max_news_pages": 9}).encode(),
            fetcher=flaky,
            test_fixture=True,
            supplements=[first.name],
        )


def test_throttling_answer_stops_the_capture(tmp_path):
    root, _ = fixture(tmp_path)
    calls = []

    def teapot(url):
        calls.append(url)
        raise runner.urllib.error.HTTPError(url, 418, "", {}, None)

    folder = runner.capture(root, fetcher=teapot, test_fixture=True)
    manifest = json.loads((folder / "manifest.json").read_bytes())
    assert len(calls) == 1 and manifest["stopped_after_throttle"] == "news_FPT_2024_p00"
    assert manifest["pause_seconds"] == 0
