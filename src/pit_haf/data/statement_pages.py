"""Locate a contiguous consolidated statement set inside one gateway-delivered PDF.

A statement page is identified from PDF word geometry, not from file names,
metadata or the catalogue text: a panel needs its own caption above its period
header (the v0.11 caption idea applied to v0.12 panels). The only inheritance
allowed is inside one physical page, left to right, for a two-page spread whose
uncaptioned right panel repeats the same period texts and unit. Cross-page
inheritance is never used. The catalogue text layer only pre-filters pages.
"""

import json
from statistics import median

from pit_haf.data import panel_caption_pages as captions
from pit_haf.data import pdf_tables as legacy
from pit_haf.data import pdf_tables_v12 as parser
from pit_haf.data.financial_sections import contains, normalized

PROFILE = "configs/statement_pages_v0_1.json"
RULES = {
    "protocol": "statement_pages_v0.1",
    "status": "development_not_frozen",
    "parser_protocol": "statement_line_cells_v0.12",
    "statement_captions": {
        "balance_sheet": ["bang can doi ke toan", "bao cao tinh hinh tai chinh"],
        "income_statement": ["bao cao ket qua hoat dong", "bao cao ket qua kinh doanh"],
        "cash_flow": ["bao cao luu chuyen tien te"],
        "notes": ["thuyet minh bao cao tai chinh"],
    },
    "required_statement_set": ["balance_sheet", "income_statement", "cash_flow"],
    "statement_scope": "consolidated",
    "text_prefilter": "statement_caption_phrase_and_year_in_catalog_text",
    "max_document_pages": 400,
    "max_geometry_pages_per_document": 60,
    "max_statement_pages_per_type": 5,
    "stop_after_complete_contiguous_block": True,
    "max_caption_rows": 3,
    "max_caption_words": 45,
    "caption_alignment_font_heights": 3,
    "caption_vertical_font_heights": 4,
    "cluster_gap_font_heights": 3,
    "cluster_gap_page_fraction": 0.015,
    "caption_left_margin_page_fraction": 0.05,
    "caption_left_margin_font_heights": 4,
    "max_caption_left_margin_page_fraction": 0.15,
    "allow_same_page_spread_continuation": True,
    "continuation_direction": "left_to_right",
    "continuation_requires_identical_period_texts": True,
    "continuation_requires_identical_unit": True,
    "allow_cross_page_inheritance": False,
    "allow_scope_from_filename_or_metadata": False,
}
STATEMENTS = ("balance_sheet", "income_statement", "cash_flow")


def load_policy(root):
    value = json.loads((root / PROFILE).read_bytes())
    if value != RULES or parser.RULES["protocol"] != value["parser_protocol"]:
        raise ValueError("Unknown statement page policy")
    return value


def caption_kind(text, policy=RULES):
    kinds = [
        kind
        for kind, phrases in policy["statement_captions"].items()
        if any(text.startswith(normalized(p)) for p in phrases)
    ]
    return kinds[0] if len(kinds) == 1 else None


def prefilter(text, year, policy=RULES):
    value = normalized(text)
    return contains(value, year) and any(
        contains(value, phrase)
        for kind in STATEMENTS
        for phrase in policy["statement_captions"][kind]
    )


def own_captions(table, header, policy=RULES):
    """Caption lines above this panel's period header and inside its horizontal bounds."""
    words, width = table["words"], table["width"]
    rows = legacy.word_rows(words)
    columns = [words[i] for i in header["year_word_ids"]]
    top = min(w["top"] for w in columns)
    panel_left, right = header["panel_x"]
    lower = header["panel_lower"]
    font = max(
        (
            w["bottom"] - w["top"]
            for w in words
            if lower <= w["x0"] and w["x1"] <= right and w["bottom"] < top
        ),
        default=0,
    )
    margin = min(
        width * policy["max_caption_left_margin_page_fraction"],
        max(
            40,
            width * policy["caption_left_margin_page_fraction"],
            font * policy["caption_left_margin_font_heights"],
        ),
    )
    base = header["label_region_left"]
    if header["line_code_column"]:
        base = min(base, header["line_code_column"]["bbox"][0])
    left = max(lower, base - margin)
    local = []
    for row in rows:
        part = [w for w in row if left <= w["x0"] and w["x1"] <= right and w["bottom"] < top]
        if part:
            local.extend(captions.clusters(part, width, policy))
    prefixes = tuple(
        " ".join(normalized(p).split()[:3])
        for phrases in policy["statement_captions"].values()
        for p in phrases
    )
    found, starts = [], 0
    for start in local:
        if not normalized(" ".join(w["text"] for w in start)).startswith(prefixes):
            continue
        starts += 1
        size = median(w["bottom"] - w["top"] for w in start)
        aligned = [
            r
            for r in local
            if r[0]["top"] > start[0]["top"]
            and r[0]["top"] - start[0]["top"] <= policy["caption_vertical_font_heights"] * size
            and abs(r[0]["x0"] - start[0]["x0"]) <= policy["caption_alignment_font_heights"] * size
        ]
        selected = []
        for line in [start, *aligned[: policy["max_caption_rows"] - 1]]:
            selected.extend(line)
            if len(selected) > policy["max_caption_words"]:
                break
            text = normalized(" ".join(w["text"] for w in selected))
            kind = caption_kind(text, policy)
            scopes = sorted(
                {
                    v
                    for k, v in [("hop nhat", "consolidated"), ("rieng le", "parent")]
                    if contains(text, k)
                }
            )
            if kind and scopes:
                found.append(
                    {
                        "statement_type": kind,
                        "scope_values": scopes,
                        "caption": legacy.locator(selected),
                        "caption_top": start[0]["top"],
                    }
                )
                break
    return found, starts


def panels(table, year, policy=RULES):
    """Statement identity per v0.12 header panel; never assigns a scope to a cell."""
    if table["extractor"] != parser.EXTRACTOR:
        raise ValueError("Statement panels require the v0.12 parser")
    result = []
    for header in table["header_diagnostics"]:
        periods = [p["text"] for p in header["period_columns"]]
        entry = {
            "header_index": header["header_index"],
            "panel_x": header["panel_x"],
            "label_left": header["label_region_left"],
            "numeric_right": header["numeric_column_right_edges"][-1],
            "period_texts": periods,
            "years": sorted({p["year"] for p in header["period_columns"] if p["year"]}),
            "unit_values": header["unit_values"],
            "line_code_column": header["line_code_column"] is not None,
            "statement_type": None,
            "statement_scope": None,
            "basis": None,
            "caption": None,
            "inherited_from_header": None,
            "reason": None,
        }
        if header.get("stop_reason"):
            entry["reason"] = header["stop_reason"]
            result.append(entry)
            continue
        found, starts = own_captions(table, header, policy)
        if found:
            nearest = max(f["caption_top"] for f in found)
            chosen = [f for f in found if f["caption_top"] == nearest]
            kinds = {f["statement_type"] for f in chosen}
            scopes = {s for f in chosen for s in f["scope_values"]}
            if len(kinds) == 1 and len(scopes) == 1:
                entry.update(
                    statement_type=next(iter(kinds)),
                    statement_scope=next(iter(scopes)),
                    basis="own_panel_caption",
                    caption=chosen[0]["caption"],
                )
            else:
                entry["reason"] = "ambiguous_own_panel_caption"
        elif starts:
            entry["reason"] = "caption_start_without_scope_or_type"
        else:
            entry["reason"] = "no_own_panel_caption"
        entry["_caption_starts"] = starts
        result.append(entry)
    if policy["allow_same_page_spread_continuation"]:
        for entry in result:
            if entry["statement_type"] or entry["reason"] != "no_own_panel_caption":
                continue
            sources = [
                other
                for other in result
                if other is not entry
                and other["basis"] == "own_panel_caption"
                and other["statement_type"] in STATEMENTS
                and other["numeric_right"] < entry["label_left"]
                and other["panel_x"][0] < entry["panel_x"][0]
                and other["period_texts"] == entry["period_texts"]
                and other["unit_values"] == entry["unit_values"]
            ]
            if len(sources) == 1:
                source = sources[0]
                entry.update(
                    statement_type=source["statement_type"],
                    statement_scope=source["statement_scope"],
                    basis="same_page_spread_continuation",
                    caption=source["caption"],
                    inherited_from_header=source["header_index"],
                    reason=None,
                )
            elif sources:
                entry["reason"] = "ambiguous_spread_continuation"
    for entry in result:
        entry.pop("_caption_starts", None)
    return result


def page_statement_types(page_panels, year, policy=RULES):
    return sorted(
        {
            p["statement_type"]
            for p in page_panels
            if p["statement_type"] in STATEMENTS
            and p["statement_scope"] == policy["statement_scope"]
            and year in p["years"]
        }
    )


def statement_map(source, year, policy=RULES):
    """Scan candidate pages in order; keep the first complete contiguous statement block."""
    count = source.page_count()
    if not 1 <= count <= policy["max_document_pages"]:
        raise ValueError("Statement page scan document budget exceeded")
    candidates = [n for n in range(1, count + 1) if prefilter(source.text(n), year, policy)]
    required = set(policy["required_statement_set"])
    decisions, blocks, tables = [], [], {}
    current, stop = None, "candidates_exhausted"
    for n in candidates:
        if current and required <= set(current["types"]) and n != current["pages"][-1] + 1:
            stop = "complete_block_closed"
            break
        if len(decisions) >= policy["max_geometry_pages_per_document"]:
            stop = "geometry_page_budget_exhausted"
            break
        table = source.table(n)
        found = panels(table, year, policy)
        types = page_statement_types(found, year, policy)
        decisions.append({"page": n, "statement_types": types, "panels": found})
        if types:
            tables[n] = table
            if current and n == current["pages"][-1] + 1:
                current["pages"].append(n)
                current["types"] = sorted(set(current["types"]) | set(types))
            else:
                current = {"pages": [n], "types": types}
                blocks.append(current)
        else:
            if current and required <= set(current["types"]):
                stop = "complete_block_closed"
                break
            current = None
    chosen = next((b for b in blocks if required <= set(b["types"])), None)
    keep = set(chosen["pages"]) if chosen else set()
    summary = {
        "protocol": policy["protocol"],
        "year": year,
        "document_pages": count,
        "text_candidates": candidates,
        "geometry_pages_checked": len(decisions),
        "stop_reason": stop,
        "blocks": blocks,
        "selected_block": chosen,
        "reason": None if chosen else "no_complete_consolidated_statement_set",
        "decisions": decisions,
        "semantic_support": "not_assessed",
    }
    return summary, {n: t for n, t in tables.items() if n in keep}


def admitted_pages(summary, statement_types, policy=RULES):
    """Pages of the selected block holding the requested statement types, in page order."""
    if not summary["selected_block"]:
        return []
    by_page = {d["page"]: d for d in summary["decisions"]}
    chosen = []
    for kind in sorted(set(statement_types)):
        pages = [
            p for p in summary["selected_block"]["pages"] if kind in by_page[p]["statement_types"]
        ]
        if len(pages) > policy["max_statement_pages_per_type"]:
            raise ValueError("Statement page admission budget exceeded")
        chosen.extend(pages)
    return sorted(set(chosen))
