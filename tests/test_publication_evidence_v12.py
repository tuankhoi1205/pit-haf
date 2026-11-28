"""Publication evidence v1.2: Techcombank trailing-date titles, exact links, plausibility."""

import json
from pathlib import Path

import pytest

from pit_haf.data import publication_evidence as pub10
from pit_haf.data import publication_evidence_v11 as pub11
from pit_haf.data import publication_evidence_v12 as pub
from pit_haf.research import publication_evidence as v10
from pit_haf.research import publication_evidence_v12 as runner

ROOT = Path(__file__).resolve().parents[1]
PLAN10 = pub10.Plan.model_validate_json((ROOT / v10.PROFILE).read_bytes())


@pytest.mark.parametrize(
    ("title", "day"),
    [
        ("BCTC 9 tháng năm 2023 – 23/10/2023", "2023-10-23"),
        ("BCTC năm 2023 đã kiểm toán - 28/03/2024", "2024-03-28"),
        ("BCTC năm 2025 đã kiểm toán Techcombank – phát hành ngày 16/3/2026", "2026-03-16"),
        ("BCTC 3 tháng đầu năm 2026 Techcombank – phát hành ngày 21/04/2026 ", "2026-04-21"),
        ("BCTC năm 2023 Techcombank", None),
        ("Báo cáo 23/10/2023 tóm tắt", None),
    ],
)
def test_trailing_dates_are_read_only_at_the_end_after_a_dash(title, day):
    assert pub.trailing_date(title) == day


def tcb_page(items):
    return json.dumps({"data": {"listViewDocumentFragmentList": {"items": items}}}).encode()


def item(title, *links):
    docs = [{"documentPath": {"_publishUrl": link}} for link in links]
    return {"categoryTitle": {"plaintext": title}, "documentItems": docs}


def target(period, url):
    year, part, end = pub10.period_end("financial_statement", period)
    return {
        "version_id": period, "ticker": "TCB", "kind": "financial_statement", "period": period,
        "year": year, "part": part, "period_end": end.isoformat(), "scope": "consolidated",
        "language": "vi", "source_url": url, "listing_url": None,
    }  # fmt: skip


def test_dates_bind_to_exact_links_and_misfiled_earlier_dates_are_rejected():
    q3 = "https://techcombank.com/doc/hop-nhat-3-Q23.pdf"
    q4 = "https://techcombank.com/doc/hop-nhat-4-Q23.pdf"
    rows = pub.tcb_items(
        tcb_page(
            [
                item("BCTC 9 tháng năm 2023 – 23/10/2023", q3),
                item("BCTC 6 tháng đầu năm 2023 – 24/07/2023", q4),
                item("Công văn giải trình", q4),
            ]
        ),
        "p",
    )
    assert [(r["link"], r["date"]) for r in rows] == [(q3, "2023-10-23"), (q4, "2023-07-24")]
    good = pub11.evidence(target("2023-Q3", q3), [], rows, [], [], PLAN10)
    assert good["available_at"] == "2023-10-24T00:00:00+07:00"
    misfiled = pub11.evidence(target("2023-Q4", q4), [], rows, [], [], PLAN10)
    assert misfiled["status"] == "quarantined_without_accepted_witness"
    assert misfiled["rejected"][0]["reason"] == "outside_plausible_window"


def test_plan_needs_the_pinned_v11_plan_and_no_network():
    raw = json.loads((ROOT / runner.PROFILE).read_bytes())
    pub.Plan.model_validate(raw)
    for change in [{"network_requests": 1}, {"base_plan_sha256": "0" * 64}]:
        bad = {**raw, **change}
        with pytest.raises(ValueError):
            runner.load(ROOT, json.dumps(bad).encode())
    with pytest.raises(ValueError):
        runner.load(ROOT, json.dumps({**raw, "added_rules": {"x.vn": "y"}}).encode())


def test_build_and_replay_without_network_over_sealed_v10_and_v11_captures(tmp_path):
    import gzip
    import hashlib

    from pit_haf.research import publication_evidence_v11 as v11

    root = tmp_path / "repo"
    (root / "configs").mkdir(parents=True)
    (root / "data").mkdir()
    q3 = "https://techcombank.com/doc/hop-nhat-3-Q23.pdf"
    meta = {"version_id": "c" * 64, "ticker": "TCB", "document_type": "financial_statement",
            "data_kind": "real_document", "reporting_period": "2023-Q3",
            "statement_scope": "consolidated", "source_url": q3, "title": "TCB FS 3Q23"}  # fmt: skip
    reg = gzip.compress(json.dumps({"metadata": meta}).encode(), mtime=0)
    (root / "data/reg.gz").write_bytes(reg)
    tcb_url = next(u for u in json.loads((ROOT / v10.PROFILE).read_bytes())["listing_pages"]
                   if "techcombank" in u)  # fmt: skip
    base = {**json.loads((ROOT / v10.PROFILE).read_bytes()), "tickers": ["TCB"],
            "news_years": [2023], "corpus_registry": "data/reg.gz",
            "corpus_registry_sha256": hashlib.sha256(reg).hexdigest(), "listing_pages": [tcb_url]}  # fmt: skip
    base_raw = json.dumps(base).encode()
    (root / v10.PROFILE).write_bytes(base_raw)
    page = tcb_page([item("BCTC 9 tháng năm 2023 – 23/10/2023", q3)])

    def fetch(url):
        if "iq.vietcap" in url:
            body = {"status": 200, "successful": True, "code": 0,
                    "data": {"content": [], "totalElements": 0, "totalPages": 0, "number": 0,
                             "size": 100, "last": True}}  # fmt: skip
            return json.dumps(body).encode(), {"final_url": url, "content_encoding": "identity"}
        if "techcombank" in url:
            return page, {"final_url": url, "content_encoding": "identity"}
        raise OSError("not needed")

    capture10 = v10.capture(root, fetcher=fetch, test_fixture=True)
    plan11 = {**json.loads((ROOT / v11.PROFILE).read_bytes()), "base_captures": [capture10.name],
              "base_plan_sha256": hashlib.sha256(base_raw).hexdigest(),
              "registries": [{"path": "data/reg.gz", "sha256": hashlib.sha256(reg).hexdigest()}]}  # fmt: skip
    raw11 = json.dumps(plan11).encode()
    (root / v11.PROFILE).write_bytes(raw11)
    capture11 = v11.capture(root, fetcher=fetch, test_fixture=True)
    plan12 = {**json.loads((ROOT / runner.PROFILE).read_bytes()),
              "base_plan_sha256": hashlib.sha256(raw11).hexdigest(),
              "base_v11_captures": [capture11.name]}  # fmt: skip
    folder, summary = runner.build(root, json.dumps(plan12).encode(), test_fixture=True)
    assert summary["statuses"] == {"evidenced": 1}
    assert summary["listing_rows_v12_tcb_trailing_date"] == 1
    assert runner.replay(root, folder, test_fixture=True) == summary
    evidence = folder / "evidence.json"
    evidence.write_bytes(evidence.read_bytes().replace(b"2023-10-24T00", b"2023-10-01T00"))
    with pytest.raises(ValueError):
        runner.replay(root, folder, test_fixture=True)
