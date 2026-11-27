"""Resolution v0.2: template identities that defer to a printed formula extending them.

v0.1 checks fixed template identities. A statement may print its own formula on the
total line, for example ``(70 = 50 + 60 + 61 + 62)`` when an issuer adds a line to
the standard cash-flow template. v0.2 evaluates that printed formula by line codes
when its terms contain every term code of the template identity (it extends the
template); otherwise the v0.1 template check is kept unchanged. Line resolution,
eligibility and statuses are those of v0.1. Nothing here creates a reviewed fact.
"""

import random
import re

from pit_haf.data import financial_concepts as concepts
from pit_haf.data.snapshots import canonical
from pit_haf.verification import metric_resolution as v01

ORDER_SEED = v01.ORDER_SEED
FLAT = re.compile(r"[\(\{]\s*(\d{2,3}[a-z]?)\s*=\s*([0-9a-z\s+\-–−]+?)\s*[\)\}]")
TOKEN = re.compile(r"[+\-–−]|\d{2,3}[a-z]?")
resolve_concept = v01.resolve_concept
physical = v01.physical


def printed_formula(text):
    """(left code, [(sign, code), ...]) for one flat printed formula, else None."""
    found = FLAT.findall(text)
    if len(found) != 1:
        return None
    left, expression = found[0]
    if TOKEN.sub("", expression).strip():
        return None
    terms, sign, expect_term = [], "+", True
    for token in TOKEN.findall(expression):
        if token in "+-–−":
            if expect_term and terms:
                return None
            sign, expect_term = ("+" if token == "+" else "-"), True
            continue
        if not expect_term:
            return None
        terms.append((sign, token))
        sign, expect_term = "+", False
    return (left, terms) if terms and not expect_term else None


def code_values(items, statement, year, policy):
    """Distinct (value, unit) per line code among eligible cells of one statement."""
    found = {}
    for item in items:
        cell, panel = item["cell"], item["panel"]
        field = cell["fields"]["line_code"]
        if panel["statement_type"] != statement or not panel["line_code_column"] or field is None:
            continue
        if v01.eligible(item, year, policy):
            continue
        formula = concepts.printed_formula_code(cell["fields"]["label"]["text"])
        if formula and formula != field["text"]:
            continue
        found.setdefault(field["text"], set()).add(
            (cell["fields"]["value"]["text"], cell["fields"]["unit"]["value"])
        )
    return found


def template_codes(spec, policy):
    codes = [policy["concepts"][term]["line_codes"] for _, term, _ in spec["terms"]]
    return None if any(len(c) != 1 for c in codes) else {c[0] for c in codes}


def identity_checks(items, year, policy):
    specs = {s["identity"]: s for s in policy["identities"]}
    result = []
    for check in v01.identity_checks(items, year, policy):
        spec = specs[check["identity"]]
        left = resolve_concept(items, check["left"], year, policy, identity_term=True)
        formula = printed_formula(left["candidate"]["label"]) if left["candidate"] else None
        template = template_codes(spec, policy)
        if (
            check["status"] == "not_applicable_without_line_codes"
            or formula is None
            or template is None
            or formula[0] != left["candidate"]["line_code"]
            or not template <= {code for _, code in formula[1]}
        ):
            result.append({**check, "basis": "catalog_template"})
            continue
        statement = policy["concepts"][check["left"]]["statement"]
        codes = code_values(items, statement, year, policy)
        names = [formula[0], *[code for _, code in formula[1]]]
        entry = {
            "identity": check["identity"],
            "left": check["left"],
            "terms": check["terms"],
            "basis": "printed_formula_matches_template"
            if template == {code for _, code in formula[1]}
            else "printed_formula_extends_template",
            "printed_formula": {"left": formula[0], "terms": [list(t) for t in formula[1]]},
        }
        missing = sorted({c for c in names if len(codes.get(c, ())) != 1})
        if missing:
            result.append(
                {**entry, "status": "not_checkable", "missing_or_unresolved_codes": missing}
            )
            continue
        values = {c: next(iter(codes[c])) for c in names}
        amounts = {c: concepts.parse_amount(v) for c, (v, _) in values.items()}
        units = {u for _, u in values.values()}
        if len(units) != 1 or any(a is None for a in amounts.values()):
            result.append({**entry, "status": "not_checkable", "reason": "unit_or_number_format"})
            continue
        total = sum((1 if sign == "+" else -1) * amounts[code] for sign, code in formula[1])
        difference = amounts[formula[0]] - total
        result.append(
            {
                **entry,
                "values": {c: v for c, (v, _) in sorted(values.items())},
                "unit": next(iter(units)),
                "difference": difference,
                "status": "passed" if difference == 0 else "failed",
            }
        )
    return result


def resolve(question, year, items, policy):
    """v0.1 aspect resolution with v0.2 identity checks."""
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
            name, status = hits[0], "resolved"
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
            status, reasons = ("blocked" if states else "missing"), states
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
    first = resolve(question, year, items, policy)
    shuffled = list(items)
    random.Random(ORDER_SEED).shuffle(shuffled)
    for variant in (list(reversed(items)), shuffled):
        if canonical(resolve(question, year, variant, policy)) != canonical(first):
            raise ValueError("Statement-line resolution depends on input order")
    return {**first, "order_permutations_checked": 3}
