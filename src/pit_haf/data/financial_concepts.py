"""Generic Vietnamese statement-line concepts (VAS line codes and label aliases).

The catalogue is written from the published statement templates, not from any
issuer, case or value. Matching is exact on a normalized label after removing
printed formulas, note references and row indexes. In a coded template (a ``Mã số``
column exists) a concept needs both its line code and an alias; a reconstructed
wrapped label is only accepted in that case. Without codes only the literal
label of the value row may match. Nothing here creates a reviewed fact.
"""

import json
import re

from pit_haf.data.financial_sections import contains, normalized
from pit_haf.ui.workspace import tokens

PROFILE = "configs/financial_concepts_v0_1.json"
STATEMENTS = ("balance_sheet", "income_statement", "cash_flow")
ANSWER_BASES = ("line_code_and_label", "line_code_and_reconstructed_label", "label_only")
BRACKET = re.compile(r"[\(\{\[]([^()\{\}\[\]]*)[\)\}\]]")
FORMULA = re.compile(r"[\s0-9=+\-–−*/x.,]*")
INDEX = re.compile(r"(?:[ivx]+|[a-h]|\d{1,2}[a-z]?)")
PRINTED = re.compile(r"[\(\{]\s*(\d{2,3}[a-z]?)\s*=")


def load_policy(root):
    value = json.loads((root / PROFILE).read_bytes())
    if (
        value.get("protocol") != "financial_statement_concepts_v0.1"
        or value.get("status") != "development_not_frozen"
        or value.get("verified_facts_created") is not False
        or value.get("allow_numeric_rescaling") is not False
    ):
        raise ValueError("Unknown financial concept policy")
    concepts = value["concepts"]
    for name, spec in concepts.items():
        if spec["statement"] not in STATEMENTS or not spec["aliases"]:
            raise ValueError("Invalid financial concept: " + name)
        if any(concept_label(a) != a for a in spec["aliases"]):
            raise ValueError("Financial concept aliases must be normalized: " + name)
    for spec in value["question_aspects"]:
        if any(c not in concepts for c in [*spec["concepts"], *spec["supporting"]]):
            raise ValueError("Question aspect refers to an unknown concept")
    for spec in value["identities"]:
        if spec["left"] not in concepts or any(t[1] not in concepts for t in spec["terms"]):
            raise ValueError("Identity refers to an unknown concept")
        if any(t[0] not in "+-" or t[2] not in {"required", "optional"} for t in spec["terms"]):
            raise ValueError("Invalid identity term")
    return value


def concept_label(text):
    """Normalized label without printed formulas, note references or leading indexes."""
    value, previous = text, None
    while value != previous:
        previous = value

        def drop(match):
            inner = match.group(1)
            if FORMULA.fullmatch(inner) or contains(normalized(inner), "thuyet minh"):
                return " "
            return match.group(0)

        value = BRACKET.sub(drop, value)
    words = tokens(value)
    while len(words) > 1 and INDEX.fullmatch(words[0]):
        words = words[1:]
    return " ".join(words)


def question_aspects(question, policy):
    """Requested aspects from generic phrases; narrative/derived questions stay outside."""
    text = normalized(question)
    if any(contains(text, p) for p in policy["outside_scope_query_phrases"]):
        return [], "outside_cell_resolution_scope"
    words = text.split()
    found = []
    for spec in policy["question_aspects"]:
        hit = any(contains(text, p) for p in spec["query_phrases"])
        token = spec.get("standalone_query_token")
        if not hit and token:
            for i, word in enumerate(words):
                before = " ".join(words[max(0, i - 2) : i])
                if word == token and not any(
                    before == p or before.endswith(" " + p)
                    for p in spec["standalone_excluded_prefixes"]
                ):
                    hit = True
                    break
        if hit:
            found.append(spec)
    return found, None if found else "no_supported_metric_phrase"


def label_variants(cell):
    """(prefix lines used, full label text); prefix lines are nearest-first additions."""
    fields = cell["fields"]
    label = fields["label"]["text"]
    prefix = [p["text"] for p in fields["label_prefix_lines"]]
    result = [(0, label)]
    for k in range(1, len(prefix) + 1):
        result.append((k, " ".join([*prefix[-k:], label])))
    return result


def printed_formula_code(text):
    """Left-hand code of a printed formula such as ``(400 = 410)``; None if absent."""
    found = PRINTED.findall(text)
    return found[0] if len(set(found)) == 1 else None


def match(cell, panel, name, spec, policy):
    """How a parsed cell supports one concept, or None. Order of cells never matters."""
    if panel["statement_type"] != spec["statement"]:
        return None
    code = cell["fields"]["line_code"]["text"] if cell["fields"]["line_code"] else None
    aliases = set(spec["aliases"])
    if panel["line_code_column"]:
        formula = printed_formula_code(cell["fields"]["label"]["text"])
        if code and formula and formula != code:
            # Two printed code witnesses disagree; neither is used to identify the line.
            if code in spec["line_codes"] or formula in spec["line_codes"]:
                return {
                    "concept": name,
                    "basis": "line_code_conflicts_with_printed_formula",
                    "prefix_lines_used": 0,
                    "label": cell["fields"]["label"]["text"],
                    "printed_formula_code": formula,
                }
            return None
        if code is None or code not in spec["line_codes"]:
            return None
        for k, text in label_variants(cell):
            if concept_label(text) in aliases:
                basis = "line_code_and_label" if k == 0 else "line_code_and_reconstructed_label"
                return {"concept": name, "basis": basis, "prefix_lines_used": k, "label": text}
        return {
            "concept": name,
            "basis": "line_code_only",
            "prefix_lines_used": 0,
            "label": cell["fields"]["label"]["text"],
        }
    if concept_label(cell["fields"]["label"]["text"]) in aliases:
        return {
            "concept": name,
            "basis": "label_only",
            "prefix_lines_used": 0,
            "label": cell["fields"]["label"]["text"],
        }
    return None


def parse_amount(text):
    """Integer amount from a literal statement value; None when the format is unsupported."""
    value = text.strip()
    negative = value.startswith("(") and value.endswith(")")
    core = value[1:-1].strip() if negative else value
    if core[:1] in {"-", "−"} and len(core) > 1:
        negative, core = True, core[1:]
    if not re.fullmatch(r"\d{1,3}(?:[.,]\d{3})*|\d+", core):
        return None
    if len({c for c in core if c in ".,"}) > 1:
        return None
    amount = int(re.sub(r"[.,]", "", core))
    return -amount if negative else amount
