"""Statement-line cells: panel-local headers, dated columns, line codes and wrapped labels.

Earlier parsers stay byte-replayable. v0.12 adds, as separately versioned evidence:

* year headers detected per horizontal segment of a row, so a caption printed on the
  same line as a neighbouring panel header no longer hides that header;
* balance-sheet column titles (``Tài sản``/``Nguồn vốn``) accepted as header words;
* dated columns: ``31/12/2024`` is a fiscal year-end balance, ``1/1/2024`` is not
  reported as "year 2024" (its cells carry ``year=None``);
* the statement ``Mã số`` column bound per row as ``line_code`` when present;
* side-by-side panels bounded by vertical overlap, and continuation lines scanned
  inside the panel instead of across interleaved page rows;
* label lines directly above a value row recorded only as *candidates*
  (``label_prefix_lines``); a downstream resolver may use them only when an
  independent generic contract (line code and full label alias) agrees;
* sign-direction slash notation such as ``từ/(cho)`` not treated as a ratio.

No OCR, model, rescaling or semantic verification happens here.
"""

import io
import json
import math
import re
from statistics import median

import pdfplumber

from pit_haf.data import pdf_tables as legacy
from pit_haf.data import pdf_tables_v05 as layout
from pit_haf.data import pdf_tables_v10 as previous
from pit_haf.data import pdf_tables_v11 as units
from pit_haf.data.financial_sections import normalized
from pit_haf.data.snapshots import canonical
from pit_haf.llm.ollama import sha256

EXTRACTOR = "pdf_word_cells_v0.12"
POLICY = "configs/table_cells_v0_12.json"
RULES = {
    "protocol": "statement_line_cells_v0.12",
    "status": "development_not_frozen",
    "unit_policy": "header_local_scaled_units_v0.11",
    "header_segment_gap_page_fraction": 0.2,
    "column_title_words": ["tai", "san", "nguon", "von", "no", "phai", "tra", "va", "chu", "huu"],
    "fiscal_year_end_day_month": [31, 12],
    "line_code_header": ["ma", "so"],
    "line_code_pattern": "^[0-9]{2,3}[a-z]?$",
    "line_code_header_band_font_heights": [1.5, 2.5],
    "line_code_tolerance_font_heights": 1,
    "max_following_lines": 2,
    "max_prefix_lines": 2,
    "continuation_gap_font_heights": 1.7,
    "continuation_indent_font_heights": 3,
    "sign_direction_word_pattern": (
        r"^\(?(từ|cho|lãi|lỗ|thu|chi|phí|tăng|giảm)\)?/\(?(từ|cho|lãi|lỗ|thu|chi|tăng|giảm|sử)\)?[,;:]?$"
    ),
    "prefix_lines_are_candidates_only": True,
    "allow_numeric_rescaling": False,
}
DATE = re.compile(r"(\d{1,2})[/.-](\d{1,2})[/.-]((?:19|20)\d{2})")
MAX_PAGE_WORDS = 12000
MAX_PDF_BYTES = 128 * 1024 * 1024


def load_policy(root):
    policy = json.loads((root / POLICY).read_bytes())
    if policy != RULES:
        raise ValueError("Unknown statement-line cell policy")
    return policy


def period_of(text, policy=RULES):
    """Literal column period; a non year-end date is never reported as that year."""
    match = DATE.fullmatch(text)
    if match is None:
        return {"kind": "fiscal_year", "year": legacy.YEAR.fullmatch(text)[1], "date": None}
    day, month, year = int(match[1]), int(match[2]), match[3]
    date = f"{year}-{month:02d}-{day:02d}"
    if [day, month] == policy["fiscal_year_end_day_month"]:
        return {"kind": "fiscal_year_end_date", "year": year, "date": date}
    return {"kind": "other_date", "year": None, "date": date}


def segments(row, gap):
    parts = [[]]
    for word in row:
        if parts[-1] and word["x0"] - parts[-1][-1]["x1"] > gap:
            parts.append([])
        parts[-1].append(word)
    return parts


def header_groups(rows, width, policy=RULES):
    allowed = previous.HEADER_WORDS | set(policy["column_title_words"])
    groups = []
    for row in rows:
        for segment in segments(row, width * policy["header_segment_gap_page_fraction"]):
            periods = [w for w in segment if legacy.YEAR.fullmatch(w["text"])]
            if not 2 <= len(periods) <= 12:
                continue
            # A footer date or prose row must not create a panel (v0.10 rule, per segment).
            if not all(
                legacy.YEAR.fullmatch(w["text"]) or normalized(w["text"]) in allowed
                for w in segment
            ):
                continue
            cutoff = 2.5 * median(b["x1"] - a["x1"] for a, b in zip(periods, periods[1:]))
            parts = [[]]
            for word in periods:
                if parts[-1] and word["x1"] - parts[-1][-1]["x1"] > cutoff:
                    parts.append([])
                parts[-1].append(word)
            for cols in parts:
                texts = [w["text"] for w in cols]
                if 2 <= len(cols) <= 8 and len(set(texts)) == len(texts):
                    groups.append(
                        {
                            "columns": cols,
                            "top": min(w["top"] for w in cols),
                            "bottom": max(w["bottom"] for w in cols),
                        }
                    )
    return groups


def overlaps(a, b):
    return a["top"] < b["bottom_limit"] and b["top"] < a["bottom_limit"]


def code_column(rows, h, font, policy=RULES):
    """A single ``Mã số`` header left of the period columns, within the header band."""
    above, below = policy["line_code_header_band_font_heights"]
    low, high = h["top"] - font * above, h["bottom"] + font * below
    first, second = policy["line_code_header"]
    hits = []
    for row in rows:
        part = [
            w
            for w in row
            if low <= w["top"] <= high
            and h["lower"] <= w["x0"]
            and w["x1"] <= h["columns"][0]["x0"]
        ]
        for a, b in zip(part, part[1:]):
            if (
                normalized(a["text"]) == first
                and normalized(b["text"]) == second
                and b["x0"] - a["x1"] < 2 * (a["bottom"] - a["top"])
            ):
                hits.append(legacy.locator([a, b]))
    return hits[0] if len(hits) == 1 else None


def code_token(row, column, font, policy=RULES):
    if column is None:
        return None, False
    margin = font * policy["line_code_tolerance_font_heights"]
    left, right = column["bbox"][0] - margin, column["bbox"][2] + margin
    hits = [
        w
        for w in row
        if re.fullmatch(policy["line_code_pattern"], w["text"])
        and left <= (w["x0"] + w["x1"]) / 2 <= right
    ]
    return (legacy.locator(hits) if len(hits) == 1 else None), len(hits) > 1


def sign_direction(text, policy=RULES):
    return re.fullmatch(policy["sign_direction_word_pattern"], text.lower()) is not None


FORMULA_LABEL = re.compile(r"[\(\{][0-9\s=+\-–−*/x.,()]*[\)\}]")


def row_label(row, lower, edge, width):
    """v0.5 label cluster; else a formula-only line such as ``(50 = 20 + 30 + 40)``."""
    label = layout.label_cluster(row, lower, edge, width)
    if label and any(c.isalpha() for w in label for c in w["text"]):
        return label, False
    words = [w for w in row if lower <= w["x0"] and w["x1"] < edge - 2]
    clusters = [[]]
    for w in words:
        limit = max((w["bottom"] - w["top"]) * 3, width * 0.025)
        if clusters[-1] and w["x0"] - clusters[-1][-1]["x1"] > limit:
            clusters.append([])
        clusters[-1].append(w)
    formulas = [
        c for c in clusters if c and FORMULA_LABEL.fullmatch(" ".join(w["text"] for w in c))
    ]
    return (formulas[0], True) if formulas else ([], False)


def validate_words(words, width, height):
    if not 0 < width < 10000 or not 0 < height < 10000 or len(words) > MAX_PAGE_WORDS:
        raise ValueError("PDF page geometry/word budget exceeded")
    for i, w in enumerate(words):
        if (
            w["id"] != i
            or not isinstance(w["text"], str)
            or not w["text"].strip()
            or any(not math.isfinite(w[k]) for k in ("x0", "x1", "top", "bottom"))
            or not (
                0 <= w["x0"] < w["x1"] <= width + 1 and 0 <= w["top"] < w["bottom"] <= height + 1
            )
        ):
            raise ValueError("Invalid/out-of-page word geometry")


def bind_words(words, *, width, height, content_hash, page_number, policy=RULES):
    if policy != RULES:
        raise ValueError("Unknown statement-line cell policy")
    validate_words(words, width, height)
    rows = legacy.word_rows(words)
    groups = header_groups(rows, width, policy)
    for h in groups:
        cols = h["columns"]
        h["tolerance"] = min(
            min(b["x1"] - a["x1"] for a, b in zip(cols, cols[1:])) * 0.25, width * 0.035
        )
        h["bottom_limit"] = min(
            (
                g["top"]
                for g in groups
                if g["top"] > h["bottom"] + 10
                and abs(g["columns"][0]["x1"] - cols[0]["x1"]) < h["tolerance"]
            ),
            default=height,
        )
    headers, skipped = [], []
    for h in groups:
        cols = h["columns"]
        # Side-by-side panels share vertical extent even when their header tops differ.
        preceding = [
            g["columns"][-1]["x1"]
            for g in groups
            if g is not h and overlaps(g, h) and g["columns"][-1]["x1"] < cols[0]["x0"]
        ]
        lower = max(preceding, default=-10) + 5
        anchored = layout.column_anchors(rows, h, width, h["bottom_limit"])
        if not anchored:
            continue
        starts = []
        for row in rows:
            if not h["bottom"] < row[0]["top"] < h["bottom_limit"]:
                continue
            values = layout.aligned(row, anchored, h["tolerance"])
            if not layout.complete(values, anchored):
                continue
            edge = min(v[0]["x0"] for v in values.values())
            label = layout.label_cluster(row, lower, edge, width)
            if label and any(c.isalpha() for w in label for c in w["text"]):
                starts.append(label[0]["x0"])
        if len(starts) < 3:
            continue
        h.update(columns=anchored, left=min(starts), lower=lower, aligned_rows=len(starts))
        headers.append(h)
    cells, diagnostics = [], []
    for index, h in enumerate(headers):
        cols, tolerance = h["columns"], h["tolerance"]
        right = min(
            (
                g["left"] - 10
                for g in headers
                if g is not h and overlaps(g, h) and g["left"] > cols[-1]["x1"]
            ),
            default=width,
        )
        context_left = max(h["lower"], h["left"] - max(40, width * 0.025))
        context = [
            [w for w in row if context_left <= w["x0"] < right]
            for row in rows
            if h["top"] - height * 0.20 <= row[0]["top"] <= h["bottom"] + 30
        ]
        context = [r for r in context if r]
        units_by_column, unit_diagnostic = units.resolve_units(context, h, context_left, right)
        unit_values = {u["value"] for u in units_by_column.values()}
        scopes = legacy.phrase_refs(context, {"hop nhat": "consolidated", "rieng le": "parent"})
        scope_values = {s["value"] for s in scopes}
        font = median(c["bottom"] - c["top"] for c in cols)
        code = code_column(rows, h, font, policy)
        panel_left = context_left
        if code is not None:
            panel_left = min(
                panel_left, code["bbox"][0] - font * policy["line_code_tolerance_font_heights"]
            )
        periods = {c["id"]: period_of(c["text"], policy) for c in cols}
        diagnostic = {
            "header_index": index,
            "year_word_ids": [c["id"] for c in cols],
            "aligned_rows": h["aligned_rows"],
            "unit_values": sorted(unit_values),
            "scope_values": sorted(scope_values),
            "label_region_left": h["left"],
            "numeric_column_right_edges": [c["anchor"] for c in cols],
            "panel_x": [panel_left, right],
            "panel_lower": h["lower"],
            "header_top": h["top"],
            "period_columns": [
                {"word_id": c["id"], "text": c["text"], **periods[c["id"]]} for c in cols
            ],
            "line_code_column": code,
        }
        diagnostic.update(unit_diagnostic)
        diagnostics.append(diagnostic)
        if len(unit_values) != 1 or any(c["id"] not in units_by_column for c in cols):
            diagnostic["stop_reason"] = "missing_or_ambiguous_currency_unit"
            continue
        scope = scopes[0] if len(scope_values) == 1 else None
        # Rows end at the last numeric column so a neighbour's index column cannot split a label.
        core_right = min(right, cols[-1]["anchor"] + tolerance + 1)
        panel_rows = legacy.word_rows(
            [w for w in words if panel_left <= w["x0"] and w["x1"] <= core_right]
        )
        gap = policy["continuation_gap_font_heights"]
        indent = policy["continuation_indent_font_heights"]
        consumed = set()
        for i, row in enumerate(panel_rows):
            if i in consumed or not h["bottom"] < row[0]["top"] < h["bottom_limit"]:
                continue
            local = [w for w in row if h["left"] - 10 <= w["x0"] < right]
            values = layout.aligned(local, cols, tolerance)
            if not layout.complete(values, cols):
                if values:
                    skipped.append(
                        {
                            "header_index": index,
                            "row_word_ids": [w["id"] for w in local],
                            "reason": "incomplete_or_duplicate_column_alignment",
                        }
                    )
                continue
            edge = min(v[0]["x0"] for v in values.values())
            label, formula_only = row_label(local, h["left"] - 10, edge, width)
            if not label:
                continue
            label_font = median(w["bottom"] - w["top"] for w in label)
            line_code, code_ambiguous = code_token(row, code, font, policy)
            parts, last_top = [label], max(w["top"] for w in row)
            for j in range(i + 1, min(i + 1 + policy["max_following_lines"], len(panel_rows))):
                following = [w for w in panel_rows[j] if h["left"] - 10 <= w["x0"] < edge - 2]
                if not following or not 0 < following[0]["top"] - last_top < label_font * gap:
                    break
                # Lowercase indented continuation only; headings/notes stay separate (v0.10).
                if (
                    not following[0]["text"][0].islower()
                    or abs(following[0]["x0"] - label[0]["x0"]) > indent * label_font
                    or layout.aligned(panel_rows[j], cols, tolerance)
                    or code_token(panel_rows[j], code, font, policy)[0]
                ):
                    break
                parts.append(following)
                consumed.add(j)
                last_top = max(w["top"] for w in following)
            prefix, first_top = [], min(w["top"] for w in label)
            for j in range(i - 1, max(i - 1 - policy["max_prefix_lines"], -1), -1):
                line = [w for w in panel_rows[j] if h["left"] - 10 <= w["x0"]]
                if (
                    j in consumed
                    or not line
                    or line[0]["top"] <= h["bottom"]
                    or any(w["x1"] >= edge - 2 for w in line)
                    or layout.aligned(panel_rows[j], cols, tolerance)
                    or code_token(panel_rows[j], code, font, policy)[0]
                    or not 0 < first_top - line[0]["top"] < label_font * gap
                    or abs(line[0]["x0"] - label[0]["x0"]) > indent * label_font
                    or not any(c.isalpha() for w in line for c in w["text"])
                ):
                    break
                prefix.insert(0, line)
                first_top = line[0]["top"]
            if prefix:
                prefix[0] = layout.strip_index(prefix[0]) or prefix[0]
            label_words = [w for part in parts for w in part]
            slashes = [w for w in label_words if "/" in w["text"]]
            directional = bool(slashes) and all(sign_direction(w["text"], policy) for w in slashes)
            for col in cols:
                value = values[col["id"]][0]
                period = periods[col["id"]]
                reasons = [] if scope else ["missing_or_ambiguous_statement_scope"]
                if len(parts) > 1:
                    reasons.append("wrapped_label_requires_review")
                if value["text"] == "-":
                    reasons.append("dash_is_not_zero")
                if slashes and not directional:
                    reasons.append("row_specific_unit_or_ratio_requires_review")
                if code_ambiguous:
                    reasons.append("ambiguous_line_code")
                if period["year"] is None:
                    reasons.append("period_column_not_fiscal_year_end")
                fields = {
                    "label": legacy.locator(label_words),
                    "label_parts": [legacy.locator(p) for p in parts],
                    "label_prefix_lines": [legacy.locator(p) for p in prefix],
                    "value": legacy.locator([value]),
                    "period": legacy.locator([col]),
                    "unit": units_by_column[col["id"]],
                    "statement_scope": scope,
                    "line_code": line_code,
                }
                identity = {
                    "extractor": EXTRACTOR,
                    "content_hash": content_hash,
                    "page": page_number,
                    "header_index": index,
                    "fields": fields,
                }
                cells.append(
                    {
                        "cell_id": sha256(canonical(identity)),
                        **identity,
                        "year": period["year"],
                        "period_kind": period["kind"],
                        "period_date": period["date"],
                        "label_notes": [
                            *(["sign_direction_notation"] if directional else []),
                            *(["formula_only_label_line"] if formula_only else []),
                        ],
                        "review_reasons": reasons,
                        "structural_status": "needs_review" if reasons else "linked_candidate",
                        "semantic_support": "not_assessed",
                        "human_reviewed": False,
                    }
                )
    return {
        "extractor": EXTRACTOR,
        "pdfplumber_version": pdfplumber.__version__,
        "content_hash": content_hash,
        "page": page_number,
        "width": width,
        "height": height,
        "coordinate_system": "PDF points; top-left origin; word boxes, not character offsets",
        "words": words,
        "header_diagnostics": diagnostics,
        "skipped_rows": skipped,
        "cells": cells,
    }


def page_words(pdf, page_number):
    """Same word extraction settings as the registered v0.4 extractor, on an open PDF."""
    if type(page_number) is not int or not 1 <= page_number <= len(pdf.pages):
        raise ValueError("PDF page does not exist")
    page = pdf.pages[page_number - 1]
    if page.rotation:
        raise ValueError("Rotated PDF pages require a separately validated extractor")
    raw = page.dedupe_chars().extract_words(x_tolerance=2, y_tolerance=2)
    if len(raw) > MAX_PAGE_WORDS:
        raise ValueError("PDF page word budget exceeded")
    usable = [
        w
        for w in raw
        if w.get("upright", True)
        and 0 <= w["x0"] < w["x1"] <= page.width
        and 0 <= w["top"] < w["bottom"] <= page.height
    ]
    words = [
        {
            "id": i,
            "text": w["text"],
            **{k: round(float(w[k]), 4) for k in ("x0", "x1", "top", "bottom")},
        }
        for i, w in enumerate(usable)
    ]
    return words, float(page.width), float(page.height), len(raw) - len(usable)


class Document:
    """One checksum-verified PDF handle; pages are parsed on request, nothing is cached."""

    def __init__(self, payload, content_hash, *, max_pages=400):
        if len(payload) > MAX_PDF_BYTES or sha256(payload) != content_hash:
            raise ValueError("Raw PDF checksum/byte budget mismatch")
        self.content_hash = content_hash
        self._pdf = pdfplumber.open(io.BytesIO(payload))
        self.pages = len(self._pdf.pages)
        if not 1 <= self.pages <= max_pages:
            self._pdf.close()
            raise ValueError("PDF page budget exceeded")

    def table(self, page_number):
        words, width, height, excluded = page_words(self._pdf, page_number)
        table = bind_words(
            words,
            width=width,
            height=height,
            content_hash=self.content_hash,
            page_number=page_number,
        )
        table["excluded_outside_or_rotated_words"] = excluded
        return table

    def close(self):
        self._pdf.close()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()


def extract_page(payload, content_hash, page_number):
    with Document(payload, content_hash) as document:
        return document.table(page_number)


def rebind(table):
    """Recompute cells from stored word geometry; used to detect edited bundles."""
    rebuilt = bind_words(
        table["words"],
        width=table["width"],
        height=table["height"],
        content_hash=table["content_hash"],
        page_number=table["page"],
    )
    return rebuilt == {k: v for k, v in table.items() if k != "excluded_outside_or_rotated_words"}
