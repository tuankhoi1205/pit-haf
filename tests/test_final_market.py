"""Final market panel v1.0: one-vendor bars, ex-date witnesses, sealed capture, build and replay."""

import json
import shutil
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path

import pytest

from pit_haf.data import final_market as market
from pit_haf.research import final_market as runner
from pit_haf.research import final_protocol

ROOT = Path(__file__).resolve().parents[1]
PLAN = json.loads((ROOT / runner.PROFILE).read_bytes())


def plan(**changes):
    return market.Plan.model_validate({**PLAN, **changes})


def sessions(start, end):
    day, result = date.fromisoformat(start), []
    while day <= date.fromisoformat(end):
        if day.weekday() < 5:
            result.append(day.isoformat())
        day += timedelta(days=1)
    return result


def price_payload(code, days, *, index=False, ex=None, cash=Decimal("1")):
    """Synthetic VNDIRECT rows in thousand VND; an ex-date lowers the reference by ``cash``."""
    rows, close = [], Decimal("20")
    for day in days:
        reference = close - cash if day == ex else close
        open_, close = reference + Decimal("0.1"), reference + Decimal("0.2")
        row = {
            "code": code,
            "date": day,
            "time": "15:00:00",
            "floor": "HOSE",
            "type": "COMPOSITE" if index else "STOCK",
            "open": open_,
            "high": close + Decimal("0.1"),
            "low": reference,
            "close": close,
            "nmVolume": Decimal("1000.0"),
        }
        if not index:
            row.update(
                basicPrice=reference,
                adOpen=open_,
                adHigh=close + Decimal("0.1"),
                adLow=reference,
                adClose=close,
            )
        rows.append(row)
    if ex is not None:
        # Back-adjust rows before the ex-date the way a vendor's adjusted series does.
        ratio = (Decimal("20.2") - cash) / Decimal("20.2")
        for row in rows:
            if row["date"] < ex:
                for key in ["adOpen", "adHigh", "adLow", "adClose"]:
                    row[key] = (row[key] * ratio).quantize(Decimal("0.001"))
    rows.reverse()
    return {
        "data": rows,
        "currentPage": 1,
        "size": 1000,
        "totalElements": len(rows),
        "totalPages": 1,
    }


def event_payload(ticker, events):
    content = [
        {
            "id": f"{ticker}{i}",
            "ticker": ticker,
            "organCode": ticker,
            "eventCode": code,
            "eventTitleEn": title,
            "publicDate": None,
            "recordDate": (date.fromisoformat(ex) + timedelta(days=1)).isoformat() + "T00:00:00",
            "exrightDate": ex + "T00:00:00",
            "payoutDate": None,
            "listingDate": None,
            "displayDate1": ex + "T00:00:00",
            "displayDate2": None,
        }
        for i, (code, title, ex) in enumerate(events)
    ]
    data = {
        "content": content,
        "totalElements": len(content),
        "totalPages": (len(content) + 49) // 50,
        "numberOfElements": len(content),
        "size": 50,
        "number": 0,
        "first": True,
        "last": True,
    }
    return {"status": 200, "successful": True, "code": 0, "data": data}


def encode(value):
    return json.dumps(value, default=float).encode()


def test_plan_binds_the_locked_universe_and_registered_sources():
    protocol, _ = final_protocol.load(ROOT)
    current = plan()
    assert current.tickers == protocol.universe["tickers"]
    rows = market.sources(current)
    assert len(rows) == 1 + 2 * len(current.tickers) and rows[0]["code"] == "VNINDEX"
    assert "vnmarket_prices" in rows[0]["url"] and "stock_prices" in rows[1]["url"]
    assert all("iq.vietcap.com.vn" in r["url"] for r in rows if r["kind"] == "events")
    for change in [{"start": "2026-02-01"}, {"tickers": ["FPT", "FPT"]}, {"quarantine_when": []}]:
        with pytest.raises(ValueError):
            plan(**change)


def test_prices_keep_units_flag_bad_bars_and_refuse_identity_changes():
    current = plan(start="2025-01-01", end="2025-01-31")
    days = sessions("2025-01-02", "2025-01-10")
    stock = market.decode_prices(
        encode(price_payload("FPT", days)), current, "FPT", encoding="identity"
    )
    assert stock["unit"] == "VND" and stock["rows"][0]["open"] == "20100"
    assert [r["session"] for r in stock["rows"]] == days
    index = market.decode_prices(
        encode(price_payload("VNINDEX", days, index=True)), current, "VNINDEX", encoding="identity"
    )
    assert index["unit"] == "index_points" and index["rows"][0]["open"] == "20.1"
    bad = price_payload("FPT", days)
    bad["data"][0]["close"] = Decimal("99")
    bad["data"][1]["nmVolume"] = Decimal("0")
    flagged = market.decode_prices(encode(bad), current, "FPT", encoding="identity")["rows"]
    assert flagged[-1]["quarantine"] == ["ohlc_order_invalid"]
    assert flagged[-2]["quarantine"] == ["zero_matched_volume"]
    for mutate in ["code", "duplicate", "count", "type", "window"]:
        payload = price_payload("FPT", days)
        if mutate == "code":
            payload["data"][0]["code"] = "HPG"
        elif mutate == "duplicate":
            payload["data"][1]["date"] = payload["data"][0]["date"]
        elif mutate == "count":
            payload["totalElements"] += 1
        elif mutate == "type":
            payload["data"][0]["type"] = "COMPOSITE"
        else:
            payload["data"][0]["date"] = "2025-02-03"
        with pytest.raises(ValueError):
            market.decode_prices(encode(payload), current, "FPT", encoding="identity")


def test_ex_dates_are_the_union_of_three_witnesses():
    current = plan(start="2025-01-01", end="2025-01-31")
    days = sessions("2025-01-02", "2025-01-17")
    rows = market.decode_prices(
        encode(price_payload("FPT", days, ex="2025-01-09")), current, "FPT", encoding="identity"
    )["rows"]
    events = market.decode_events(
        encode(
            event_payload(
                "FPT",
                [
                    ("DIV", "Cash Dividend - Year 2024 - 1,000 VND", "2025-01-09"),
                    ("ISS", "Share Issue - ESOP ratio 0.5%", "2025-01-14"),
                ],
            )
        ),
        current,
        "FPT",
        encoding="identity",
    )
    found = market.ex_dates("FPT", rows, events, current.adjustment_factor_tolerance)
    assert [(f["ex_date"], f["all_witnesses_agree"]) for f in found] == [
        ("2025-01-09", True),
        ("2025-01-14", False),
    ]
    assert found[1]["witnesses"] == ["vietcap_exright_date"]
    quiet = market.ex_dates("FPT", rows, {"events": []}, current.adjustment_factor_tolerance)
    assert [f["witnesses"] for f in quiet] == [
        ["reference_price_differs_from_previous_close", "vendor_adjustment_factor_change"]
    ]


def fixture_root(tmp_path):
    root = tmp_path / "repo"
    (root / "configs").mkdir(parents=True)
    shutil.copy(ROOT / final_protocol.PROFILE, root / final_protocol.PROFILE)
    raw = encode({**PLAN, "start": "2025-10-01", "end": "2026-01-31"})
    (root / runner.PROFILE).write_bytes(raw)
    return root, raw


def fetcher_for(current, *, fail=None, calls=None):
    days = sessions(current.start, current.end)
    urls = {s["url"]: s for s in market.sources(current)}

    def fetch(url):
        source = urls[url]
        if calls is not None:
            calls.append(source["id"])
        if source["id"] == fail:
            raise OSError("synthetic network failure")
        if source["kind"] == "events":
            items = [("DIV", "Cash Dividend - Year 2025 - 1,000 VND", "2025-12-03")]
            body = event_payload(source["code"], items if source["code"] == "FPT" else [])
        elif source["code"] == "VNINDEX":
            body = price_payload("VNINDEX", days, index=True)
        else:
            ex = "2025-12-03" if source["code"] == "FPT" else None
            body = price_payload(source["code"], days, ex=ex)
        return encode(body), {"http_status": 200, "final_url": url, "content_encoding": "identity"}

    return fetch


def test_capture_records_failures_without_retry_and_build_refuses_them(tmp_path):
    root, raw = fixture_root(tmp_path)
    current = market.Plan.model_validate_json(raw)
    with pytest.raises(ValueError):
        runner.capture(root, fetcher=fetcher_for(current))
    calls = []
    folder = runner.capture(
        root, fetcher=fetcher_for(current, fail="price_HPG", calls=calls), test_fixture=True
    )
    assert calls.count("price_HPG") == 1 and len(calls) == 27
    manifest = json.loads((folder / "manifest.json").read_bytes())
    assert manifest["failed"] == ["price_HPG"] and manifest["captured"] == 26
    with pytest.raises(ValueError, match="price_HPG"):
        runner.build(root, folder.name, test_fixture=True)


def test_build_labels_skip_ex_date_windows_and_replay_detects_tampering(tmp_path):
    root, raw = fixture_root(tmp_path)
    current = market.Plan.model_validate_json(raw)
    capture = runner.capture(root, fetcher=fetcher_for(current), test_fixture=True)
    folder, summary = runner.build(root, capture.name, test_fixture=True)
    rows = json.loads((folder / "samples.json").read_bytes())
    by_key = {(r["ticker"], r["month"]): r for r in rows}
    assert by_key[("FPT", "2025-11")]["label_status"] == "corporate_action_ex_date_in_window"
    assert by_key[("HPG", "2025-11")]["label_status"] == "available"
    assert by_key[("HPG", "2025-11")]["label"] == "UP"
    assert summary["test_direction_counts"].startswith("not computed")
    assert "2023-07" in summary["months_without_sessions"]
    assert runner.replay(root, folder, test_fixture=True) == summary
    samples = folder / "samples.json"
    samples.write_bytes(samples.read_bytes().replace(b'"UP"', b'"DOWN"', 1))
    with pytest.raises(ValueError):
        runner.replay(root, folder, test_fixture=True)
