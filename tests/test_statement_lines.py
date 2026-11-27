"""Statement-line parsing, page identity and concept resolution on synthetic geometry."""

import copy
import io
import json
from pathlib import Path

import pytest
from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

from pit_haf.data import financial_concepts as concepts
from pit_haf.data import pdf_tables as legacy
from pit_haf.data import pdf_tables_v10 as v10
from pit_haf.data import pdf_tables_v12 as parser
from pit_haf.data import statement_pages as pages
from pit_haf.llm.ollama import sha256
from pit_haf.verification import metric_resolution as resolver

ROOT = Path(__file__).resolve().parents[1]
HASH = "b" * 64
CHAR = 4


class Page:
    """Synthetic word boxes: one entry per word, fixed glyph width, 10-point rows."""

    def __init__(self, width=600, height=800):
        self.words, self.width, self.height = [], width, height

    def text(self, top, x0, text):
        x = x0
        for token in text.split():
            self.words.append(
                {
                    "id": len(self.words),
                    "text": token,
                    "x0": x,
                    "x1": x + CHAR * len(token),
                    "top": top,
                    "bottom": top + 10,
                }
            )
            x += CHAR * (len(token) + 1)

    def right(self, top, x1, text):
        self.words.append(
            {
                "id": len(self.words),
                "text": text,
                "x0": x1 - CHAR * len(text),
                "x1": x1,
                "top": top,
                "bottom": top + 10,
            }
        )

    def bind(self, number=1):
        words = sorted(self.words, key=lambda w: (w["top"], w["x0"]))
        for i, w in enumerate(words):
            w["id"] = i
        return parser.bind_words(
            words, width=self.width, height=self.height, content_hash=HASH, page_number=number
        )


def statement(
    caption,
    rows,
    *,
    columns=("31/12/2024", "31/12/2023"),
    title="TÀI SẢN",
    codes=True,
    x=0,
    top=40,
    page=None,
):
    """A statement panel; rows are (code, label, value_1, value_2) or ('', label) headings."""
    p = page or Page()
    if caption:
        p.text(top, (40 if codes else 110) + x, caption)
    y = top + 40
    if codes:
        p.text(y, 40 + x, "Mã số")
    p.text(y, 110 + x, title)
    p.text(y, 200 + x, "Thuyết minh")
    for left, column in zip((290, 390), columns):
        p.text(y, left + x, column)
        p.text(y + 12, left + x + CHAR * len(column) // 2 - 9, "VND")
    y += 40
    for row in rows:
        code, label, *values = row
        if code not in {"", "^"} and codes:
            p.text(y, 45 + x, code)
        p.text(y, 110 + x, label)
        for value, edge in zip(values, (350, 450)):
            p.right(y, edge + x, value)
        y += 12 if code == "^" else 20
    return p


BALANCE = [
    ("100", "TÀI SẢN NGẮN HẠN", "60.000", "50.000"),
    ("200", "TÀI SẢN DÀI HẠN", "40.000", "35.000"),
    ("270", "TỔNG TÀI SẢN (270 = 100 + 200)", "100.000", "85.000"),
    ("300", "NỢ PHẢI TRẢ (300 = 310 + 330)", "45.000", "40.000"),
    ("400", "VỐN CHỦ SỞ HỮU", "55.000", "45.000"),
    ("440", "TỔNG CỘNG NGUỒN VỐN", "100.000", "85.000"),
]


def balance(rows=BALANCE, **kw):
    return statement("BẢNG CÂN ĐỐI KẾ TOÁN HỢP NHẤT", rows, **kw)


def items(table, year="2024", source=None):
    panels = {p["header_index"]: p for p in pages.panels(table, year, pages.RULES)}
    source = source or {"version_id": "v1", "source_url": "https://example.invalid/report.pdf"}
    return [
        {"cell": c, "panel": panels[c["header_index"]], "source": source}
        for c in table["cells"]
        if panels[c["header_index"]]["statement_type"]
    ]


def test_registered_policy_files_match_code_rules():
    assert parser.load_policy(ROOT) == parser.RULES
    assert pages.load_policy(ROOT) == pages.RULES
    policy = concepts.load_policy(ROOT)
    assert policy["verified_facts_created"] is False
    assert not any(
        term in json.dumps(policy, ensure_ascii=False).lower()
        for term in ["fpt", "hpg", "vcb", "dev01", "62.848", "71.999"]
    )


def test_column_titles_dates_and_line_codes_are_bound_without_changing_v10():
    p = balance(columns=("31/12/2024", "1/1/2024"))
    table = p.bind()
    assert (
        v10.bind_words(table["words"], width=600, height=800, content_hash=HASH, page_number=1)[
            "cells"
        ]
        == []
    )
    header = table["header_diagnostics"][0]
    assert [c["kind"] for c in header["period_columns"]] == ["fiscal_year_end_date", "other_date"]
    assert header["line_code_column"]["text"] == "Mã số"
    total = [
        c
        for c in table["cells"]
        if c["fields"]["line_code"] and c["fields"]["line_code"]["text"] == "270"
    ]
    assert [c["year"] for c in total] == ["2024", None]
    assert total[0]["fields"]["label"]["text"] == "TỔNG TÀI SẢN (270 = 100 + 200)"
    assert "period_column_not_fiscal_year_end" in total[1]["review_reasons"]
    assert all(
        c["extractor"] == parser.EXTRACTOR and not c["human_reviewed"] for c in table["cells"]
    )
    assert parser.rebind(table)
    forged = copy.deepcopy(table)
    forged["cells"][0]["fields"]["value"]["text"] = "999"
    assert not parser.rebind(forged)


def test_line_above_a_value_row_is_only_a_prefix_candidate():
    rows = [
        ("01", "Lợi nhuận trước thuế", "10.000", "9.000"),
        ("02", "Khấu hao tài sản cố định", "1.000", "900"),
        ("^", "LƯU CHUYỂN TIỀN THUẦN TỪ HOẠT ĐỘNG"),
        ("20", "KINH DOANH", "8.000", "7.000"),
        ("^", "LƯU CHUYỂN TIỀN THUẦN TRONG NĂM"),
        ("50", "(50 = 20 + 30 + 40)", "1.000", "2.000"),
    ]
    table = statement("BÁO CÁO LƯU CHUYỂN TIỀN TỆ HỢP NHẤT", rows, columns=("2024", "2023")).bind()
    by_code = {c["fields"]["line_code"]["text"]: c for c in table["cells"] if c["year"] == "2024"}
    flow = by_code["20"]["fields"]
    assert flow["label"]["text"] == "KINH DOANH"
    assert [p["text"] for p in flow["label_prefix_lines"]] == ["LƯU CHUYỂN TIỀN THUẦN TỪ HOẠT ĐỘNG"]
    assert "wrapped_label_requires_review" not in by_code["20"]["review_reasons"]
    assert by_code["50"]["label_notes"] == ["formula_only_label_line"]
    assert by_code["01"]["fields"]["label_prefix_lines"] == []


def test_sign_direction_slash_is_not_a_ratio_but_a_unit_slash_is():
    rows = [
        ("20", "Lưu chuyển tiền thuần từ/(cho) hoạt động kinh doanh", "8.000", "7.000"),
        ("30", "Lưu chuyển tiền thuần dùng vào hoạt động đầu tư", "(3.000)", "(2.000)"),
        ("70", "Lãi cơ bản (VND/cổ phiếu)", "5.000", "4.000"),
    ]
    table = statement("BÁO CÁO LƯU CHUYỂN TIỀN TỆ HỢP NHẤT", rows, columns=("2024", "2023")).bind()
    cells = {c["fields"]["line_code"]["text"]: c for c in table["cells"] if c["year"] == "2024"}
    assert cells["20"]["review_reasons"] == [] and cells["20"]["label_notes"] == [
        "sign_direction_notation"
    ]
    assert "row_specific_unit_or_ratio_requires_review" in cells["70"]["review_reasons"]


def spread(index_between=False):
    """Two printed pages on one PDF page; the right header shares the left caption row."""
    p = Page(width=1200)
    p.text(40, 110, "BÁO CÁO TÌNH HÌNH TÀI CHÍNH HỢP NHẤT")
    statement(
        None,
        [
            ("", "Tiền mặt", "10.000", "9.000"),
            ("", "Cho vay khách hàng", "50.000", "45.000"),
            ("", "Lưu chuyển trước thay đổi về tài", "1.000", "2.000"),
        ],
        title="Chỉ tiêu",
        codes=False,
        top=80,
        page=p,
    )
    p.text(212, 110, "sản và nợ hoạt động")
    statement(
        None,
        [
            ("", "Tài sản Có khác", "40.000", "36.000"),
            ("", "TỔNG TÀI SẢN CÓ", "100.000", "90.000"),
            ("", "TỔNG NỢ PHẢI TRẢ", "60.000", "55.000"),
            ("", "TỔNG NỢ PHẢI TRẢ VÀ VỐN CHỦ SỞ HỮU", "100.000", "90.000"),
        ],
        title="Chỉ tiêu",
        codes=False,
        x=640,
        top=0,
        page=p,
    )
    if index_between:
        p.text(206, 645, "III")
    return p


def test_spread_right_panel_header_and_continuation_inherit_left_caption_only_on_same_page():
    table = spread(index_between=True).bind()
    assert len(table["header_diagnostics"]) == 2
    found = pages.panels(table, "2024", pages.RULES)
    bases = sorted((p["basis"], p["statement_type"], p["statement_scope"]) for p in found)
    assert bases == [
        ("own_panel_caption", "balance_sheet", "consolidated"),
        ("same_page_spread_continuation", "balance_sheet", "consolidated"),
    ]
    wrapped = next(
        c for c in table["cells"] if c["fields"]["label"]["text"].startswith("Lưu chuyển")
    )
    assert wrapped["fields"]["label"]["text"].endswith("về tài sản và nợ hoạt động")
    lonely = Page(width=1200)
    statement(None, BALANCE[:3], title="Chỉ tiêu", codes=False, x=640, page=lonely)
    alone = pages.panels(lonely.bind(), "2024", pages.RULES)
    assert alone[0]["statement_type"] is None and alone[0]["reason"] == "no_own_panel_caption"


def synthetic_pdf():
    writer = PdfWriter()
    page = writer.add_blank_page(width=600, height=800)
    font = DictionaryObject(
        {
            NameObject("/Type"): NameObject("/Font"),
            NameObject("/Subtype"): NameObject("/Type1"),
            NameObject("/BaseFont"): NameObject("/Helvetica"),
        }
    )
    page[NameObject("/Resources")] = DictionaryObject(
        {NameObject("/Font"): DictionaryObject({NameObject("/F1"): font})}
    )
    parts = [
        (40, 760, "BANG CAN DOI KE TOAN HOP NHAT"),
        (40, 720, "Ma so"),
        (110, 720, "TAI SAN"),
        (290, 720, "2024"),
        (390, 720, "2023"),
        (290, 706, "VND"),
        (390, 706, "VND"),
    ]
    for i, (code, label) in enumerate(
        [("100", "Tai san ngan han"), ("200", "Tai san dai han"), ("270", "TONG CONG TAI SAN")]
    ):
        parts += [
            (45, 680 - 20 * i, code),
            (110, 680 - 20 * i, label),
            (300, 680 - 20 * i, "1.000"),
            (400, 680 - 20 * i, "900"),
        ]
    stream = DecodedStreamObject()
    stream.set_data(
        "\n".join(f"BT /F1 10 Tf 1 0 0 1 {x} {y} Tm ({t}) Tj ET" for x, y, t in parts).encode()
    )
    page[NameObject("/Contents")] = writer._add_object(stream)
    out = io.BytesIO()
    writer.write(out)
    return out.getvalue()


def test_shared_pdf_handle_uses_the_registered_v04_word_extraction():
    raw = synthetic_pdf()
    digest = sha256(raw)
    with parser.Document(raw, digest) as document:
        table = document.table(1)
    assert table["words"] == legacy.extract_page(raw, digest, 1)["words"]
    assert table == parser.extract_page(raw, digest, 1)
    with pytest.raises(ValueError, match="checksum"):
        parser.Document(raw + b"x", digest)
    with parser.Document(raw, digest) as document, pytest.raises(ValueError, match="page"):
        document.table(2)


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("TỔNG TÀI SẢN (270 = 100 + 200)", "tong tai san"),
        ("{30 = 20 + (21 - 22) - (25 + 26)}", ""),
        (
            "Tiền và các khoản tương đương tiền tại thời điểm cuối năm (Thuyết minh 35)",
            "tien va cac khoan tuong duong tien tai thoi diem cuoi nam",
        ),
        ("C. NỢ PHẢI TRẢ", "no phai tra"),
        ("Tiền gửi tại Ngân hàng Nhà nước (“NHNN”)", "tien gui tai ngan hang nha nuoc nhnn"),
    ],
)
def test_concept_labels_drop_only_formulas_notes_and_indexes(text, expected):
    assert concepts.concept_label(text) == expected


@pytest.mark.parametrize(
    ("question", "aspects", "reason"),
    [
        ("Kết quả lợi nhuận năm 2024 được nguồn mô tả như thế nào?", ["profit"], None),
        ("Nguồn công bố chỉ tiêu doanh thu hoặc thu nhập nào cho năm 2024?", ["revenue"], None),
        (
            "Nguồn nêu thông tin nào về tài sản và nghĩa vụ nợ?",
            ["total_assets", "total_liabilities"],
            None,
        ),
        (
            "Nguồn có thông tin gì về tiền và dòng tiền hoạt động?",
            ["operating_cash_flow", "cash_balance"],
            None,
        ),
        ("Dòng tiền hoạt động năm 2024 là bao nhiêu?", ["operating_cash_flow"], None),
        ("Nguồn nêu mức tăng trưởng và kỳ so sánh nào?", [], "outside_cell_resolution_scope"),
        ("Nguồn nêu rủi ro hoặc khó khăn cụ thể nào?", [], "outside_cell_resolution_scope"),
        ("Ban lãnh đạo gồm những ai?", [], "no_supported_metric_phrase"),
    ],
)
def test_question_aspects_use_generic_phrases(question, aspects, reason):
    found, why = concepts.question_aspects(question, concepts.load_policy(ROOT))
    assert [a["aspect"] for a in found] == aspects and why == reason


def test_amount_parsing_keeps_literal_signs_and_rejects_ambiguous_formats():
    assert concepts.parse_amount("(2.197.766.125.834)") == -2197766125834
    assert concepts.parse_amount("1,234,567") == 1234567
    assert concepts.parse_amount("-") is None and concepts.parse_amount("1.234,5") is None


QUESTION = "Nguồn nêu thông tin nào về tài sản và nghĩa vụ nợ?\nPhạm vi tài liệu: báo cáo năm 2024."


def test_resolution_uses_code_alias_identities_and_is_order_invariant():
    policy = concepts.load_policy(ROOT)
    found = items(balance().bind())
    result = resolver.resolve_checked(QUESTION, "2024", found, policy)
    assert result["status"] == "resolved_needs_review" and result["order_permutations_checked"] == 3
    values = {a["aspect"]: a["candidate"]["value"] for a in result["aspects"]}
    assert values == {"total_assets": "100.000", "total_liabilities": "45.000"}
    assert {c["identity"]: c["status"] for c in result["identity_checks"]} == {
        "balance_sheet_assets_equal_resources": "passed",
        "balance_sheet_resources_split": "passed",
    }
    earlier = resolver.resolve_checked(
        QUESTION.replace("2024.", "2023."), "2023", items(balance().bind(), "2023"), policy
    )
    assert {a["candidate"]["value"] for a in earlier["aspects"]} == {"85.000", "40.000"}
    candidate = result["aspects"][0]["candidate"]
    assert candidate["needs_independent_source_review"] and not candidate["human_reviewed"]
    assert candidate["line_code"] == "270" and candidate["match_basis"] == "line_code_and_label"


@pytest.mark.parametrize(
    ("change", "aspect_status", "reason"),
    [
        ("identity", "blocked", "accounting_identity_failed:balance_sheet_assets_equal_resources"),
        ("wrong_code", "missing", None),
        ("formula_conflict", "blocked", "blocked_candidates_only"),
        ("dash", "blocked", "blocked_candidates_only"),
    ],
)
def test_failed_identity_wrong_code_and_blocking_reasons_never_resolve(
    change, aspect_status, reason
):
    rows = [list(r) for r in BALANCE]
    if change == "identity":
        rows[5][2] = "99.000"
    elif change == "wrong_code":
        rows[2][0], rows[2][1] = "250", "TỔNG TÀI SẢN"
    elif change == "formula_conflict":
        rows[2][0] = "260"
    else:
        rows[2][2] = "-"
    result = resolver.resolve_checked(
        QUESTION, "2024", items(balance(rows).bind()), concepts.load_policy(ROOT)
    )
    assets = result["aspects"][0]
    assert assets["status"] == aspect_status and assets["candidate"] is None
    assert reason is None or reason in assets["reasons"]


def test_conflicting_equal_concepts_and_uncoded_label_only_resolution():
    policy = concepts.load_policy(ROOT)
    rows = [*BALANCE, ("270", "TỔNG TÀI SẢN", "101.000", "85.000")]
    blocked = resolver.resolve_checked(QUESTION, "2024", items(balance(rows).bind()), policy)
    assert blocked["aspects"][0]["status"] == "blocked"
    assert blocked["aspects"][0]["reasons"] == ["conflicting_values"]
    bank = [
        ("", "TỔNG TÀI SẢN CÓ", "100.000", "90.000"),
        ("", "TỔNG NỢ PHẢI TRẢ", "60.000", "55.000"),
        ("", "TỔNG VỐN CHỦ SỞ HỮU", "40.000", "35.000"),
        ("", "TỔNG NỢ PHẢI TRẢ VÀ VỐN CHỦ SỞ HỮU", "100.000", "90.000"),
    ]
    plain = resolver.resolve_checked(
        QUESTION,
        "2024",
        items(
            statement(
                "BÁO CÁO TÌNH HÌNH TÀI CHÍNH HỢP NHẤT", bank, title="Chỉ tiêu", codes=False
            ).bind()
        ),
        policy,
    )
    assert plain["status"] == "resolved_needs_review"
    assert {a["candidate"]["match_basis"] for a in plain["aspects"]} == {"label_only"}


def test_prefix_reconstruction_needs_the_line_code_to_agree():
    policy = concepts.load_policy(ROOT)
    flows = [
        ("01", "Lợi nhuận trước thuế", "10.000", "9.000"),
        ("^", "LƯU CHUYỂN TIỀN THUẦN TỪ HOẠT ĐỘNG"),
        ("20", "KINH DOANH", "8.000", "7.000"),
        ("^", "TIỀN VÀ TƯƠNG ĐƯƠNG TIỀN"),
        ("70", "CUỐI NĂM (70 = 50 + 60 + 61)", "12.000", "4.000"),
    ]
    question = (
        "Nguồn có thông tin gì về tiền và dòng tiền hoạt động? Phạm vi tài liệu: báo cáo năm 2024."
    )
    table = statement("BÁO CÁO LƯU CHUYỂN TIỀN TỆ HỢP NHẤT", flows, columns=("2024", "2023")).bind()
    result = resolver.resolve_checked(question, "2024", items(table), policy)
    assert [a["candidate"]["match_basis"] for a in result["aspects"]] == [
        "line_code_and_reconstructed_label"
    ] * 2
    assert (
        result["aspects"][0]["candidate"]["label"]
        == "LƯU CHUYỂN TIỀN THUẦN TỪ HOẠT ĐỘNG KINH DOANH"
    )
    flows[2] = ("21", "KINH DOANH", "8.000", "7.000")
    moved = statement("BÁO CÁO LƯU CHUYỂN TIỀN TỆ HỢP NHẤT", flows, columns=("2024", "2023")).bind()
    assert (
        resolver.resolve_checked(question, "2024", items(moved), policy)["aspects"][0]["status"]
        == "missing"
    )


class Source:
    def __init__(self, tables, texts):
        self.tables, self.texts, self.opened = tables, texts, []

    def page_count(self):
        return len(self.texts)

    def text(self, n):
        return self.texts[n - 1]

    def table(self, n):
        self.opened.append(n)
        return copy.deepcopy(self.tables[n])


def document():
    income = statement(
        "BÁO CÁO KẾT QUẢ HOẠT ĐỘNG KINH DOANH HỢP NHẤT",
        [
            ("01", "Doanh thu bán hàng và cung cấp dịch vụ", "10.000", "9.000"),
            ("02", "Các khoản giảm trừ doanh thu", "1.000", "500"),
            ("10", "Doanh thu thuần về bán hàng và cung cấp dịch vụ", "9.000", "8.500"),
        ],
        columns=("2024", "2023"),
        title="CHỈ TIÊU",
    )
    flows = statement(
        "BÁO CÁO LƯU CHUYỂN TIỀN TỆ HỢP NHẤT",
        [
            ("20", "Lưu chuyển tiền thuần từ hoạt động kinh doanh", "5.000", "4.000"),
            ("30", "Lưu chuyển tiền thuần từ hoạt động đầu tư", "(1.000)", "(900)"),
            ("40", "Lưu chuyển tiền thuần từ hoạt động tài chính", "(1.000)", "(1.100)"),
        ],
        columns=("2024", "2023"),
        title="CHỈ TIÊU",
    )
    notes = statement("THUYẾT MINH BÁO CÁO TÀI CHÍNH HỢP NHẤT", BALANCE[:3])
    tables = {n: t.bind(n) for n, t in [(2, balance()), (3, income), (4, flows), (6, notes)]}
    tables[1] = Page().bind(1)
    texts = [
        "Mục lục bảng cân đối kế toán hợp nhất 2024",
        "BẢNG CÂN ĐỐI KẾ TOÁN HỢP NHẤT 2024",
        "BÁO CÁO KẾT QUẢ HOẠT ĐỘNG KINH DOANH HỢP NHẤT 2024",
        "BÁO CÁO LƯU CHUYỂN TIỀN TỆ HỢP NHẤT 2024",
        "Trang ảnh, không có lớp chữ",
        "THUYẾT MINH bảng cân đối kế toán hợp nhất 2024",
    ]
    return Source(tables, texts)


def test_statement_map_keeps_the_first_complete_contiguous_block_and_stops():
    source = document()
    summary, tables = pages.statement_map(source, "2024", pages.RULES)
    assert summary["text_candidates"] == [1, 2, 3, 4, 6]
    assert summary["selected_block"] == {
        "pages": [2, 3, 4],
        "types": ["balance_sheet", "cash_flow", "income_statement"],
    }
    assert summary["stop_reason"] == "complete_block_closed" and source.opened == [1, 2, 3, 4]
    assert sorted(tables) == [2, 3, 4]
    assert pages.admitted_pages(summary, ["balance_sheet"]) == [2]
    assert pages.admitted_pages(summary, ["cash_flow", "income_statement"]) == [3, 4]
    source.texts[3] = "Không có tiêu đề"
    partial, _ = pages.statement_map(source, "2024", pages.RULES)
    assert (
        partial["selected_block"] is None
        and partial["reason"] == "no_complete_consolidated_statement_set"
    )
    assert pages.admitted_pages(partial, ["balance_sheet"]) == []


def test_statement_scan_budgets_fail_closed():
    source = document()
    with pytest.raises(ValueError, match="budget"):
        pages.statement_map(source, "2024", {**pages.RULES, "max_document_pages": 3})
    summary, _ = pages.statement_map(
        source, "2024", {**pages.RULES, "max_geometry_pages_per_document": 2}
    )
    assert (
        summary["stop_reason"] == "geometry_page_budget_exhausted"
        and summary["selected_block"] is None
    )
    with pytest.raises(ValueError, match="admission"):
        pages.admitted_pages(
            pages.statement_map(document(), "2024", pages.RULES)[0],
            ["balance_sheet"],
            {**pages.RULES, "max_statement_pages_per_type": 0},
        )
