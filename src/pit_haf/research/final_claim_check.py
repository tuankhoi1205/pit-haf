"""Proposal P3 of doc 69, narrow form: can a local model tell which claims lack support?

The pipeline's own check compares only digits: it misses claims whose numbers are right but whose
meaning is not in the cited evidence. Here a local model reads one claim and its cited evidence
lines, the same text the RQ3 labellers read, and gives one of the four rubric labels. A claim is
flagged when the model says ``contradicted`` or ``insufficient``.

Three steps, each a sealed run:

- ``--controls``: 30 unlabelled HAF claims of development runs, each also with evidence of
  another ticker (``swap``) and, where possible, with its direction word reversed (``flip``).
  Those two are unsupported by construction. Both candidate prompts answer all of them.
- ``--sheet <controls run>``: the prompt that separates the controls better reads the 98 sheet
  items once. This step never opens a label file.
- ``--evaluate <sheet run>``: flags against the RQ3 labels, next to the digit check.

The reference labels are AI labels (doc 64), not human labels, and the design came after the test
results were read: exploratory, never a registered endpoint.
"""

import argparse
import csv
import hashlib
import io
import json
import random
import re
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from pit_haf.backtest.contracts import Contract
from pit_haf.data.hub import file_sha
from pit_haf.llm.ollama import OllamaAdapter, OllamaConfig
from pit_haf.research import final_claim_labels as cl
from pit_haf.research import final_evaluation as fe
from pit_haf.research import final_market as transport
from pit_haf.research import final_pipeline as fp
from pit_haf.research import structured_coverage as archive
from pit_haf.research.calendar_audit import output_base

PROFILE = "configs/final_claim_check_v1_0.json"
NAMESPACE = "final-claim-checks"
EVALUATIONS = "final-claim-check-evaluations"
STATUS = "exploratory_post_hoc_not_a_registered_endpoint"
UNSUPPORTED = ("contradicted", "insufficient")
CONSTRUCTED = ("swap", "flip")
decode = transport.decode
dump = transport.dump


class CheckModel(Contract):
    name: str
    digest: str
    server_version: str
    num_ctx: Literal[4096]
    num_predict: int
    timeout_seconds: float


class Controls(Contract):
    runs: list[fp.Pin]
    arm: str
    claims: int
    seed: int


class Statistics(Contract):
    resamples: int
    seed: int


class Plan(Contract):
    protocol: Literal["final_claim_check_v1.0"]
    claim_sheet: fp.Pin
    claim_scores: fp.Pin
    label_source: str
    model: CheckModel
    controls: Controls
    prompt_candidates: list[Literal["direct", "parts"]]
    statistics: Statistics


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


Label = Literal["supported", "contradicted", "insufficient", "not_factual"]


# Field order is generation order: the quote and the comparison come before the verdict.
class Direct(Strict):
    quote: str = Field(max_length=200)
    difference: str = Field(max_length=160)
    verdict: Label


class Part(Strict):
    fact: str = Field(max_length=100)
    quote: str = Field(max_length=120)
    status: Literal["stated", "different", "missing"]


class Parts(Strict):
    parts: list[Part] = Field(min_length=1, max_length=3)
    verdict: Label


RULES = """Bạn kiểm tra một NHẬN ĐỊNH có được BẰNG CHỨNG nói đúng hay không.
Chỉ dùng BẰNG CHỨNG bên dưới, không dùng hiểu biết bên ngoài. Không đánh giá nhận định hay hay dở.

Bốn kết luận:
- supported: bằng chứng nói đúng nhận định, kể cả chủ thể, chiều tăng giảm, con số, đơn vị và kỳ.
- contradicted: bằng chứng nói khác đi ở ít nhất một phần của nhận định.
- insufficient: có phần của nhận định mà bằng chứng không nói, kể cả khi phần còn lại đúng.
- not_factual: nhận định chỉ là ý kiến hoặc dự báo, không có sự kiện nào kiểm được.

Kế hoạch hoặc mục tiêu của doanh nghiệp là sự kiện kiểm được. Nhận định vừa có sự kiện vừa có ý
kiến thì chỉ xét phần sự kiện. Diễn đạt khác chữ nhưng cùng nghĩa vẫn là supported."""

ANSWERS = {
    "direct": """Trả JSON theo thứ tự:
- quote: đoạn trong bằng chứng gần nhất với nhận định, chép nguyên văn, tối đa 200 ký tự.
- difference: nhận định nói khác hoặc nói thêm gì so với bằng chứng, tối đa 160 ký tự; nếu không
  có thì ghi "không".
- verdict: supported, contradicted, insufficient hoặc not_factual.""",
    "parts": """Trả JSON theo thứ tự:
- parts: tách nhận định thành 1 đến 3 sự kiện. Mỗi sự kiện gồm fact (tối đa 100 ký tự), quote (đoạn
  bằng chứng nói về nó, chép nguyên văn, tối đa 120 ký tự, để trống nếu không có) và status: stated
  (bằng chứng nói đúng), different (bằng chứng nói khác), missing (bằng chứng không nói).
- verdict: contradicted nếu có phần different; nếu không, insufficient nếu có phần missing; nếu
  mọi phần đều stated thì supported; not_factual nếu không có sự kiện nào kiểm được.""",
}
SCHEMAS = {"direct": Direct, "parts": Parts}


def messages(prompt, item):
    return [
        {"role": "system", "content": f"{RULES}\n\n{ANSWERS[prompt]}"},
        {
            "role": "user",
            "content": f"Mã cổ phiếu: {item['ticker']}\nNgày ra quyết định: {item['decision_at'][:10]}\n\n"
            f"NHẬN ĐỊNH:\n{item['claim']}\n\nBẰNG CHỨNG:\n{item['cited_evidence']}\n\nTrả JSON.",
        },
    ]


def prompt_sha():
    texts = [RULES, ANSWERS, {k: v.model_json_schema() for k, v in SCHEMAS.items()}]
    raw = json.dumps([*texts, messages("direct", dict.fromkeys(
        ("ticker", "decision_at", "claim", "cited_evidence"), "x"))[1]], ensure_ascii=False)  # fmt: skip
    return hashlib.sha256(raw.encode()).hexdigest()


def flip(text):
    """The claim with its direction word reversed; None unless it speaks of one direction only."""
    rises, falls = (re.search(w, text, re.IGNORECASE) for w in (r"\btăng\b", r"\bgiảm\b(?! thiểu)"))
    if bool(rises) == bool(falls):
        return None
    pairs = (("tăng trưởng", "suy giảm"), ("tăng", "giảm")) if rises else (("giảm", "tăng"),)
    for old, new in pairs:
        text = re.sub(rf"\b{old}\b", new, text)
        text = re.sub(rf"\b{old.capitalize()}\b", new.capitalize(), text)
    return text


def control_items(claims, n, seed):
    """``n`` drawn claims, each also with another ticker's evidence and, if possible, flipped."""
    pool = sorted({c["claim"]: c for c in claims}.values(), key=lambda c: (c["sample_id"], c["claim"]))  # fmt: skip
    random.Random(seed).shuffle(pool)
    drawn, items = pool[:n], []
    for i, c in enumerate(drawn):
        name = f"D{i + 1:03d}"
        base = {k: c[k] for k in ("ticker", "decision_at", "claim", "cited_evidence")}
        items.append({"item_id": name + "-original", "kind": "original", **base})
        other = next((o for o in drawn[i + 1 :] + drawn[:i] if o["ticker"] != c["ticker"]), None)
        if other is not None:
            items.append({"item_id": name + "-swap", "kind": "swap", **base,
                          "cited_evidence": other["cited_evidence"]})  # fmt: skip
        reverse = flip(c["claim"])
        if reverse is not None:
            items.append({"item_id": name + "-flip", "kind": "flip", **base, "claim": reverse})
    return items


def load(root, raw=None):
    raw = raw if raw is not None else (root / PROFILE).read_bytes()
    return Plan.model_validate_json(raw), raw


def pinned(root, pin):
    folder = output_base(root, pin.namespace) / pin.run
    if not transport.RUN.fullmatch(pin.run) or folder.resolve() != folder:
        raise ValueError("Invalid run ID")
    if file_sha(folder / "integrity.json") != pin.seal_sha256:
        raise ValueError("A pinned run has another seal: " + pin.run)
    if decode((folder / "integrity.json").read_bytes())["files"] != archive.files(folder):
        raise ValueError("A pinned run differs from its seal: " + pin.run)
    return folder


def development_claims(root, plan):
    claims = []
    for pin in plan.controls.runs:
        folder = pinned(root, pin)
        for path in sorted((folder / "samples").glob("*.json")):
            result = decode(path.read_bytes())
            if result["split"] != "development":
                raise ValueError("Controls come only from development runs")
            arm = plan.controls.arm
            lines = cl.evidence_lines(cl.decision_request(folder, result, arm))
            for claim in result["arms"][arm].get("claims", []):
                if claim["citation_valid"] and all(c in lines for c in claim["evidence"]):
                    claims.append({"sample_id": result["sample_id"], "ticker": result["ticker"],
                                   "decision_at": result["decision_at"], "claim": claim["text"],
                                   "cited_evidence": "\n".join(f"[{c}] {lines[c]}" for c in claim["evidence"])})  # fmt: skip
    return claims


def sheet_items(folder):
    """The sheet's own text; its label and note columns are empty and dropped."""
    rows = csv.DictReader(io.StringIO((folder / "sheet.csv").read_bytes().decode("utf-8-sig")))
    keep = ("item_id", "ticker", "decision_at", "claim", "cited_evidence")
    return [{"kind": "sheet", **{k: r[k] for k in keep}} for r in rows]


def model_adapter(plan, base_url):
    m = plan.model
    return OllamaAdapter(OllamaConfig(base_url=base_url, model=m.name, num_ctx=m.num_ctx,
                                      num_predict=m.num_predict, max_retries=0,
                                      timeout_seconds=m.timeout_seconds))  # fmt: skip


def ask(folder, items, prompt, adapter):
    """One call per item; a failed call has no verdict and is never repeated."""
    answers = {}
    for item in items:
        result = adapter.extract(messages(prompt, item), folder / "calls" / f"{prompt}-{item['item_id']}",
                                 schema=SCHEMAS[prompt])  # fmt: skip
        answers[item["item_id"]] = result["output"]
    return answers


def flagged(answer):
    """True when the model says the evidence does not carry the claim; a failure flags nothing."""
    return answer is not None and answer["verdict"] in UNSUPPORTED


def control_score(items, answers):
    """Flag rate per kind; the score is the mean over constructed kinds minus the originals'."""
    rates = {}
    for kind in ("original", *CONSTRUCTED):
        flags = [flagged(answers[i["item_id"]]) for i in items if i["kind"] == kind]
        rates[kind] = {"items": len(flags), "flag_rate": sum(flags) / len(flags) if flags else None}
    made = [rates[k]["flag_rate"] for k in CONSTRUCTED if rates[k]["items"]]
    original = rates["original"]["flag_rate"]
    score = sum(made) / len(made) - original if made and original is not None else None
    return {"rates": rates, "failed_calls": sum(a is None for a in answers.values()), "score": score}  # fmt: skip


def choose(scores, candidates):
    """Best control score; a tie keeps the candidate listed first."""
    return max(candidates, key=lambda p: (scores[p]["score"], -candidates.index(p)))


def execute(root, step, items, prompts, plan, raw, base_url, adapter=None, extra=None):
    adapter = adapter or model_adapter(plan, base_url)
    folder = transport.new_folder(root, NAMESPACE)
    seen = adapter.inspect(folder / "model")
    if (seen["digest"].removeprefix("sha256:"), seen["server_version"]) != (
        plan.model.digest, plan.model.server_version):  # fmt: skip
        raise ValueError("The local server has another model or version than the plan")
    (folder / "plan.json").write_bytes(raw)
    dump(folder / "items.json", items)
    answers = {p: ask(folder, items, p, adapter) for p in prompts}
    dump(folder / "answers.json", answers)
    result = {"step": step, "items": len(items), **(extra or {})}
    if step == "controls":
        result["scores"] = {p: control_score(items, answers[p]) for p in prompts}
        result["chosen_prompt"] = choose(result["scores"], plan.prompt_candidates)
    else:
        result["failed_calls"] = sum(a is None for a in answers[prompts[0]].values())
    dump(folder / "result.json", result)
    dump(folder / "manifest.json", {"step": step, "plan_sha256": hashlib.sha256(raw).hexdigest(),
                                    "prompt_sha256": prompt_sha(), "code_sha256": file_sha(Path(__file__)),
                                    "status": STATUS})  # fmt: skip
    archive.seal(folder)
    return folder, result


def finished(root, run_id, step, raw):
    """A sealed run of this module made with the same plan and prompts, its answers re-read."""
    folder = output_base(root, NAMESPACE) / run_id
    if not transport.RUN.fullmatch(run_id) or folder.resolve() != folder:
        raise ValueError("Invalid claim check run")
    if decode((folder / "integrity.json").read_bytes())["files"] != archive.files(folder):
        raise ValueError("Claim check files differ from their seal")
    manifest = decode((folder / "manifest.json").read_bytes())
    if (manifest["step"], manifest["plan_sha256"], manifest["prompt_sha256"]) != (
        step, hashlib.sha256(raw).hexdigest(), prompt_sha()):  # fmt: skip
        raise ValueError("The run is another step, or used another plan or prompt set")
    items = decode((folder / "items.json").read_bytes())
    answers = decode((folder / "answers.json").read_bytes())
    for prompt, given in answers.items():
        for item in items:
            call = folder / "calls" / f"{prompt}-{item['item_id']}"
            sent = decode((call / "attempt-01/request.json").read_bytes())["messages"]
            if sent != messages(prompt, item):
                raise ValueError("A stored request differs from its item: " + item["item_id"])
            content = call / "attempt-01/content.txt"
            stored = decode((call / "result.json").read_bytes())["output"]
            if stored is not None:
                stored = SCHEMAS[prompt].model_validate_json(content.read_bytes()).model_dump()
            if stored != given[item["item_id"]]:
                raise ValueError("A stored answer differs from its call: " + item["item_id"])
    return folder, items, answers, decode((folder / "result.json").read_bytes())


def controls(root, base_url, adapter=None):
    root = root.resolve()
    plan, raw = load(root)
    items = control_items(development_claims(root, plan), plan.controls.claims, plan.controls.seed)
    return execute(root, "controls", items, plan.prompt_candidates, plan, raw, base_url, adapter)


def sheet(root, controls_run, base_url, adapter=None):
    root = root.resolve()
    plan, raw = load(root)
    chosen = finished(root, controls_run, "controls", raw)[3]["chosen_prompt"]
    for path in sorted(output_base(root, NAMESPACE).glob("*/manifest.json")):
        if decode(path.read_bytes())["step"] == "sheet":
            raise ValueError(
                "The sheet is read once; a sealed sheet run exists: " + path.parent.name
            )
    items = sheet_items(pinned(root, plan.claim_sheet))
    return execute(root, "sheet", items, [chosen], plan, raw, base_url, adapter,
                   {"controls_run": controls_run, "prompt": chosen})  # fmt: skip


def digit_flags(root, sheet_folder, items):
    """The pipeline's stored digit check of every sheet item, matched on sample, text and IDs."""
    plan, _ = cl.load(root)
    key = decode((sheet_folder / "key.json").read_bytes())
    runs = decode((sheet_folder / "manifest.json").read_bytes())["runs"]
    results, _, seals = cl.run_results(root, plan, list(runs))
    if seals != runs:
        raise ValueError("A test run has another seal than when the sheet was made")
    flags = {}
    for item in items:
        entry = key[item["item_id"]]
        cited = list(cl.evidence_lines("BẰNG CHỨNG:\n" + item["cited_evidence"]))
        found = [c for a in entry["arms"] for c in results[entry["sample_id"]]["arms"][a]["claims"]
                 if c["text"] == item["claim"] and sorted(set(c["evidence"])) == sorted(cited)]  # fmt: skip
        if not found:
            raise ValueError("A sheet item has no claim in its run: " + item["item_id"])
        flags[item["item_id"]] = bool(found[0]["numbers_not_in_cited_evidence"])
    return flags


def detection(rows, name):
    """How well flag ``name`` finds unsupported claims, and what dropping flagged claims leaves."""
    bad = [r["flags"][name] for r in rows if r["unsupported"]]
    good = [r["flags"][name] for r in rows if not r["unsupported"]]
    kept = len(rows) - sum(bad) - sum(good)
    recall = sum(bad) / len(bad) if bad else None
    false = sum(good) / len(good) if good else None
    return {
        "flagged": sum(bad) + sum(good),
        "unsupported_found": sum(bad),
        "supported_flagged": sum(good),
        "recall": recall,
        "false_flag_rate": false,
        "youden": None if recall is None or false is None else recall - false,
        "kept": kept,
        "unsupported_share_kept": (len(bad) - sum(bad)) / kept if kept else None,
    }


def youden(name, minus=None):
    def statistic(rows):
        values = [detection(rows, n)["youden"] for n in (name, minus) if n is not None]
        return None if None in values else values[0] - sum(values[1:])

    return statistic


def analyse(rows, *, resamples, seed):
    """rows: month, unsupported, flags {model, digits, either}."""
    boot = {"resamples": resamples, "seed": seed}
    missed = [r for r in rows if r["unsupported"] and not r["flags"]["digits"]]
    low = {
        "model_youden": fe.bootstrap(rows, youden("model"), **boot),
        "model_minus_digits_youden": fe.bootstrap(rows, youden("model", "digits"), **boot),
    }
    signal, better = ((v["low"] or 0) > 0 for v in low.values())
    return {
        "items": len(rows),
        "unsupported": sum(r["unsupported"] for r in rows),
        "unsupported_share": sum(r["unsupported"] for r in rows) / len(rows),
        "detection": {n: detection(rows, n) for n in ("model", "digits", "either")},
        "found_among_missed_by_digits": {"found": sum(r["flags"]["model"] for r in missed),
                                         "of": len(missed)},
        **low,
        "conclusion": "useful" if signal and better else "signal_only" if signal else "no_signal",
    }  # fmt: skip


def evaluate(root, sheet_run):
    root = root.resolve()
    plan, raw = load(root)
    folder, items, answers, made = finished(root, sheet_run, "sheet", raw)
    answers = answers[made["prompt"]]
    sheet_folder, scores = pinned(root, plan.claim_sheet), pinned(root, plan.claim_scores)
    if decode((scores / "manifest.json").read_bytes())["sheets_run"] != plan.claim_sheet.run:
        raise ValueError("The labels belong to another sheet")
    labels_plan, _ = cl.load(root)
    key = decode((sheet_folder / "key.json").read_bytes())
    labels = cl.read_labels((scores / "labels.csv").read_bytes(), key, labels_plan.labels)
    months = {s["sample_id"]: s["month"] for s in cl.panel_samples(root, labels_plan)}
    digits = digit_flags(root, sheet_folder, items)
    rows = []
    for item in items:
        name = item["item_id"]
        if labels[name] == "not_factual":
            continue
        model = flagged(answers[name])
        rows.append({"item_id": name, "month": months[key[name]["sample_id"]], "label": labels[name],
                     "verdict": answers[name] and answers[name]["verdict"],
                     "unsupported": labels[name] in UNSUPPORTED,
                     "flags": {"model": model, "digits": digits[name], "either": model or digits[name]}})  # fmt: skip
    table = cl._count(f"{r['label']} -> {r['verdict']}" for r in rows)
    result = {
        "status": STATUS,
        "label_source": plan.label_source,
        "sheet_run": sheet_run,
        "prompt": made["prompt"],
        "failed_calls": made["failed_calls"],
        "label_to_verdict": dict(sorted(table.items())),
        **analyse(rows, **plan.statistics.model_dump()),
    }
    out = transport.new_folder(root, EVALUATIONS)
    dump(out / "evaluation.json", result)
    dump(out / "rows.json", rows)
    (out / "plan.json").write_bytes(raw)
    dump(out / "manifest.json", {"sheet_run": sheet_run, "seal_sha256": file_sha(folder / "integrity.json"),
                                 "code_sha256": file_sha(Path(__file__))})  # fmt: skip
    archive.seal(out)
    return out, result


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--root", type=Path, default=Path("."))
    cli.add_argument("--ollama-url", default="http://127.0.0.1:11435")
    step = cli.add_mutually_exclusive_group(required=True)
    step.add_argument("--controls", action="store_true")
    step.add_argument("--sheet", metavar="CONTROLS_RUN")
    step.add_argument("--evaluate", metavar="SHEET_RUN")
    args = cli.parse_args()
    if args.controls:
        folder, result = controls(args.root, args.ollama_url)
    elif args.sheet:
        folder, result = sheet(args.root, args.sheet, args.ollama_url)
    else:
        folder, result = evaluate(args.root, args.evaluate)
    print(json.dumps({"path": str(folder), **result}, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
