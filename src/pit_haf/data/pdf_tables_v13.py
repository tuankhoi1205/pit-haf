"""Statement-line cells v0.13: three generic fixes found by the v0.1 label-free probe.

v0.12 stays byte-replayable. v0.13 changes only these mechanisms:

* currency words are compared with their diacritics before unit binding, so
  ``ĐỘNG`` (activity) or ``dòng`` (line) are no longer read as the currency
  ``đồng`` when a statement line sits just below the period header;
* relative period headers (``Số cuối năm``/``Số đầu năm``, ``Năm nay``/``Năm trước``)
  are columns; their year comes from a single fiscal year-end date introduced by
  ``tại ngày``/``kết thúc ngày`` above the header of the same panel (or, failing
  that, from exactly one other panel on the same page with identical column texts).
  An opening-balance column keeps ``year=None``; without an anchor every relative
  column keeps ``year=None``;
* a value row without its own label may take label lines printed less than one
  font height above and below it (vertically centred subtotal rows).

No OCR, model, rescaling or semantic verification happens here.
"""

import json
import re
from statistics import median

import pdfplumber

from pit_haf.data import pdf_tables as legacy
from pit_haf.data import pdf_tables_v05 as layout
from pit_haf.data import pdf_tables_v10 as previous
from pit_haf.data import pdf_tables_v11 as units
from pit_haf.data import pdf_tables_v12 as base
from pit_haf.data.financial_sections import normalized
from pit_haf.data.snapshots import canonical
from pit_haf.llm.ollama import sha256

EXTRACTOR = "pdf_word_cells_v0.13"
POLICY = "configs/table_cells_v0_13.json"
RULES = {
    **base.RULES,
    "protocol": "statement_line_cells_v0.13",
    "base_protocol": "statement_line_cells_v0.12",
    "plain_currency_normalized_tokens": ["vnd", "dong"],
    "currency_spellings": ["vnd", "vnđ", "đồng", "dong", "đ"],
    "relative_period_phrases": {
        "current": ["so cuoi nam", "so cuoi ky", "nam nay", "ky nay"],
        "opening": ["so dau nam", "so dau ky"],
        "prior": ["nam truoc", "ky truoc"],
    },
    "period_anchor_cues": ["tai ngay", "ket thuc ngay", "ket thuc vao ngay", "den ngay"],
    "period_anchor_scope": "rows_above_own_header_within_panel_then_same_page_panel",
    "label_block_offset_font_heights": 1.0,
    "note_reference_pattern": "^(?:[IVX]{1,4}[.]){1,2}[0-9]{0,2}(?:[.][0-9]{1,2})*(?:[(][a-z][)])?$",
}
ANCHOR_DATE = r"(\d{1,2}) (?:thang )?(\d{1,2}) (?:nam )?((?:19|20)\d{2})"
MAX_PAGE_WORDS = base.MAX_PAGE_WORDS


def load_policy(root):
    policy = json.loads((root / POLICY).read_bytes())
    if policy != RULES:
        raise ValueError("Unknown statement-line cell policy")
    return policy


def relative_kind(text, policy=RULES):
    value = normalized(text)
    kinds = [k for k, phrases in policy["relative_period_phrases"].items() if value in phrases]
    return kinds[0] if len(kinds) == 1 else None


def relative_columns(segment, policy=RULES):
    """Merge adjacent words of a relative period phrase into one pseudo column word."""
    phrases = sorted(
        {p for ps in policy["relative_period_phrases"].values() for p in ps},
        key=lambda p: -len(p.split()),
    )
    found, i = [], 0
    while i < len(segment):
        for phrase in phrases:
            n = len(phrase.split())
            part = segment[i : i + n]
            if (
                len(part) == n
                and normalized(" ".join(w["text"] for w in part)) == phrase
                and all(
                    b["x0"] - a["x1"] < 2 * (a["bottom"] - a["top"]) for a, b in zip(part, part[1:])
                )
            ):
                found.append(
                    {
                        "id": part[0]["id"],
                        "text": " ".join(w["text"] for w in part),
                        "x0": min(w["x0"] for w in part),
                        "x1": max(w["x1"] for w in part),
                        "top": min(w["top"] for w in part),
                        "bottom": max(w["bottom"] for w in part),
                        "phrase_words": part,
                    }
                )
                i += n
                break
        else:
            i += 1
    return found


def header_groups(rows, width, policy=RULES):
    """v0.12 year headers, plus segments whose columns are relative period phrases."""
    groups = base.header_groups(rows, width, policy)
    allowed = (
        previous.HEADER_WORDS
        | set(policy["column_title_words"])
        | {w for ps in policy["relative_period_phrases"].values() for p in ps for w in p.split()}
    )
    for row in rows:
        for segment in base.segments(row, width * policy["header_segment_gap_page_fraction"]):
            if sum(bool(legacy.YEAR.fullmatch(w["text"])) for w in segment) >= 2:
                continue
            cols = relative_columns(segment, policy)
            if len(cols) < 2 or not all(normalized(w["text"]) in allowed for w in segment):
                continue
            cutoff = 2.5 * median(b["x1"] - a["x1"] for a, b in zip(cols, cols[1:]))
            parts = [[]]
            for col in cols:
                if parts[-1] and col["x1"] - parts[-1][-1]["x1"] > cutoff:
                    parts.append([])
                parts[-1].append(col)
            for part in parts:
                texts = [normalized(c["text"]) for c in part]
                kinds = {relative_kind(c["text"], policy) for c in part}
                if 2 <= len(part) <= 8 and len(set(texts)) == len(texts) and "current" in kinds:
                    groups.append(
                        {
                            "columns": part,
                            "top": min(c["top"] for c in part),
                            "bottom": max(c["bottom"] for c in part),
                            "relative": True,
                        }
                    )
    return groups


def currency_safe(context, policy=RULES):
    """Drop words that only look like a currency after diacritics are removed."""
    tokens, spellings = (
        set(policy["plain_currency_normalized_tokens"]),
        set(policy["currency_spellings"]),
    )
    rows = [
        [
            w
            for w in row
            if normalized(w["text"]) not in tokens or w["text"].lower().strip("():,.;") in spellings
        ]
        for row in context
    ]
    return [r for r in rows if r]


def period_anchor(rows, policy=RULES):
    """Single fiscal year-end date introduced by a period cue above the header."""
    cue = "|".join(re.escape(c) for c in policy["period_anchor_cues"])
    pattern = re.compile(rf"(?:{cue}) {ANCHOR_DATE}")
    found = {}
    texts = [(row, normalized(" ".join(w["text"] for w in row))) for row in rows]
    candidates = [(r, t) for r, t in texts] + [
        (a + b, f"{ta} {tb}") for (a, ta), (b, tb) in zip(texts, texts[1:])
    ]
    for words, text in candidates:
        for day, month, year in pattern.findall(text):
            key = (int(day), int(month), year)
            found.setdefault(key, words)
    if len(found) != 1:
        return None, "missing_period_anchor" if not found else "ambiguous_period_anchor"
    (day, month, year), words = next(iter(found.items()))
    if [day, month] != policy["fiscal_year_end_day_month"]:
        return None, "period_anchor_not_fiscal_year_end"
    return {
        "year": year,
        "date": f"{year}-{month:02d}-{day:02d}",
        "source": legacy.locator(words),
    }, None


def period_of(col, h, policy=RULES):
    if not h.get("relative"):
        return base.period_of(col["text"], policy)
    kind, anchor = relative_kind(col["text"], policy), h.get("anchor")
    if anchor is None:
        return {"kind": "relative_unanchored", "year": None, "date": None}
    if kind == "current":
        return {"kind": "anchored_current", "year": anchor["year"], "date": anchor["date"]}
    if kind == "prior":
        return {"kind": "anchored_prior", "year": str(int(anchor["year"]) - 1), "date": None}
    return {"kind": "anchored_opening", "year": None, "date": None}


def note_reference(words, policy=RULES):
    """A cluster made only of note references such as ``V.1`` or ``IV.2(a)`` is no label."""
    return bool(words) and all(
        re.fullmatch(policy["note_reference_pattern"], w["text"]) for w in words
    )


def block_label(panel_rows, i, h, edge, cols, tolerance, code, font, consumed, policy=RULES):
    """Label lines printed within one font height above/below a value row without label."""
    top = min(w["top"] for w in panel_rows[i])
    lines = []
    for j in (i - 1, i + 1):
        if not 0 <= j < len(panel_rows) or j in consumed:
            continue
        full = [w for w in panel_rows[j] if h["left"] - 10 <= w["x0"]]
        line = [w for w in full if w["x1"] < edge - 2]
        if (
            not line
            or len(line) != len(full)
            or line[0]["top"] <= h["bottom"]
            or layout.aligned(panel_rows[j], cols, tolerance)
            or base.code_token(panel_rows[j], code, font, policy)[0]
            or abs(min(w["top"] for w in line) - top)
            >= font * policy["label_block_offset_font_heights"]
        ):
            continue
        lines.append((j, layout.strip_index(line) or line))
    if not any(c.isalpha() for _, line in lines for w in line for c in w["text"]):
        return []
    return lines


def bind_words(words, *, width, height, content_hash, page_number, policy=RULES):
    if policy != RULES:
        raise ValueError("Unknown statement-line cell policy")
    base.validate_words(words, width, height)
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
    headers = []
    for h in groups:
        cols = h["columns"]
        preceding = [
            g["columns"][-1]["x1"]
            for g in groups
            if g is not h and base.overlaps(g, h) and g["columns"][-1]["x1"] < cols[0]["x0"]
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
    for h in headers:
        cols = h["columns"]
        h["right"] = min(
            (
                g["left"] - 10
                for g in headers
                if g is not h and base.overlaps(g, h) and g["left"] > cols[-1]["x1"]
            ),
            default=width,
        )
        h["context_left"] = max(h["lower"], h["left"] - max(40, width * 0.025))
        h["context"] = [
            r
            for r in (
                [w for w in row if h["context_left"] <= w["x0"] < h["right"]]
                for row in rows
                if h["top"] - height * 0.20 <= row[0]["top"] <= h["bottom"] + 30
            )
            if r
        ]
        if h.get("relative"):
            above = [r for r in h["context"] if r[0]["bottom"] <= h["top"]]
            h["anchor"], h["anchor_reason"] = period_anchor(above, policy)
            h["anchor_basis"] = "own_panel_rows_above_header" if h["anchor"] else None
    for h in headers:
        if h.get("relative") and h["anchor"] is None:
            texts = [normalized(c["text"]) for c in h["columns"]]
            donors = [
                g
                for g in headers
                if g is not h
                and g.get("relative")
                and g.get("anchor_basis") == "own_panel_rows_above_header"
                and [normalized(c["text"]) for c in g["columns"]] == texts
            ]
            if len(donors) == 1:
                h.update(
                    anchor=donors[0]["anchor"], anchor_basis="same_page_panel", anchor_reason=None
                )
    cells, diagnostics, skipped = [], [], []
    for index, h in enumerate(headers):
        cols, tolerance, right, context = h["columns"], h["tolerance"], h["right"], h["context"]
        context_left = h["context_left"]
        units_by_column, unit_diagnostic = units.resolve_units(
            currency_safe(context, policy), h, context_left, right
        )
        unit_values = {u["value"] for u in units_by_column.values()}
        scopes = legacy.phrase_refs(context, {"hop nhat": "consolidated", "rieng le": "parent"})
        scope_values = {s["value"] for s in scopes}
        font = median(c["bottom"] - c["top"] for c in cols)
        code = base.code_column(rows, h, font, policy)
        panel_left = context_left
        if code is not None:
            panel_left = min(
                panel_left, code["bbox"][0] - font * policy["line_code_tolerance_font_heights"]
            )
        periods = {c["id"]: period_of(c, h, policy) for c in cols}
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
            "relative_period_header": bool(h.get("relative")),
            "period_anchor": h.get("anchor"),
            "period_anchor_basis": h.get("anchor_basis"),
            "period_anchor_reason": h.get("anchor_reason"),
        }
        diagnostic.update(unit_diagnostic)
        diagnostics.append(diagnostic)
        if len(unit_values) != 1 or any(c["id"] not in units_by_column for c in cols):
            diagnostic["stop_reason"] = "missing_or_ambiguous_currency_unit"
            continue
        scope = scopes[0] if len(scope_values) == 1 else None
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
            label, formula_only = base.row_label(local, h["left"] - 10, edge, width)
            if note_reference(label, policy):
                label, formula_only = [], False
            line_code, code_ambiguous = base.code_token(row, code, font, policy)
            notes, parts, prefix = [], [], []
            if not label:
                block = block_label(
                    panel_rows, i, h, edge, cols, tolerance, code, font, consumed, policy
                )
                if not block:
                    continue
                consumed.update(j for j, _ in block if j > i)
                parts = [line for _, line in block]
                label = [w for part in parts for w in part]
                notes.append("label_lines_offset_from_value_line")
            else:
                label_font = median(w["bottom"] - w["top"] for w in label)
                parts, last_top = [label], max(w["top"] for w in row)
                for j in range(i + 1, min(i + 1 + policy["max_following_lines"], len(panel_rows))):
                    following = [w for w in panel_rows[j] if h["left"] - 10 <= w["x0"] < edge - 2]
                    if not following or not 0 < following[0]["top"] - last_top < label_font * gap:
                        break
                    if (
                        not following[0]["text"][0].islower()
                        or abs(following[0]["x0"] - label[0]["x0"]) > indent * label_font
                        or layout.aligned(panel_rows[j], cols, tolerance)
                        or base.code_token(panel_rows[j], code, font, policy)[0]
                    ):
                        break
                    parts.append(following)
                    consumed.add(j)
                    last_top = max(w["top"] for w in following)
                first_top = min(w["top"] for w in label)
                for j in range(i - 1, max(i - 1 - policy["max_prefix_lines"], -1), -1):
                    line = [w for w in panel_rows[j] if h["left"] - 10 <= w["x0"]]
                    if (
                        j in consumed
                        or not line
                        or line[0]["top"] <= h["bottom"]
                        or any(w["x1"] >= edge - 2 for w in line)
                        or layout.aligned(panel_rows[j], cols, tolerance)
                        or base.code_token(panel_rows[j], code, font, policy)[0]
                        or not 0 < first_top - line[0]["top"] < label_font * gap
                        or abs(line[0]["x0"] - label[0]["x0"]) > indent * label_font
                        or not any(c.isalpha() for w in line for c in w["text"])
                    ):
                        break
                    prefix.insert(0, line)
                    first_top = line[0]["top"]
                if prefix:
                    prefix[0] = layout.strip_index(prefix[0]) or prefix[0]
                if formula_only:
                    notes.append("formula_only_label_line")
            label_words = [w for part in parts for w in part]
            slashes = [w for w in label_words if "/" in w["text"]]
            directional = bool(slashes) and all(
                base.sign_direction(w["text"], policy) for w in slashes
            )
            if directional:
                notes.insert(0, "sign_direction_notation")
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
                if period["kind"] == "relative_unanchored":
                    reasons.append("relative_period_without_anchor")
                if period["year"] is None:
                    reasons.append("period_column_not_fiscal_year_end")
                fields = {
                    "label": legacy.locator(label_words),
                    "label_parts": [legacy.locator(p) for p in parts],
                    "label_prefix_lines": [legacy.locator(p) for p in prefix],
                    "value": legacy.locator([value]),
                    "period": legacy.locator(col.get("phrase_words") or [col]),
                    "period_anchor": h.get("anchor", None) and h["anchor"]["source"],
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
                        "label_notes": list(notes),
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


class Document(base.Document):
    """Same checksum-verified handle as v0.12; pages are bound with the v0.13 rules."""

    def table(self, page_number):
        words, width, height, excluded = base.page_words(self._pdf, page_number)
        table = bind_words(
            words,
            width=width,
            height=height,
            content_hash=self.content_hash,
            page_number=page_number,
        )
        table["excluded_outside_or_rotated_words"] = excluded
        return table


def extract_page(payload, content_hash, page_number):
    with Document(payload, content_hash) as document:
        return document.table(page_number)


def rebind(table):
    rebuilt = bind_words(
        table["words"],
        width=table["width"],
        height=table["height"],
        content_hash=table["content_hash"],
        page_number=table["page"],
    )
    return rebuilt == {k: v for k, v in table.items() if k != "excluded_outside_or_rotated_words"}


def page_words(pdf, page_number):
    return base.page_words(pdf, page_number)
