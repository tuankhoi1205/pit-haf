"""Exploratory third clean-up step: thousands written the English way, from stored runs only.

The statement tool shows amounts in full (11.793.095.479.543 VND) and the model shortens them. It
often writes 11,793 tỷ, which in Vietnamese is about 11.8 tỷ, a thousand times too small. The digit
checks compare digits alone, so they never see it.

``rewrite`` turns 11,793 into 11.793 only when a cited line (after the clean-up and repair of
``final_citation_repair``) writes the number with dots and no cited line writes it with the comma, and
the unit is not itself in thousands (33,853 nghìn tỷ).
Nothing else in the claim changes.

``--sheet`` counts and writes the blind items in the namespace and format of the citation repair, so
its ``--labels`` and ``--evaluate`` steps, with the same rule, finish the experiment.
"""

import argparse
import json
import random
import re
from collections import Counter
from pathlib import Path

from pit_haf.data.hub import file_sha
from pit_haf.research import final_citation_repair as cr
from pit_haf.research import final_claim_labels as cl
from pit_haf.research import final_market as transport

SEED = 20261226
# "33,853 nghìn tỷ" is already right: there the comma is the Vietnamese decimal mark. The sealed
# sheet 20261224T073047Z-6a2f3fbf was made before this exception and changed four such claims.
ENGLISH = re.compile(r"(?<![\d.,])\d{1,3}(?:,\d{3})+(?![\d,]|\.\d|\s*(?:nghìn|ngàn))")
dump = transport.dump


def rewrite(claim, cited_lines):
    """The claim with thousands commas turned into dots where the cited lines settle the reading."""
    numbers = [n for line in cited_lines for n in cr.NUMBER.findall(line)]

    def dotted(match):
        written, native = match.group(), match.group().replace(",", ".")
        known = any(n == native or n.startswith(native + ".") for n in numbers)
        return native if known and written not in numbers else written

    return ENGLISH.sub(dotted, claim)


def changed(claims):
    """Claims with a rewritten number; ``claims`` come from ``final_citation_repair.read_runs``."""
    out = []
    for c in claims:
        text = rewrite(c["claim"], [c["lines"][i] for i in c["after"] if i in c["lines"]])
        if text != c["claim"]:
            out.append({**c, "rewritten": text})
    return out


def counts(claims, found):
    total = Counter((c["variant"], c["arm"]) for c in claims)
    hits = Counter((c["variant"], c["arm"]) for c in found)
    return {":".join(k): {"claims": n, "rewritten": hits[k]} for k, n in sorted(total.items())}


def sheet_items(found):
    """Two blind items per rewritten claim of the labelled arms, both with the same evidence."""
    merged = {}
    for c in found:
        if c["arm"] not in cr.LABELLED_ARMS:
            continue
        cited = cr.cited_text(c["after"], c["lines"])
        for version, text in zip(cr.VERSIONS, (c["claim"], c["rewritten"]), strict=True):
            item = merged.setdefault((c["sample_id"], text, cited), {
                **{k: c[k] for k in ("sample_id", "ticker", "decision_at")}, "claim": text,
                "original": c["claim"], "cited_evidence": cited, "uses": []})  # fmt: skip
            item["uses"].append([c["variant"], c["arm"], c["place"], version])
    items = [merged[k] for k in sorted(merged)]
    random.Random(SEED).shuffle(items)
    return [{**i, "item_id": f"S{n:03d}"} for n, i in enumerate(items, 1)]


def sheet(root, run_ids):
    root = root.resolve()
    claims, seals = cr.read_runs(root, run_ids)
    found = changed(claims)
    items = sheet_items(found)
    result = {"arms": counts(claims, found), "items": len(items)}
    out = transport.new_folder(root, cr.NAMESPACE)
    (out / "sheet.csv").write_bytes(cl.sheet_csv(items))
    dump(out / "key.json", {i["item_id"]: {"sample_id": i["sample_id"], "uses": i["uses"]} for i in items})  # fmt: skip
    dump(out / "parts.json", cr.halves([{**i, "claim": i["original"]} for i in items]))
    dump(out / "result.json", result)
    cr.close(out, "sheet", runs=seals, kind="number_format", sheet_code_sha256=file_sha(Path(__file__)))  # fmt: skip
    return out, result


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--root", type=Path, default=Path("."))
    cli.add_argument("--sheet", metavar="RUNS", required=True, help="comma-separated sealed runs")
    args = cli.parse_args()
    folder, result = sheet(args.root, [r for r in args.sheet.split(",") if r])
    print(json.dumps({"path": str(folder), **result}, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
