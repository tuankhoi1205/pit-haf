"""Publication evidence v1.1: ACB CMS records, BIDV listing items, two registries, replay."""

import gzip
import hashlib
import json
from pathlib import Path

import pytest

from pit_haf.data import publication_evidence as pub10
from pit_haf.data import publication_evidence_v11 as pub
from pit_haf.research import publication_evidence as v10
from pit_haf.research import publication_evidence_v11 as runner

ROOT = Path(__file__).resolve().parents[1]
PLAN10 = json.loads((ROOT / v10.PROFILE).read_bytes())
PLAN11 = json.loads((ROOT / runner.PROFILE).read_bytes())

ACB_PAGE = json.dumps(
    {
        "data": [
            {
                "id": 8078,
                "created_at": "2024-03-27T04:26:11.000000Z",
                "updated_at": "2024-03-27T04:26:11.000000Z",
                "featured_image": {"path": "https://acb.com.vn/acbwebsite/files/BCTN 2023 signed.pdf"},
            },
            {
                "id": 8138,
                "created_at": "2024-04-03T18:30:00.000000Z",
                "updated_at": "2024-05-24T10:00:00.000000Z",
                "featured_image": {"path": "https://acb.com.vn/acbwebsite/files/chuong 10.pdf"},
            },
            {"id": 1, "created_at": "2024-01-01T00:00:00Z", "updated_at": "2024-01-01T00:00:00Z",
             "featured_image": {"path": "https://acb.com.vn/media/cover.png"}},
        ]
    }
).encode()  # fmt: skip
BIDV_PAGE = """
var itemTN = {
\ttype_pdf: 'File PDF' === '',
\tparenttitle: formatTitle('2024'),
\ttitle: formatTitle('Báo cáo thường niên 2023'),
\tpublishdate: '30/04/2024',
\tfile_title: formatTitle('/wps/wcm/connect/a5/CBTT+BCTN+2023.pdf?MOD=AJPERES&amp;CACHEID=x'),
\tfile_size: '165 KB',
\tpath: '/bidv/bao-cao/baocaothuongnien/2024/bctn+2023'
};
""".encode()
BIDV_URL = "https://bidv.com.vn/vn/quan-he-nha-dau-tu/bao-cao-va-tai-lieu/"


def plan10(**changes):
    return pub10.Plan.model_validate({**PLAN10, **changes})


def target(ticker, period, source_url, listing_url=None):
    year, part, end = pub10.period_end("annual_report", period)
    return {
        "version_id": ticker + period + source_url[-12:],
        "ticker": ticker,
        "kind": "annual_report",
        "period": period,
        "year": year,
        "part": part,
        "period_end": end.isoformat(),
        "scope": "unknown",
        "language": "vi",
        "source_url": source_url,
        "listing_url": listing_url,
    }


def test_plan_refuses_unregistered_rules_and_hosts():
    pub.Plan.model_validate(PLAN11)
    for change in [
        {"listing_rules": {"acb.com.vn": "cms_post_created_updated"}},
        {"listing_pages": ["https://example.com/x"]},
        {"registries": [PLAN11["registries"][0], PLAN11["registries"][0]]},
    ]:
        with pytest.raises(ValueError):
            pub.Plan.model_validate({**PLAN11, **change})


def test_acb_records_use_local_dates_and_bidv_items_bind_file_and_detail_page():
    rows = pub.acb_posts(ACB_PAGE, "p")
    assert [(r["post_id"], r["date"], r["updated_date"]) for r in rows] == [
        (8078, "2024-03-27", "2024-03-27"),
        (8138, "2024-04-04", "2024-05-24"),
    ]
    bad = json.loads(ACB_PAGE)
    bad["data"][0]["updated_at"] = "2024-03-01T00:00:00.000000Z"
    with pytest.raises(ValueError):
        pub.acb_posts(json.dumps(bad).encode(), "p")
    items = pub.bidv_items(BIDV_PAGE, BIDV_URL)
    assert items[0]["date"] == "2024-04-30" and items[0]["title"] == "Báo cáo thường niên 2023"
    assert (
        items[0]["link"]
        == "https://bidv.com.vn/wps/wcm/connect/a5/CBTT+BCTN+2023.pdf?MOD=AJPERES&CACHEID=x"
    )
    assert pub.same_page(
        items[0]["detail"], "https://bidv.com.vn/bidv/bao-cao/baocaothuongnien/2024/bctn%2B2023"
    )
    assert not pub.same_page(items[0]["detail"], "https://bidv.com.vn/bidv/bao-cao/2024/other")


def test_cms_update_delays_availability_and_detail_page_witness_counts():
    current = plan10()
    acb = pub.acb_posts(ACB_PAGE, "p")
    feed = [{"ticker": "ACB", "item_ticker": None, "news_id": "1", "public_time": "2024-03-28T15:02:00",
             "title": "ACB:  Công bố Báo cáo thường niên 2023"}]  # fmt: skip
    signed = pub.evidence(
        target("ACB", "2023", "https://acb.com.vn/acbwebsite/files/BCTN%202023%20signed.pdf"),
        feed, [], [], acb, current,
    )  # fmt: skip
    assert signed["available_at"] == "2024-03-29T00:00:00+07:00"
    assert signed["byte_revision_warning"] is False and signed["cms_revision_bound"] is None
    chapter = pub.evidence(
        target("ACB", "2023", "https://acb.com.vn/acbwebsite/files/chuong%2010.pdf"),
        feed, [], [], acb, current,
    )  # fmt: skip
    assert (
        chapter["publication_date"] == "2024-04-04"
        and chapter["cms_revision_bound"] == "2024-05-24"
    )
    assert (
        chapter["available_at"] == "2024-05-25T00:00:00+07:00" and chapter["byte_revision_warning"]
    )
    bidv = pub.evidence(
        target(
            "BID", "2023", "https://bidv.com.vn/wps/wcm/connect/81/BIDV+BCTN+2023.pdf?MOD=AJPERES",
            "https://bidv.com.vn/bidv/bao-cao/baocaothuongnien/2024/bctn2023+",
        ),
        [], [], pub.bidv_items(BIDV_PAGE, BIDV_URL), [], current,
    )  # fmt: skip
    assert bidv["status"] == "quarantined_without_accepted_witness"
    detail = pub.evidence(
        target(
            "BID", "2023", "https://bidv.com.vn/wps/wcm/connect/81/BIDV+BCTN+2023.pdf",
            "https://bidv.com.vn/bidv/bao-cao/baocaothuongnien/2024/bctn%2B2023",
        ),
        [], [], pub.bidv_items(BIDV_PAGE, BIDV_URL), [], current,
    )  # fmt: skip
    assert detail["witnesses"][0]["basis"] == "detail_page"
    assert detail["available_at"] == "2024-05-01T00:00:00+07:00"


def registry(rows):
    lines = [json.dumps({"metadata": r}) for r in rows]
    return gzip.compress("\n".join(lines).encode(), mtime=0)


def meta(version, ticker, period, source_url, listing_url=None):
    return {
        "version_id": version * 64,
        "ticker": ticker,
        "document_type": "annual_report",
        "data_kind": "real_document",
        "reporting_period": period,
        "statement_scope": "unknown",
        "source_url": source_url,
        "listing_url": listing_url,
        "title": f"{ticker} annual report {period}",
    }


def test_capture_build_replay_reads_v10_captures_and_two_registries(tmp_path):
    root = tmp_path / "repo"
    (root / "configs").mkdir(parents=True)
    (root / "data").mkdir()
    old = registry([meta("a", "FPT", "2023", "https://fpt.com/ar2023.pdf")])
    new = registry(
        [meta("b", "ACB", "2023", "https://acb.com.vn/acbwebsite/files/chuong%2010.pdf")]
    )
    (root / "data/old.gz").write_bytes(old)
    (root / "data/new.gz").write_bytes(new)
    base = {**PLAN10, "tickers": ["ACB", "FPT"], "news_years": [2024],
            "corpus_registry": "data/old.gz", "corpus_registry_sha256": hashlib.sha256(old).hexdigest(),
            "listing_pages": [PLAN10["listing_pages"][0]]}  # fmt: skip
    base_raw = json.dumps(base).encode()
    (root / v10.PROFILE).write_bytes(base_raw)

    def feed(url):
        if "iq.vietcap" in url:
            ticker = "FPT" if "ticker=FPT" in url else "ACB"
            item = {"id": ticker, "ticker": None, "newsTitle": f"{ticker}:  Báo cáo thường niên năm 2023",
                    "publicDate": "2024-03-27T11:11:00"}  # fmt: skip
            body = {"status": 200, "successful": True, "code": 0,
                    "data": {"content": [item], "totalElements": 1, "totalPages": 1, "number": 0,
                             "size": 100, "last": True}}  # fmt: skip
            return json.dumps(body).encode(), {"final_url": url, "content_encoding": "identity"}
        if "acb.com.vn" in url:
            return ACB_PAGE, {"final_url": url, "content_encoding": "identity"}
        if "bidv.com.vn" in url:
            return BIDV_PAGE, {"final_url": url, "content_encoding": "identity"}
        raise OSError("listing outage")

    capture10 = v10.capture(root, fetcher=feed, test_fixture=True)
    config = {**PLAN11, "base_captures": [capture10.name],
              "base_plan_sha256": hashlib.sha256(base_raw).hexdigest(),
              "registries": [{"path": "data/old.gz", "sha256": hashlib.sha256(old).hexdigest()},
                             {"path": "data/new.gz", "sha256": hashlib.sha256(new).hexdigest()}]}  # fmt: skip
    (root / runner.PROFILE).write_bytes(json.dumps(config).encode())
    with pytest.raises(ValueError):
        runner.capture(root, fetcher=feed)
    capture11 = runner.capture(root, fetcher=feed, test_fixture=True)
    folder, summary = runner.build(root, [capture11.name], test_fixture=True)
    assert summary["documents_by_registry"] == {"data/new.gz": 1, "data/old.gz": 1}
    assert summary["statuses"] == {"evidenced": 2} and summary["cms_revision_bounds"] == 1
    rows = {r["ticker"]: r for r in json.loads((folder / "evidence.json").read_bytes())}
    assert rows["ACB"]["available_at"] == "2024-05-25T00:00:00+07:00"
    assert rows["FPT"]["available_at"] == "2024-03-28T00:00:00+07:00"
    assert runner.replay(root, folder, test_fixture=True) == summary
    evidence = folder / "evidence.json"
    evidence.write_bytes(evidence.read_bytes().replace(b"2024-05-25T00", b"2024-04-05T00"))
    with pytest.raises(ValueError):
        runner.replay(root, folder, test_fixture=True)
