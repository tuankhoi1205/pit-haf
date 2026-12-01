"""Final protocol runner: gated evidence, frozen prompts and the L0/L1/L2/HAF/A5/A7/D2 arms.

A run covers scheduled samples of one split. Every model request is stored with its raw
response; an identical request inside a run reuses the stored response and the reuse is
recorded. ``replay`` recomputes every sample from the sealed inputs and the stored responses
without calling the model. The test split is refused unless a test-lock file names this
config and prompt hash.
"""

import argparse
import hashlib
import json
import re
import tempfile
from collections import Counter
from pathlib import Path
from typing import Literal

from pydantic import Field

from pit_haf.backtest.contracts import Contract
from pit_haf.data.hub import file_sha
from pit_haf.llm.ollama import OllamaAdapter, OllamaConfig
from pit_haf.research import final_evidence as ev
from pit_haf.research import final_market as transport
from pit_haf.research import final_prompts as prompts
from pit_haf.research import final_protocol
from pit_haf.research import structured_coverage as archive
from pit_haf.research.calendar_audit import output_base

PROFILE = "configs/final_pipeline_v1_0.json"
NAMESPACE = "final-runs"
TEST_LOCK = "configs/final_test_lock.json"
RUN = transport.RUN
decode = transport.decode
dump = transport.dump
LLM_ARMS = (
    "L0_llm_no_retrieval",
    "L1_naive_lexical_rag",
    "D2_ungated_rag",
    "L2_pit_single_agent",
    "HAF_pit_hierarchical",
    "A5_no_verifier",
    "A7_no_statement_tool",
)


class Pin(Contract):
    namespace: str
    run: str
    seal_sha256: str


class CatalogPin(Contract):
    summary: str
    catalog_sha256: str


class Model(Contract):
    runtime: Literal["ollama"]
    name: Literal["qwen3:4b"]
    digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    num_ctx: Literal[4096]
    num_predict: Literal[512]
    temperature: Literal[0]
    seed: Literal[42]
    think: Literal[False]
    max_retries: Literal[0]
    timeout_seconds: float


class Plan(Contract):
    protocol: Literal["final_pipeline_v1.0"]
    final_protocol: str
    final_protocol_sha256: str
    market_panel: Pin
    evidence_registry: Pin
    statement_tool: Pin
    catalogs: list[CatalogPin]
    gate: dict
    retrieval: dict
    model: Model
    arms: list[str]
    max_calls: dict[str, int]
    call_cache: str
    test_split: str
    # Earlier sets stay readable so the evaluator can read their runs; only the current set runs.
    prompt_version: Literal["final_prompts_v1.2", "final_prompts_v1.3", "final_prompts_v1.4"]


def runnable(plan):
    if plan.prompt_version != prompts.PROMPT_VERSION:
        raise ValueError("The config names a prompt set other than the current one")


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def sealed(root, pin):
    folder = output_base(root, pin.namespace) / pin.run
    if not RUN.fullmatch(pin.run) or folder.is_symlink() or folder.resolve() != folder:
        raise ValueError("Invalid pinned run: " + pin.run)
    if file_sha(folder / "integrity.json") != pin.seal_sha256:
        raise ValueError("Pinned run seal differs: " + pin.run)
    if decode((folder / "integrity.json").read_bytes())["files"] != archive.files(folder):
        raise ValueError("Pinned run files differ from their seal: " + pin.run)
    return folder


class Inputs:
    def __init__(self, root, plan):
        if file_sha(root / plan.final_protocol) != plan.final_protocol_sha256:
            raise ValueError("Final protocol checksum differs")
        self.protocol, _ = final_protocol.load(root)
        panel = sealed(root, plan.market_panel)
        self.samples = decode((panel / "samples.json").read_bytes())
        self.bars = ev.load_bars((panel / "bars.csv").read_bytes())
        registry = sealed(root, plan.evidence_registry)
        rows = decode((registry / "evidence.json").read_bytes())
        self.tool = decode((sealed(root, plan.statement_tool) / "lines.json").read_bytes())
        self.pool = ev.Pool(
            root,
            [c.model_dump() for c in plan.catalogs],
            rows,
            set(self.protocol.universe["tickers"]),
            set(plan.gate["news_kinds"]),
            set(plan.gate["report_kinds"]),
        )


def clip(text, limit):
    text = re.sub(r"\s+", " ", text).strip()
    return text if len(text) <= limit else text[: limit - 1] + "…"


def evidence_block(items, plan):
    """Numbered evidence text within the character budget; returns (text, shown items)."""
    budget, lines, shown = plan.retrieval["max_evidence_characters"], [], []
    for item in items:
        line = f"[{item['id']}] {item['header']}: {clip(item['text'], plan.retrieval['max_passage_characters'])}"
        if sum(len(x) + 1 for x in lines) + len(line) > budget:
            break
        lines.append(line)
        shown.append(item)
    return "\n".join(lines), shown


def passage_items(hits, prefix):
    items = []
    for index, hit in enumerate(hits, 1):
        label = (
            f"{hit['kind']} {hit['period']} trang {hit['page']}"
            if hit["family"] == "report"
            else f"tin khả dụng từ {str(hit.get('available_at'))[:10]}"
        )
        items.append(
            {"id": f"{prefix}{index}", "header": label, "text": hit["text"], "source": hit}
        )
    return items


def statement_items(lines):
    if not lines:
        return []
    items = []
    for index, (name, line) in enumerate(sorted(lines["lines"].items()), 1):
        text = f"{name} năm {lines['year']}: {line['value']} {line['unit'] or ''} (mã {line['line_code']}, {line['label']})"
        items.append(
            {
                "id": f"F{index}",
                "header": f"dòng BCTC hợp nhất {lines['year']} trang {line['page']}",
                "text": text,
                "source": {
                    "version_id": lines["version_id"],
                    "page": line["page"],
                    "concept": name,
                },
            }
        )
    return items


def technical_item(summary):
    if not summary["available"]:
        return []

    def pct(x):
        return "không đủ dữ liệu" if x is None else f"{x * 100:.2f}%"

    text = (
        f"giá đóng cửa {summary['close_vnd']} VND; lợi suất 5 phiên {pct(summary['return_5'])}, "
        f"20 phiên {pct(summary['return_20'])}, 60 phiên {pct(summary['return_60'])}; độ lệch chuẩn "
        f"lợi suất ngày 20 phiên {pct(summary['volatility_20'])}; VNINDEX 20 phiên {pct(summary['vnindex_return_20'])}"
    )
    return [
        {
            "id": "T",
            "header": f"tóm tắt giá tới phiên {summary['session']}",
            "text": text,
            "source": summary,
        }
    ]


class Caller:
    """Model calls with in-run reuse of identical requests; replay serves stored results only."""

    def __init__(self, plan, folder, adapter=None, replay_from=None):
        self.plan, self.folder, self.adapter, self.replay_from = plan, folder, adapter, replay_from
        self.results = {}

    def key(self, messages, schema):
        body = {
            "messages": messages,
            "schema": schema.__name__,
            "model": self.plan.model.model_dump(),
        }
        return hashlib.sha256(canonical(body).encode()).hexdigest()[:24]

    def __call__(self, messages, schema):
        key = self.key(messages, schema)
        if key in self.results:
            return key, self.results[key], True
        target = self.folder / "calls" / key
        if self.replay_from is not None:
            stored = self.replay_from / "calls" / key / "result.json"
            if not stored.exists():
                raise ValueError("Replay is missing a stored model response: " + key)
            result = decode(stored.read_bytes())
            if result["status"] == "schema_valid":
                schema.model_validate(result["output"])
        else:
            result = self.adapter.extract(messages, target, schema=schema)
        self.results[key] = result
        return key, result, False


def messages(text):
    return [{"role": "system", "content": prompts.SYSTEM}, {"role": "user", "content": text}]


def check_claims(claims, shown):
    """Deterministic citation and number checks against the evidence actually shown."""
    ids = {item["id"]: item for item in shown}
    rows = []
    for claim in claims:
        cited = [c.strip("[] ") for c in claim["evidence"]]
        valid = bool(cited) and all(c in ids for c in cited)
        numbers = re.findall(r"\d[\d.,]*\d|\d", claim["text"])
        source = " ".join(ids[c]["text"] for c in cited if c in ids)
        digits = re.sub(r"\D", "", source)
        mismatched = [
            n
            for n in numbers
            if len(re.sub(r"\D", "", n)) >= 3 and re.sub(r"\D", "", n) not in digits
        ]
        rows.append({"text": claim["text"], "evidence": cited, "citation_valid": valid,
                     "numbers_not_in_cited_evidence": mismatched})  # fmt: skip
    return rows


class Arms:
    def __init__(self, plan, inputs, caller):
        self.plan, self.inputs, self.caller = plan, inputs, caller

    def task(self, sample):
        return prompts.TASK.format(ticker=sample["ticker"], decision_at=sample["decision_at"])

    def evidence(self, sample):
        ticker, at = sample["ticker"], sample["decision_at"]
        gate = self.plan.gate
        docs = ev.admitted(self.inputs.pool, ticker, at, gate)
        reports = [d for d in docs if d["family"] == "report"]
        news = [d for d in docs if d["family"] == "news"]
        query_r = self.plan.retrieval["report_query"].format(ticker=ticker)
        query_n = self.plan.retrieval["news_query"].format(ticker=ticker)
        pool = self.inputs.pool
        r = self.plan.retrieval
        ungated = ev.admitted(pool, ticker, at, gate, gated=False)
        return {
            "admitted_versions": sorted(d["version_id"] for d in docs),
            "combined": ev.retrieve(
                pool, docs, ticker, query_r + " " + query_n, r["combined_passages"], at
            ),
            "ungated": ev.retrieve(
                pool, ungated, ticker, query_r + " " + query_n, r["combined_passages"], at
            ),
            "reports": ev.retrieve(pool, reports, ticker, query_r, r["report_passages"], at),
            "news": ev.retrieve(pool, news, ticker, query_n, r["news_passages"], at),
            "statement": ev.statement_lines(self.inputs.tool, reports),
            "price": ev.price_summary(
                self.inputs.bars, ticker, "VNINDEX", sample["decision_session"]
            ),
        }

    def call(self, log, arm, text, schema):
        key, result, reused = self.caller(messages(text), schema)
        log.append({"arm": arm, "key": key, "schema": schema.__name__, "reused_in_run": reused,
                    "status": result["status"]})  # fmt: skip
        return result["output"] if result["status"] == "schema_valid" else None

    def decision(self, output, shown, arm, log, extra=None):
        calls = [c for c in log if c["arm"] == arm]
        if output is None:
            outcome = {
                "direction": "ABSTAIN",
                "confidence": None,
                "abstain_reason": "model_failure",
                "claims": [],
            }
        else:
            outcome = {
                k: output[k] for k in ["direction", "confidence", "abstain_reason", "summary"]
            }
            outcome["claims"] = check_claims(output["claims"], shown)
            outcome["inconsistent_abstain_reason"] = (
                output["direction"] != "ABSTAIN" and output["abstain_reason"] != "none"
            )
        return {"arm": arm, **outcome, "calls": len(calls), "new_model_calls": sum(not c["reused_in_run"] for c in calls),
                "evidence_shown": [i["id"] for i in shown], **(extra or {})}  # fmt: skip

    def specialists(self, sample, e, log, arm, with_statement=True):
        task = self.task(sample)
        groups = {
            "fundamental": passage_items(e["reports"], "R") + (statement_items(e["statement"]) if with_statement else []),
            "news": passage_items(e["news"], "N"),
            "technical": technical_item(e["price"]),
        }  # fmt: skip
        findings, shown_all = {}, []
        for role, items in groups.items():
            text, shown = evidence_block(items, self.plan)
            shown_all += shown
            if not shown:
                findings[role] = {
                    "stance": "insufficient",
                    "claims": [],
                    "summary": "không có bằng chứng",
                }
                continue
            out = self.call(
                log,
                arm,
                prompts.SPECIALIST[role].format(task=task, evidence=text),
                prompts.Findings,
            )
            findings[role] = out or {
                "stance": "insufficient",
                "claims": [],
                "summary": "lỗi mô hình",
            }
        return findings, shown_all

    def hierarchical(self, sample, e, log, arm, *, verify=True, with_statement=True):
        task = self.task(sample)
        findings, shown = self.specialists(sample, e, log, arm, with_statement)
        claims = [(role, c) for role, f in findings.items() for c in f["claims"]][:9]
        evidence_text = "\n".join(
            f"[{i['id']}] {i['header']}: {clip(i['text'], self.plan.retrieval['max_passage_characters'])}"
            for i in shown
        )
        listed = "\n".join(f"{n}. ({role}) {c['text']} {' '.join('[' + x.strip('[] ') + ']' for x in c['evidence'])}" for n, (role, c) in enumerate(claims, 1))  # fmt: skip
        verdicts = None
        if verify and claims:
            out = self.call(
                log,
                arm,
                prompts.VERIFY.format(claims=listed, evidence=evidence_text),
                prompts.Verification,
            )
            verdicts = {v["claim"]: v["verdict"] for v in out["verdicts"]} if out else None
            keep = [
                c for n, c in enumerate(claims, 1) if verdicts and verdicts.get(n) == "supported"
            ]
        else:
            keep = claims
        kept = "\n".join(f"- ({role}) {c['text']} {' '.join('[' + x.strip('[] ') + ']' for x in c['evidence'])}" for role, c in keep) or "(không có nhận định được chấp nhận)"  # fmt: skip
        risk = self.call(
            log,
            arm,
            prompts.RISK.format(task=task, claims=kept, evidence=evidence_text),
            prompts.Risk,
        )
        summaries = "\n".join(
            f"- {role}: {f['stance']}; {f['summary']}" for role, f in findings.items()
        )
        risk_text = json.dumps(risk, ensure_ascii=False) if risk else "(lỗi mô hình)"
        out = self.call(log, arm, prompts.SYNTHESIS.format(task=task, findings=summaries + "\n" + kept, risk=risk_text, evidence=evidence_text), prompts.Decision)  # fmt: skip
        extra = {"specialist_stances": {r: f["stance"] for r, f in findings.items()},
                 "specialist_claims": len(claims), "claims_passed_verifier": len(keep) if verify else None,
                 "verifier_verdicts": dict(sorted(Counter(verdicts.values()).items())) if verdicts else None,
                 "risk_level": risk["level"] if risk else None}  # fmt: skip
        return self.decision(out, shown, arm, log, extra)

    def run(self, sample, arms):
        e = self.evidence(sample)
        log, outputs = [], {}
        task = self.task(sample)
        for arm in arms:
            if arm == "Q3_momentum_20":
                r20 = e["price"].get("return_20")
                outputs[arm] = {
                    "arm": arm,
                    "direction": "ABSTAIN" if r20 is None else ("UP" if r20 > 0 else "DOWN"),
                    "calls": 0,
                }
            elif arm == "L0_llm_no_retrieval":
                out = self.call(log, arm, prompts.NO_EVIDENCE.format(task=task), prompts.Decision)
                outputs[arm] = self.decision(out, [], arm, log)
            elif arm in ("L1_naive_lexical_rag", "D2_ungated_rag"):
                hits = e["combined"] if arm.startswith("L1") else e["ungated"]
                text, shown = evidence_block(passage_items(hits, "R"), self.plan)
                out = self.call(
                    log,
                    arm,
                    prompts.DECIDE.format(task=task, evidence=text or "(trống)"),
                    prompts.Decision,
                )
                shown_hits = [i["source"] for i in shown]
                extra = {"future_or_unproven_shown": sum(bool(h["future_or_unproven"]) for h in shown_hits),
                         "passages_shown": len(shown_hits)}  # fmt: skip
                outputs[arm] = self.decision(out, shown, arm, log, extra)
            elif arm == "L2_pit_single_agent":
                items = passage_items(e["reports"], "R") + passage_items(e["news"], "N") + statement_items(e["statement"]) + technical_item(e["price"])  # fmt: skip
                text, shown = evidence_block(items, self.plan)
                report = self.call(
                    log,
                    arm,
                    prompts.ANALYST.format(task=task, evidence=text or "(trống)"),
                    prompts.Findings,
                )
                report_text = json.dumps(report, ensure_ascii=False) if report else "(lỗi mô hình)"
                out = self.call(log, arm, prompts.DECIDE_FROM_REPORT.format(task=task, report=report_text, evidence=text or "(trống)"), prompts.Decision)  # fmt: skip
                outputs[arm] = self.decision(out, shown, arm, log)
            elif arm == "HAF_pit_hierarchical":
                outputs[arm] = self.hierarchical(sample, e, log, arm)
            elif arm == "A5_no_verifier":
                outputs[arm] = self.hierarchical(sample, e, log, arm, verify=False)
            elif arm == "A7_no_statement_tool":
                outputs[arm] = self.hierarchical(sample, e, log, arm, with_statement=False)
            else:
                raise ValueError("Unknown arm: " + arm)
            limit = self.plan.max_calls.get(arm)
            if limit is not None and outputs[arm]["calls"] > limit:
                raise ValueError(f"{arm} exceeded its registered call budget")
        evidence_record = {k: e[k] for k in ["admitted_versions", "statement", "price"]}
        evidence_record["retrieved"] = {k: [{x: h[x] for x in ["version_id", "family", "page", "start", "end", "available_at", "future_or_unproven", "score"]} for h in e[k]] for k in ["combined", "ungated", "reports", "news"]}  # fmt: skip
        return {"sample_id": sample["sample_id"], "ticker": sample["ticker"], "split": sample["split"],
                "decision_at": sample["decision_at"], "evidence": evidence_record, "arms": outputs, "calls": log}  # fmt: skip


def select(inputs, split, months=None, tickers=None, limit=None):
    rows = [s for s in inputs.samples if s["split"] == split and s["label_status"] == "available"]
    if months:
        rows = [s for s in rows if s["month"] in months]
    if tickers:
        rows = [s for s in rows if s["ticker"] in tickers]
    rows.sort(key=lambda s: (s["month"], s["ticker"]))
    rows = rows[:limit] if limit else rows
    # Arms never see outcomes: keep only the schedule fields of each sample.
    keep = ["sample_id", "ticker", "month", "split", "decision_session", "decision_at"]
    return [{k: s[k] for k in keep} for s in rows]


def code_paths():
    return {
        "code/final_pipeline.py": Path(__file__),
        "code/final_evidence.py": Path(ev.__file__),
        "code/final_prompts.py": Path(prompts.__file__),
    }


def manifest_for(raw, plan, selection, test_fixture):
    return {
        "protocol": plan.protocol,
        "run_kind": "test_fixture" if test_fixture else "final_arms_run",
        "plan_sha256": hashlib.sha256(raw).hexdigest(),
        "prompt_sha256": hashlib.sha256(canonical(prompts.texts()).encode()).hexdigest(),
        "selection": selection,
        "code_hashes": {n: file_sha(p) for n, p in code_paths().items()},
        "label_directions_read": False,
        "sample_filter": "label_status == available (window complete, no ex-date); the label value is never read",
        "research_result": False,
    }


def guard_test(root, raw, split):
    if split != "test":
        return
    lock = root / TEST_LOCK
    if not lock.exists():
        raise ValueError("Test split is locked: no test-lock file")
    expected = {"config_sha256": hashlib.sha256(raw).hexdigest(),
                "prompt_sha256": hashlib.sha256(canonical(prompts.texts()).encode()).hexdigest()}  # fmt: skip
    if {k: decode(lock.read_bytes()).get(k) for k in expected} != expected:
        raise ValueError("Test lock does not name this config and prompt set")


def execute(folder, plan, inputs, caller, samples, arms):
    arm_runner = Arms(plan, inputs, caller)
    (folder / "samples").mkdir(exist_ok=True)
    summary = Counter()
    for sample in samples:
        result = arm_runner.run(sample, arms)
        dump(folder / "samples" / (sample["sample_id"].replace(":", "_") + ".json"), result)
        for arm, out in result["arms"].items():
            summary[f"{arm}:{out['direction']}"] += 1
    return {"samples": len(samples), "directions": dict(sorted(summary.items())),
            "model_calls_issued": len(caller.results)}  # fmt: skip


def build(root, split, *, months=None, tickers=None, limit=None, arms=None, config_bytes=None,
          adapter=None, test_fixture=False):  # fmt: skip
    root = root.resolve()
    raw = config_bytes if config_bytes is not None else (root / PROFILE).read_bytes()
    plan = Plan.model_validate_json(raw)
    runnable(plan)
    guard_test(root, raw, split)
    if adapter is not None and not test_fixture:
        raise ValueError("An injected model adapter requires an explicit test fixture")
    inputs = Inputs(root, plan)
    folder = transport.new_folder(root, NAMESPACE)
    (folder / "plan.json").write_bytes(raw)
    if adapter is None:
        adapter = OllamaAdapter(OllamaConfig(model=plan.model.name, num_ctx=plan.model.num_ctx,
                                             num_predict=plan.model.num_predict, max_retries=0,
                                             timeout_seconds=plan.model.timeout_seconds))  # fmt: skip
        inspection = adapter.inspect(folder / "model")
        if inspection["digest"].removeprefix("sha256:") != plan.model.digest:
            raise ValueError("Installed model digest differs from the pinned digest; run stopped")
    arms = arms or plan.arms
    samples = select(inputs, split, months, tickers, limit)
    selection = {"split": split, "months": months, "tickers": tickers, "limit": limit, "arms": arms,
                 "sample_ids": [s["sample_id"] for s in samples]}  # fmt: skip
    caller = Caller(plan, folder, adapter)
    summary = execute(folder, plan, inputs, caller, samples, arms)
    dump(folder / "summary.json", summary)
    for name, path in code_paths().items():
        (folder / name).parent.mkdir(exist_ok=True)
        (folder / name).write_bytes(path.read_bytes())
    (folder / "prompts.json").write_bytes(
        (json.dumps(prompts.texts(), ensure_ascii=False, indent=2) + "\n").encode()
    )
    dump(folder / "manifest.json", manifest_for(raw, plan, selection, test_fixture))
    archive.seal(folder)
    return folder, summary


def replay(root, folder, *, test_fixture=False):
    root, folder = root.resolve(), Path(folder).absolute()
    if folder.parent != output_base(root, NAMESPACE) or not RUN.fullmatch(folder.name):
        raise ValueError("Invalid final run locator")
    recorded = decode((folder / "integrity.json").read_bytes())["files"]
    if recorded != archive.files(folder):
        raise ValueError("Final run archive hash differs")
    raw = (folder / "plan.json").read_bytes()
    plan = Plan.model_validate_json(raw)
    manifest = decode((folder / "manifest.json").read_bytes())
    selection = manifest["selection"]
    if manifest != manifest_for(raw, plan, selection, test_fixture):
        raise ValueError("Final run code, prompt or plan binding differs")
    inputs = Inputs(root, plan)
    wanted = set(selection["sample_ids"])
    keep = ["sample_id", "ticker", "month", "split", "decision_session", "decision_at"]
    samples = [{k: s[k] for k in keep} for s in inputs.samples if s["sample_id"] in wanted]
    samples.sort(key=lambda s: (s["month"], s["ticker"]))
    base = output_base(root, NAMESPACE + "-replay-tmp")
    base.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=base) as scratch:
        scratch = Path(scratch)
        caller = Caller(plan, scratch, replay_from=folder)
        summary = execute(scratch, plan, inputs, caller, samples, selection["arms"])
        for path in sorted((scratch / "samples").glob("*.json")):
            if file_sha(path) != recorded.get("samples/" + path.name):
                raise ValueError("Recomputed sample differs: " + path.name)
        if summary != decode((folder / "summary.json").read_bytes()):
            raise ValueError("Recomputed run summary differs")
    return summary


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--root", type=Path, default=Path("."))
    group = cli.add_mutually_exclusive_group(required=True)
    group.add_argument("--split", choices=["development", "validation", "test"])
    group.add_argument("--replay", type=Path)
    cli.add_argument("--months", default="")
    cli.add_argument("--tickers", default="")
    cli.add_argument("--limit", type=int)
    cli.add_argument("--arms", default="")
    args = cli.parse_args()
    if args.replay:
        print(
            json.dumps(
                {"path": str(args.replay), **replay(args.root, args.replay)}, ensure_ascii=False
            )
        )
        return
    split = lambda s: [x for x in s.split(",") if x] or None  # noqa: E731
    folder, summary = build(args.root, args.split, months=split(args.months), tickers=split(args.tickers),
                            limit=args.limit, arms=split(args.arms))  # fmt: skip
    print(json.dumps({"path": str(folder), **summary}, ensure_ascii=False))


if __name__ == "__main__":
    main()
