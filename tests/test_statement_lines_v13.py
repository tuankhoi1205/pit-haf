"""v0.13 fixes on synthetic geometry: currency words, relative period headers, centred labels."""

from pathlib import Path

import pytest
import test_statement_lines as lines

from pit_haf.data import financial_concepts as concepts
from pit_haf.data import pdf_tables_v12 as v12
from pit_haf.data import pdf_tables_v13 as v13
from pit_haf.data import statement_pages_v02 as pages
from pit_haf.verification import metric_resolution as resolver
from pit_haf.verification import metric_resolution_v02 as v02

ROOT = Path(__file__).resolve().parents[1]


def bind(page, module=v13, number=1):
    words = sorted(page.words, key=lambda w: (w["top"], w["x0"]))
    for i, w in enumerate(words):
        w["id"] = i
    return module.bind_words(
        words, width=page.width, height=page.height, content_hash=lines.HASH, page_number=number
    )


def items(table, year="2024"):
    panels = {p["header_index"]: p for p in pages.panels(table, year, pages.RULES)}
    source = {"version_id": "v1", "source_url": "https://example.invalid/report.pdf"}
    return [
        {"cell": c, "panel": panels[c["header_index"]], "source": source}
        for c in table["cells"]
        if panels[c["header_index"]]["statement_type"]
    ]


def test_policies_extend_v012_without_changing_it():
    assert v13.load_policy(ROOT) == v13.RULES and pages.load_policy(ROOT) == pages.RULES
    assert {k: v for k, v in v13.RULES.items() if k in v12.RULES} == {
        **v12.RULES,
        "protocol": "statement_line_cells_v0.13",
    }
    table = lines.balance().bind()
    with pytest.raises(ValueError, match="v0.13"):
        pages.panels(table, "2024", pages.RULES)


def test_activity_word_below_header_is_not_the_currency_dong():
    rows = [
        ("", "LƯU CHUYỂN TIỀN TỪ HOẠT ĐỘNG KINH DOANH"),
        ("01", "Lợi nhuận trước thuế", "10.000", "9.000"),
        ("02", "Khấu hao tài sản cố định", "1.000", "900"),
        ("20", "Lưu chuyển tiền thuần từ hoạt động kinh doanh", "8.000", "7.000"),
    ]
    page = lines.statement("BÁO CÁO LƯU CHUYỂN TIỀN TỆ HỢP NHẤT", rows, columns=("2024", "2023"))
    for w in page.words:
        if w["top"] == 120:
            w["top"], w["bottom"] = 104, 114
    old, new = bind(page, v12), bind(page)
    assert old["header_diagnostics"][0]["stop_reason"] == "missing_or_ambiguous_currency_unit"
    assert "stop_reason" not in new["header_diagnostics"][0]
    assert new["header_diagnostics"][0]["unit_values"] == ["VND"]
    assert len(new["cells"]) == 6


def relative(
    columns=("Số cuối năm", "Số đầu năm"), date="Tại ngày 31 tháng 12 năm 2022", spread=False
):
    page = lines.Page(width=1200 if spread else 600)
    for x in [0, 640] if spread else [0]:
        page.text(30, 100 + x, "BẢNG CÂN ĐỐI KẾ TOÁN HỢP NHẤT")
        page.text(42, 130 + x, "Ban hành theo Thông tư số 202/2014/TT-BTC")
        page.text(52, 130 + x, "ngày 22 tháng 12 năm 2014 của Bộ Tài chính")
        if date and (x == 0 or not spread):
            page.text(62, 100 + x, date)
        page.text(80, 40 + x, "Mã số")
        page.text(80, 110 + x, "TÀI SẢN")
        for left, column in zip((290, 390), columns):
            page.text(80, left + x, column)
            page.text(92, left + x + lines.CHAR * len(column) // 2 - 6, "VND")
        for i, (code, label, a, b) in enumerate(lines.BALANCE):
            y = 120 + 20 * i
            page.text(y, 45 + x, code)
            page.text(y, 110 + x, label)
            page.right(y, 350 + x, a)
            page.right(y, 450 + x, b)
    return page


@pytest.mark.parametrize(
    ("columns", "date", "years", "kinds"),
    [
        (
            ("Số cuối năm", "Số đầu năm"),
            "Tại ngày 31 tháng 12 năm 2022",
            ["2022", None],
            ["anchored_current", "anchored_opening"],
        ),
        (
            ("Năm nay", "Năm trước"),
            "Cho năm kết thúc ngày 31 tháng 12 năm 2022",
            ["2022", "2021"],
            ["anchored_current", "anchored_prior"],
        ),
        (
            ("Số cuối năm", "Số đầu năm"),
            "Tại ngày 30 tháng 6 năm 2022",
            [None, None],
            ["relative_unanchored"] * 2,
        ),
        (("Số cuối năm", "Số đầu năm"), None, [None, None], ["relative_unanchored"] * 2),
    ],
)
def test_relative_headers_take_one_cued_fiscal_year_end_date_only(columns, date, years, kinds):
    table = bind(relative(columns, date))
    header = table["header_diagnostics"][0]
    assert header["relative_period_header"] is True
    assert [c["year"] for c in header["period_columns"]] == years
    assert [c["kind"] for c in header["period_columns"]] == kinds
    if years[0] is None:
        assert all(
            "period_column_not_fiscal_year_end" in c["review_reasons"] for c in table["cells"]
        )
    else:
        assert header["period_anchor"]["date"] == "2022-12-31"
        assert "2014" not in header["period_anchor"]["source"]["text"]


def test_relative_anchor_can_come_only_from_one_same_page_panel():
    table = bind(relative(spread=True))
    headers = sorted(table["header_diagnostics"], key=lambda h: h["panel_x"][0])
    assert [h["period_anchor_basis"] for h in headers] == [
        "own_panel_rows_above_header",
        "same_page_panel",
    ]
    assert {c["year"] for c in table["cells"]} == {"2022", None}
    result = resolver.resolve_checked(
        "Nguồn nêu thông tin nào về tài sản và nghĩa vụ nợ?",
        "2022",
        items(table, "2022"),
        concepts.load_policy(ROOT),
    )
    assert result["status"] == "resolved_needs_review"
    assert [a["candidate"]["value"] for a in result["aspects"]] == ["100.000", "45.000"]


def test_vertically_centred_subtotal_label_joins_only_close_lines():
    page = lines.statement(
        "BÁO CÁO KẾT QUẢ HOẠT ĐỘNG KINH DOANH HỢP NHẤT",
        [
            ("01", "Doanh thu bán hàng và cung cấp dịch vụ", "10.000", "9.000"),
            ("02", "Các khoản giảm trừ doanh thu", "1.000", "500"),
            ("11", "Giá vốn hàng bán", "4.000", "3.000"),
        ],
        columns=("2024", "2023"),
        title="CHỈ TIÊU",
    )
    page.text(174, 110, "Doanh thu thuần về bán hàng và cung cấp dịch vụ")
    page.text(180, 45, "10")
    page.right(180, 350, "9.000")
    page.right(180, 450, "8.500")
    page.text(186, 110, "(10 = 01 - 02)")
    table = bind(page)
    net = next(
        c
        for c in table["cells"]
        if c["fields"]["line_code"]["text"] == "10" and c["year"] == "2024"
    )
    assert (
        net["fields"]["label"]["text"]
        == "Doanh thu thuần về bán hàng và cung cấp dịch vụ (10 = 01 - 02)"
    )
    assert net["label_notes"] == ["label_lines_offset_from_value_line"]
    assert "wrapped_label_requires_review" in net["review_reasons"]
    assert not any(c["fields"]["line_code"]["text"] == "10" for c in bind(page, v12)["cells"])
    question = "Nguồn công bố chỉ tiêu doanh thu hoặc thu nhập nào cho năm 2024?"
    result = resolver.resolve_checked(question, "2024", items(table), concepts.load_policy(ROOT))
    assert result["aspects"][0]["candidate"]["value"] == "9.000"
    assert result["aspects"][0]["identity_support"] == ["income_net_revenue"]


def test_standard_pages_keep_v012_values_and_periods():
    page = lines.balance(columns=("31/12/2024", "1/1/2024"))
    old, new = lines.balance(columns=("31/12/2024", "1/1/2024")).bind(), bind(page)
    key = lambda t: sorted(  # noqa: E731
        (c["fields"]["label"]["text"], c["fields"]["value"]["text"], c["year"], c["review_reasons"])
        for c in t["cells"]
    )
    assert key(old) == key(new) and v13.rebind(new)
    assert all(c["extractor"] == v13.EXTRACTOR for c in new["cells"])


def cash_flow(extra=None, ending="12.000", formula="(70 = 50 + 60 + 61)"):
    rows = [
        ("20", "Lưu chuyển tiền thuần từ hoạt động kinh doanh", "8.000", "7.000"),
        ("30", "Lưu chuyển tiền thuần từ hoạt động đầu tư", "(3.000)", "(2.000)"),
        ("40", "Lưu chuyển tiền thuần từ hoạt động tài chính", "(1.000)", "(1.000)"),
        ("50", "Lưu chuyển tiền thuần trong năm", "4.000", "4.000"),
        ("60", "Tiền và tương đương tiền đầu năm", "7.000", "3.000"),
        ("61", "Ảnh hưởng của thay đổi tỷ giá hối đoái quy đổi ngoại tệ", "500", "0"),
        *([extra] if extra else []),
        ("70", f"Tiền và tương đương tiền cuối năm {formula}", ending, "7.000"),
    ]
    page = lines.statement("BÁO CÁO LƯU CHUYỂN TIỀN TỆ HỢP NHẤT", rows, columns=("2024", "2023"))
    return items(bind(page))


@pytest.mark.parametrize(
    ("extra", "ending", "formula", "status", "basis"),
    [
        (None, "11.500", "(70 = 50 + 60 + 61)", "passed", "printed_formula_matches_template"),
        (None, "12.000", "(70 = 50 + 60 + 61)", "failed", "printed_formula_matches_template"),
        (
            ("62", "Tiền tăng do hợp nhất công ty con", "500", "0"),
            "12.000",
            "(70 = 50 + 60 + 61 + 62)",
            "passed",
            "printed_formula_extends_template",
        ),
        (
            ("62", "Tiền tăng do hợp nhất công ty con", "500", "0"),
            "12.000",
            "(70 = 50 + 62)",
            "failed",
            "catalog_template",
        ),
        (None, "11.500", "", "passed", "catalog_template"),
    ],
)
def test_printed_formula_is_used_only_when_it_extends_the_template(
    extra, ending, formula, status, basis, monkeypatch
):
    monkeypatch.setattr(lines, "CHAR", 3)

    checks = {
        c["identity"]: c
        for c in v02.identity_checks(
            cash_flow(extra, ending, formula), "2024", concepts.load_policy(ROOT)
        )
    }
    check = checks["cash_flow_ending_cash"]
    assert (check["status"], check["basis"]) == (status, basis)
    assert checks["cash_flow_net_change"]["status"] == "passed"
    question = "Nguồn có thông tin gì về tiền và dòng tiền hoạt động?"
    aspects = v02.resolve_checked(
        question, "2024", cash_flow(extra, ending, formula), concepts.load_policy(ROOT)
    )["aspects"]
    assert aspects[1]["status"] == ("blocked" if status == "failed" else "resolved")


def test_note_reference_cluster_is_not_a_label():
    page = lines.statement(
        "BÁO CÁO LƯU CHUYỂN TIỀN TỆ HỢP NHẤT",
        [
            ("20", "Lưu chuyển tiền thuần từ hoạt động kinh doanh", "8.000", "7.000"),
            ("50", "Lưu chuyển tiền thuần trong năm", "4.000", "4.000"),
            ("60", "Tiền và tương đương tiền đầu năm", "7.000", "3.000"),
        ],
        columns=("2024", "2023"),
    )
    page.text(174, 110, "Tiền và tương đương tiền")
    page.text(180, 45, "70")
    page.text(180, 220, "V.1")
    page.right(180, 350, "11.000")
    page.right(180, 450, "7.000")
    page.text(186, 110, "cuối năm (70 = 50 + 60)")
    cell = next(
        c
        for c in bind(page)["cells"]
        if c["fields"]["line_code"]["text"] == "70" and c["year"] == "2024"
    )
    assert cell["fields"]["label"]["text"] == "Tiền và tương đương tiền cuối năm (70 = 50 + 60)"
    assert not any(
        c["fields"]["label"]["text"] == "V.1" for c in bind(page)["cells"]
    ) and v13.note_reference([{"text": "IV.2(a)"}])
