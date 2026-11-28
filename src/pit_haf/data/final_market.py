"""Final protocol v1.0 market inputs: one-vendor raw bars, session calendar and ex-date witnesses.

Prices come only from VNDIRECT (stocks x1000 to VND, VNINDEX in points); corporate-action
ex-dates are the union of three witnesses so a missed event in one source still blocks a
label window. Nothing here fills, drops or reorders a provider row.
"""

import re
from datetime import date, datetime
from decimal import Context, Decimal, localcontext
from typing import Literal
from urllib.parse import urlencode

from pydantic import Field, model_validator

from pit_haf.backtest.contracts import Contract
from pit_haf.backtest.engine import literal
from pit_haf.data import event_catalog
from pit_haf.data.trade_prices import number

PROTOCOL = "final_market_panel_v1.0"
PRICE_API = "https://api-finfo.vndirect.com.vn/v4/"
WITNESSES = (
    "vietcap_exright_date",
    "reference_price_differs_from_previous_close",
    "vendor_adjustment_factor_change",
)
QUARANTINE = ("ohlc_order_invalid", "non_positive_price", "zero_matched_volume")


class Plan(Contract):
    protocol: Literal["final_market_capture_v1.0"]
    final_protocol: Literal["pit_haf_final_protocol_v1.0"]
    start: str
    end: str
    window_note: str
    tickers: list[str] = Field(min_length=1, max_length=30)
    index: Literal["VNINDEX"]
    price_vendor: Literal["VNDIRECT"]
    event_vendor: Literal["Vietcap"]
    page_size: Literal[1000]
    adjustment_factor_tolerance: str
    quarantine_when: list[str]
    ex_date_witnesses: list[str]
    ex_date_rule: str

    @model_validator(mode="after")
    def window(self):
        first, last = date.fromisoformat(self.start), date.fromisoformat(self.end)
        if (
            first.isoformat() != self.start
            or last.isoformat() != self.end
            or not 0 <= (last - first).days <= 1461
        ):
            raise ValueError("Require ordered ISO dates within four years")
        if len(set(self.tickers)) != len(self.tickers) or any(
            not re.fullmatch(r"[A-Z]{3}", t) for t in self.tickers
        ):
            raise ValueError("Require unique three-letter tickers")
        if tuple(self.quarantine_when) != QUARANTINE or tuple(self.ex_date_witnesses) != WITNESSES:
            raise ValueError("Quarantine and ex-date witness rules differ from the registered set")
        tolerance = Decimal(self.adjustment_factor_tolerance)
        if not Decimal("0.0001") <= tolerance <= Decimal("0.01"):
            raise ValueError("Adjustment factor tolerance must stay between 0.01% and 1%")
        return self


def event_plan(plan):
    return event_catalog.Plan(
        protocol="event_catalog_capture_v0.1",
        start=plan.start,
        end=plan.end,
        symbols=list(plan.tickers),
    )


def price_url(plan, code):
    if code != plan.index and code not in plan.tickers:
        raise ValueError("Code is outside the market capture plan")
    path = "vnmarket_prices" if code == plan.index else "stock_prices"
    query = {
        "sort": "date",
        "size": 1000,
        "q": f"code:{code}~date:gte:{plan.start}~date:lte:{plan.end}",
    }
    return PRICE_API + path + "?" + urlencode(query)


def sources(plan):
    """Every request of one capture, in a fixed order; IDs are file stems."""
    rows = [{"id": f"price_{plan.index}", "kind": "price", "code": plan.index}]
    rows += [{"id": f"price_{t}", "kind": "price", "code": t} for t in plan.tickers]
    rows += [{"id": f"events_{t}", "kind": "events", "code": t} for t in plan.tickers]
    for row in rows:
        row["url"] = (
            price_url(plan, row["code"])
            if row["kind"] == "price"
            else event_catalog.source_url(event_plan(plan), row["code"])
        )
    return rows


def session(value, plan):
    if not isinstance(value, str):
        raise ValueError("Missing session date")
    day = datetime.strptime(value, "%Y-%m-%d").date()
    if day.isoformat() != value or not plan.start <= value <= plan.end:
        raise ValueError("Session date is noncanonical or outside the plan window")
    return value


def decode_prices(raw, plan, code, *, encoding):
    price_url(plan, code)
    data = event_catalog.json_payload(raw, encoding)
    if not isinstance(data, dict) or not isinstance(data.get("data"), list):
        raise ValueError("Price response requires a data array")
    total, pages = data.get("totalElements"), data.get("totalPages")
    if (
        any(
            type(data.get(k)) is not int
            for k in ["currentPage", "size", "totalElements", "totalPages"]
        )
        or data["currentPage"] != 1
        or data["size"] != 1000
        or pages != (total + 999) // 1000
        or not 0 < total <= 1000
        or len(data["data"]) != total
    ):
        raise ValueError("Price response must be one complete page of at most 1000 rows")
    is_index = code == plan.index
    rows, seen = [], set()
    with localcontext(Context(prec=50)):
        for ordinal, row in enumerate(data["data"]):
            if not isinstance(row, dict) or row.get("code") != code or row.get("floor") != "HOSE":
                raise ValueError("Price row identity differs from the requested HOSE code")
            if row.get("type") != ("COMPOSITE" if is_index else "STOCK"):
                raise ValueError("Price row type differs from the requested instrument kind")
            day = session(row.get("date"), plan)
            if day in seen:
                raise ValueError("Duplicate session in price response; never deduplicate")
            seen.add(day)
            scale = Decimal(1 if is_index else 1000)
            bar = {
                name: literal(number(row[name], string=False) * scale)
                for name in ["open", "high", "low", "close"]
            }
            if not is_index:
                for name in ["open", "high", "low", "close"]:
                    key = "ad" + name.title()
                    bar["adjusted_" + name] = literal(number(row[key], string=False) * scale)
                bar["reference"] = literal(number(row["basicPrice"], string=False) * scale)
            volume = number(row["nmVolume"], string=False)
            if volume != volume.to_integral_value() or volume > 10**13:
                raise ValueError("Matched volume must be a whole number")
            issues = []
            values = [Decimal(bar[k]) for k in ["open", "high", "low", "close"]]
            if not values[2] <= min(values[0], values[3]) <= max(values[0], values[3]) <= values[1]:
                issues.append("ohlc_order_invalid")
            if any(Decimal(v) <= 0 for v in bar.values()):
                issues.append("non_positive_price")
            if volume == 0:
                issues.append("zero_matched_volume")
            rows.append(
                {
                    "session": day,
                    **bar,
                    "volume": int(volume),
                    "source_row": ordinal,
                    "provider_time_label": row.get("time"),
                    "quarantine": issues,
                }
            )
    rows.sort(key=lambda r: r["session"])
    return {
        "code": code,
        "kind": "index" if is_index else "stock",
        "unit": "index_points" if is_index else "VND",
        "multiplier": "1" if is_index else "1000",
        "provider_total": total,
        "rows": rows,
    }


def decode_events(raw, plan, ticker, *, encoding):
    catalog = event_catalog.decode(raw, event_plan(plan), ticker, encoding=encoding)
    if not catalog["provider_page_complete"]:
        raise ValueError("Event page is incomplete; pagination beyond 50 rows is not registered")
    return catalog


def reference_witness(rows):
    """Sessions whose exchange reference price differs from the previous observed close."""
    found = []
    for previous, current in zip(rows, rows[1:], strict=False):
        if Decimal(current["reference"]) != Decimal(previous["close"]):
            found.append(
                {
                    "session": current["session"],
                    "previous_session": previous["session"],
                    "previous_close": previous["close"],
                    "reference": current["reference"],
                }
            )
    return found


def factor_witness(rows, tolerance):
    """Sessions where the vendor's adjusted/raw close factor moves by more than the tolerance."""
    found, tolerance = [], Decimal(tolerance)
    with localcontext(Context(prec=50)):
        for previous, current in zip(rows, rows[1:], strict=False):
            before = Decimal(previous["adjusted_close"]) / Decimal(previous["close"])
            after = Decimal(current["adjusted_close"]) / Decimal(current["close"])
            change = abs(after / before - 1)
            if change > tolerance:
                found.append(
                    {
                        "session": current["session"],
                        "previous_session": previous["session"],
                        "factor_change": literal(change.quantize(Decimal("0.000001"))),
                    }
                )
    return found


def ex_dates(ticker, rows, catalog, tolerance):
    """Union of witnesses per session; each date keeps the witnesses that named it."""
    named = {}
    for event in catalog["events"]:
        if event["observed_ex_date"] is not None:
            named.setdefault(event["observed_ex_date"], set()).add(WITNESSES[0])
    for item in reference_witness(rows):
        named.setdefault(item["session"], set()).add(WITNESSES[1])
    for item in factor_witness(rows, tolerance):
        named.setdefault(item["session"], set()).add(WITNESSES[2])
    sessions = {r["session"] for r in rows}
    return [
        {
            "ticker": ticker,
            "ex_date": day,
            "witnesses": sorted(named[day]),
            "all_witnesses_agree": len(named[day]) == len(WITNESSES),
            "is_observed_session": day in sessions,
        }
        for day in sorted(named)
    ]


def coverage(calendar, rows):
    days = [r["session"] for r in rows]
    inside = set(calendar)
    return {
        "sessions": len(days),
        "missing_index_sessions": sorted(inside - set(days)),
        "outside_index_calendar": sorted(set(days) - inside),
        "quarantined": [r["session"] for r in rows if r["quarantine"]],
    }
