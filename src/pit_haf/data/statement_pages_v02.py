"""Statement page identity v0.2: the v0.1 locator applied to v0.13 statement-line cells.

Only the parser changes (see ``pdf_tables_v13``); captions, same-page spread
inheritance, the complete contiguous consolidated block and page budgets keep the
v0.1 rules, so differences against v0.1 come from parsing alone.
"""

import json

from pit_haf.data import pdf_tables_v13 as parser
from pit_haf.data import statement_pages as v01

PROFILE = "configs/statement_pages_v0_2.json"
RULES = {
    **v01.RULES,
    "protocol": "statement_pages_v0.2",
    "parser_protocol": "statement_line_cells_v0.13",
    "base_protocol": "statement_pages_v0.1",
}
STATEMENTS = v01.STATEMENTS
admitted_pages = v01.admitted_pages


def load_policy(root):
    value = json.loads((root / PROFILE).read_bytes())
    if value != RULES or parser.RULES["protocol"] != value["parser_protocol"]:
        raise ValueError("Unknown statement page policy")
    return value


def panels(table, year, policy=RULES):
    """Statement identity per v0.13 header panel; never assigns a scope to a cell."""
    if table["extractor"] != parser.EXTRACTOR:
        raise ValueError("Statement panels require the v0.13 parser")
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
        found, starts = v01.own_captions(table, header, policy)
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


page_statement_types = v01.page_statement_types


def statement_map(source, year, policy=RULES):
    """Scan candidate pages in order; keep the first complete contiguous statement block."""
    count = source.page_count()
    if not 1 <= count <= policy["max_document_pages"]:
        raise ValueError("Statement page scan document budget exceeded")
    candidates = [n for n in range(1, count + 1) if v01.prefilter(source.text(n), year, policy)]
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
        types = v01.page_statement_types(found, year, policy)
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
