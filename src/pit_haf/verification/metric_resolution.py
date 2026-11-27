"""Deterministic statement-line resolution with accounting identity checks.

Input cells come from admitted statement pages of one gateway-delivered PDF.
The resolver never reads answers, case IDs, tickers or values: it applies the
generic concept catalogue, then checks template identities (for example total
assets equal total resources). Output candidates still need independent source
review; ``verified_facts`` stays empty and the prediction stays ``ABSTAIN``.
"""

import random

from pit_haf.data import financial_concepts as concepts
from pit_haf.data.snapshots import canonical

ORDER_SEED = 20261127


def physical(cell):
    return [cell["content_hash"], cell["page"], cell["fields"]["value"]["word_ids"]]


def citation(item):
    cell, panel, source, found = item["cell"], item["panel"], item["source"], item["match"]
    fields = cell["fields"]
    return {
        "version_id": source["version_id"],
        "content_hash": cell["content_hash"],
        "source_url": source["source_url"],
        "page": cell["page"],
        "header_index": cell["header_index"],
        "cell_id": cell["cell_id"],
        "extractor": cell["extractor"],
        "concept": found["concept"],
        "match_basis": found["basis"],
        "label": found["label"],
        "prefix_lines_used": found["prefix_lines_used"],
        "value": fields["value"]["text"],
        "unit": fields["unit"]["value"],
        "year": cell["year"],
        "period_text": fields["period"]["text"],
        "period_kind": cell["period_kind"],
        "line_code": fields["line_code"]["text"] if fields["line_code"] else None,
        "statement_type": panel["statement_type"],
        "statement_scope": panel["statement_scope"],
        "statement_basis": panel["basis"],
        "caption": panel["caption"]["text"] if panel["caption"] else None,
        "parser_review_reasons": list(cell["review_reasons"]),
        "citations": {
            "label": fields["label"],
            "label_prefix_lines": fields["label_prefix_lines"][
                len(fields["label_prefix_lines"]) - found["prefix_lines_used"] :
            ]
            if found["prefix_lines_used"]
            else [],
            "value": fields["value"],
            "period": fields["period"],
            "unit": fields["unit"]["source"],
            "line_code": fields["line_code"],
            "caption": panel["caption"],
        },
        "physical_cell": physical(cell),
        "human_reviewed": False,
        "needs_independent_source_review": True,
    }


def eligible(item, year, policy):
    """Blocking parser reasons; the panel supplies statement scope, never the file name."""
    cell, panel = item["cell"], item["panel"]
    reasons = [r for r in cell["review_reasons"] if r in policy["blocking_parser_reasons"]]
    if cell["year"] != year:
        reasons.append("period_differs")
    if panel["statement_scope"] != policy["default_statement_scope"]:
        reasons.append("statement_scope_differs")
    if cell["fields"]["unit"] is None:
        reasons.append("missing_unit")
    return reasons


def candidates(items, name, year, policy, *, identity_term=False):
    spec = policy["concepts"][name]
    allowed = (*concepts.ANSWER_BASES, "line_code_only") if identity_term else concepts.ANSWER_BASES
    usable, blocked = [], []
    for item in items:
        found = concepts.match(item["cell"], item["panel"], name, spec, policy)
        if found is None:
            continue
        reasons = eligible(item, year, policy)
        if found["basis"] == "line_code_conflicts_with_printed_formula":
            reasons.append("line_code_conflicts_with_printed_formula")
        elif found["basis"] not in allowed:
            continue
        entry = {**item, "match": found}
        (blocked if reasons else usable).append((entry, reasons))
    key = lambda pair: canonical(physical(pair[0]["cell"]))  # noqa: E731
    return sorted(usable, key=key), sorted(blocked, key=key)


def resolve_concept(items, name, year, policy, *, identity_term=False):
    usable, blocked = candidates(items, name, year, policy, identity_term=identity_term)
    values = sorted(
        {
            (e["cell"]["fields"]["value"]["text"], e["cell"]["fields"]["unit"]["value"])
            for e, _ in usable
        }
    )
    if len(values) == 1:
        chosen = usable[0][0]
        return {
            "status": "resolved",
            "candidate": citation(chosen),
            "equivalent_cells": [physical(e["cell"]) for e, _ in usable],
            "blocked_cells": [
                {"physical_cell": physical(e["cell"]), "reasons": r} for e, r in blocked
            ],
        }
    if values:
        return {
            "status": "conflicting_values",
            "candidate": None,
            "conflicts": [citation(e) for e, _ in usable],
            "blocked_cells": [
                {"physical_cell": physical(e["cell"]), "reasons": r} for e, r in blocked
            ],
        }
    return {
        "status": "blocked_candidates_only" if blocked else "missing",
        "candidate": None,
        "blocked_cells": [
            {"physical_cell": physical(e["cell"]), "reasons": r, "label": e["match"]["label"]}
            for e, r in blocked
        ],
    }


def identity_checks(items, year, policy):
    coded = {item["panel"]["statement_type"] for item in items if item["panel"]["line_code_column"]}
    admitted = {item["panel"]["statement_type"] for item in items}
    results = []
    for spec in policy["identities"]:
        left_statement = policy["concepts"][spec["left"]]["statement"]
        if left_statement not in admitted:
            continue
        entry = {"identity": spec["identity"], "left": spec["left"], "terms": spec["terms"]}
        if spec.get("requires_line_codes") and left_statement not in coded:
            results.append({**entry, "status": "not_applicable_without_line_codes"})
            continue
        names = [spec["left"], *[t[1] for t in spec["terms"]]]
        resolved = {n: resolve_concept(items, n, year, policy, identity_term=True) for n in names}
        required = [spec["left"], *[t[1] for t in spec["terms"] if t[2] == "required"]]
        missing = [n for n in required if resolved[n]["status"] != "resolved"]
        if missing:
            results.append(
                {**entry, "status": "not_checkable", "missing_or_unresolved": sorted(set(missing))}
            )
            continue
        present = {n: r["candidate"] for n, r in resolved.items() if r["status"] == "resolved"}
        unit_values = {c["unit"] for c in present.values()}
        amounts = {n: concepts.parse_amount(c["value"]) for n, c in present.items()}
        if len(unit_values) != 1 or any(a is None for a in amounts.values()):
            results.append({**entry, "status": "not_checkable", "reason": "unit_or_number_format"})
            continue
        total = sum(
            (1 if sign == "+" else -1) * amounts[term]
            for sign, term, _ in spec["terms"]
            if term in amounts
        )
        absent = [t[1] for t in spec["terms"] if t[1] not in amounts]
        detail = {
            **entry,
            "values": {n: present[n]["value"] for n in sorted(present)},
            "unit": next(iter(unit_values)),
            "cells": {n: present[n]["physical_cell"] for n in sorted(present)},
            "absent_optional_terms": absent,
            "difference": amounts[spec["left"]] - total,
        }
        if detail["difference"] == 0:
            results.append({**detail, "status": "passed"})
        elif absent:
            results.append({**detail, "status": "not_checkable_optional_term_absent"})
        else:
            results.append({**detail, "status": "failed"})
    return results


def resolve(question, year, items, policy):
    aspects, reason = concepts.question_aspects(question, policy)
    if not aspects:
        return {"status": reason, "aspects": [], "identity_checks": []}
    checks = identity_checks(items, year, policy)
    failed = {}
    for check in checks:
        if check["status"] == "failed":
            for name in [check["left"], *[t[1] for t in check["terms"]]]:
                failed.setdefault(name, []).append(check["identity"])
    rows = []
    for spec in aspects:
        options = {n: resolve_concept(items, n, year, policy) for n in spec["concepts"]}
        hits = [n for n, r in options.items() if r["status"] == "resolved"]
        reasons = []
        if len(hits) == 1:
            name = hits[0]
            status = "resolved"
            if name in failed:
                status, reasons = (
                    "blocked",
                    [f"accounting_identity_failed:{i}" for i in failed[name]],
                )
        elif len(hits) > 1:
            name, status, reasons = None, "blocked", ["multiple_alternative_concepts_resolved"]
        else:
            name = None
            states = sorted({r["status"] for r in options.values()} - {"missing"})
            status = "blocked" if states else "missing"
            reasons = states
        supporting = {}
        for other in spec["supporting"]:
            found = resolve_concept(items, other, year, policy)
            if found["status"] == "resolved":
                supporting[other] = found["candidate"]
        rows.append(
            {
                "aspect": spec["aspect"],
                "status": status,
                "concept": name,
                "candidate": options[name]["candidate"] if name and status == "resolved" else None,
                "blocked_candidate": options[name]["candidate"]
                if name and status == "blocked"
                else None,
                "reasons": reasons,
                "alternatives": {
                    n: {k: v for k, v in r.items() if k != "candidate"} for n, r in options.items()
                },
                "identity_support": sorted(
                    c["identity"]
                    for c in checks
                    if c["status"] == "passed" and name in [c["left"], *[t[1] for t in c["terms"]]]
                ),
                "supporting": supporting,
            }
        )
    states = [r["status"] for r in rows]
    status = (
        "resolved_needs_review"
        if all(s == "resolved" for s in states)
        else "blocked_resolution"
        if "blocked" in states
        else "partially_resolved_needs_review"
        if "resolved" in states
        else "no_matching_statement_line"
    )
    return {"status": status, "aspects": rows, "identity_checks": checks}


def resolve_checked(question, year, items, policy):
    """Run on three input orders; any dependence on order is an error, not a result."""
    first = resolve(question, year, items, policy)
    shuffled = list(items)
    random.Random(ORDER_SEED).shuffle(shuffled)
    for variant in (list(reversed(items)), shuffled):
        if canonical(resolve(question, year, variant, policy)) != canonical(first):
            raise ValueError("Statement-line resolution depends on input order")
    return {**first, "order_permutations_checked": 3}
