"""Read-only view of the locked HAF runs: which run answered what, from which evidence.

``configs/final_view_v1_0.json`` pins two sealed evaluations. Each names its runs and their seals,
so every file shown is checked against a seal before it is read; nothing is recomputed, no model
is called and nothing is written. Metrics are the evaluation's own numbers.
"""

import json
import re

from pit_haf.llm.ollama import sha256
from pit_haf.research import final_citation_repair as cr
from pit_haf.research import final_claim_labels as cl
from pit_haf.research import final_evaluation as fe
from pit_haf.research import final_number_check as nc
from pit_haf.research import final_pipeline as fp

CONFIG = "configs/final_view_v1_0.json"
EVALUATIONS = "outputs/final-evaluations-v11"
RUNS = "outputs/final-runs"
ARM = "HAF_pit_hierarchical"
ROLES = {"chuyên gia cơ bản": "fundamental", "chuyên gia tin tức": "news", "chuyên gia kỹ thuật": "technical"}  # fmt: skip
RUN_ID = re.compile(r"\d{8}T\d{6}Z-[0-9a-f]{8}")
METRICS = ("samples", "coverage", "balanced_accuracy", "macro_f1", "claims", "citation_validity", "future_exposure_rate")  # fmt: skip


class Sealed:
    """A run folder whose files are checked against its seal one by one, as they are read."""

    def __init__(self, folder, seal):
        raw = (folder / "integrity.json").read_bytes()
        if sha256(raw) != seal:
            raise ValueError("Niêm phong của lượt chạy đã thay đổi: " + folder.name)
        self.folder, self.files = folder, json.loads(raw)["files"]

    def json(self, name):
        raw = (self.folder / name).read_bytes()
        if self.files.get(name) != sha256(raw):
            raise ValueError(f"Tệp khác với niêm phong: {self.folder.name}/{name}")
        return json.loads(raw)


def pinned(root, set_id):
    """(set entry, sealed evaluation) of one configured set."""
    config = json.loads((root / CONFIG).read_text(encoding="utf-8"))
    entry = next((s for s in config["sets"] if s["id"] == set_id), None)
    if entry is None or not RUN_ID.fullmatch(entry["evaluation"]["run"]):
        raise FileNotFoundError(set_id)
    pin = entry["evaluation"]
    return entry, Sealed(root / EVALUATIONS / pin["run"], pin["seal_sha256"])


def sets(root):
    """The configured sets, with ``available`` false where this machine lacks the local results."""
    config = json.loads((root / CONFIG).read_text(encoding="utf-8"))
    return [{"id": s["id"], "title": s["title"],
             "available": (root / EVALUATIONS / s["evaluation"]["run"] / "integrity.json").is_file()}
            for s in config["sets"]]  # fmt: skip


def split_runs(root, evaluation, split):
    """The evaluation's sealed runs of one split, with their manifests."""
    out = []
    for run_id, seal in evaluation.json("manifest.json")["runs"].items():
        if not RUN_ID.fullmatch(run_id):
            raise ValueError("Mã lượt chạy không hợp lệ")
        run = Sealed(root / RUNS / run_id, seal)
        manifest = run.json("manifest.json")
        if manifest["selection"]["split"] == split:
            out.append((run, manifest))
    return out


def sample_name(sample_id):
    return "samples/" + sample_id.replace(":", "_") + ".json"


def panel_labels(root, run):
    folder = fp.sealed(root, fe.run_panel(run.folder))
    return {s["sample_id"]: s for s in json.loads((folder / "samples.json").read_bytes())}


def outcome(direction, label):
    return None if direction == "ABSTAIN" else direction == label


def board(root, set_id, split):
    """HAF's answer and the real outcome of every sample, plus the evaluation's metrics."""
    root = root.resolve()
    entry, evaluation = pinned(root, set_id)
    runs = split_runs(root, evaluation, split)
    if not runs:
        raise FileNotFoundError(split)
    labels, rows = panel_labels(root, runs[0][0]), []
    for run, manifest in runs:
        for sample_id in manifest["selection"]["sample_ids"]:
            haf, truth = run.json(sample_name(sample_id))["arms"][ARM], labels[sample_id]
            rows.append({"sample_id": sample_id, "ticker": truth["ticker"], "month": truth["month"],
                         "direction": haf["direction"], "label": truth["label"],
                         "correct": outcome(haf["direction"], truth["label"])})  # fmt: skip
    result = evaluation.json("evaluation.json")
    part = result["primary_v1_0"]["splits"][split]
    portfolio = result["splits"][split]["portfolio"]["arms"]
    arms = [{"arm": arm, **{k: m.get(k) for k in METRICS},
             "net_return": portfolio.get(arm, {}).get("total_return")}
            for arm, m in part["arms"].items()]  # fmt: skip
    questions = dict(part["endpoints"]) if split == "test" else {}
    if split == "test":
        questions["RQ3"] = result["primary_with_rq3"].get("endpoints", {}).get("RQ3")
    return {"set": {"id": entry["id"], "title": entry["title"]}, "split": split,
            "evaluation": evaluation.folder.name, "samples": sorted(rows, key=lambda r: (r["ticker"], r["month"])),
            "arms": arms, "questions": questions}  # fmt: skip


def evidence_rows(lines, retrieved, statement):
    """The evidence lines HAF was shown, each with the document it came from."""
    rows = []
    for key, text in lines.items():
        header, _, body = text.partition(": ")
        row = {"id": key, "header": header, "text": body, "version_id": None, "page": None, "available_at": None}  # fmt: skip
        if key[0] in "RN":
            hit = retrieved["reports" if key[0] == "R" else "news"][int(key[1:]) - 1]
            row.update({k: hit[k] for k in ("version_id", "page", "available_at")})
        elif key[0] == "F" and statement:
            page = re.search(r"trang (\d+)$", header)
            row.update(version_id=statement["version_id"], page=int(page[1]) if page else None)
        rows.append(row)
    return rows


def said(claims, lines):
    return [{"text": c["text"], "cited": cr.clean(c["evidence"], lines)} for c in claims]


def haf_steps(run, result):
    """Specialists, verifier, risk and final answer, rebuilt from the stored calls."""
    specialists, verdicts, risk, decision, lines = [], None, None, None, {}
    for call in (c for c in result["calls"] if c["arm"] == ARM):
        stored = f"calls/{call['key']}/"
        request = run.json(stored + "attempt-01/request.json")["messages"][-1]["content"]
        output = run.json(stored + "result.json")["output"] or {}
        shown = cl.evidence_lines(request)
        if call["schema"] == "Findings":
            role = next(r for text, r in ROLES.items() if f"Vai trò: {text}" in request)
            specialists.append({"role": role, "status": call["status"], "stance": output.get("stance", "insufficient"),
                                "summary": output.get("summary", ""), "claims": said(output.get("claims", []), shown)})  # fmt: skip
        elif call["schema"] == "Verification":
            verdicts = {v["claim"]: v for v in output.get("verdicts", [])}
        elif call["schema"] == "Risk":
            risk = {"level": output.get("level", "insufficient"), "conflicts": output.get("conflicts", []),
                    "risks": said(output.get("risks", []), shown)}  # fmt: skip
        else:
            decision, lines = output, shown
    # The verifier numbers the first nine claims of the specialists in order.
    for n, claim in enumerate([c for s in specialists for c in s["claims"]], 1):
        verdict = (verdicts or {}).get(n, {}) if n <= 9 else {}
        claim.update(verdict=verdict.get("verdict"), note=verdict.get("note"))
    return specialists, risk, decision or {}, lines


def detail(root, set_id, split, sample_id):
    """Everything HAF saw and said for one sample."""
    root = root.resolve()
    entry, evaluation = pinned(root, set_id)
    for run, manifest in split_runs(root, evaluation, split):
        if sample_id in manifest["selection"]["sample_ids"]:
            break
    else:
        raise FileNotFoundError(sample_id)
    result, truth = run.json(sample_name(sample_id)), panel_labels(root, run)[sample_id]
    specialists, risk, decision, lines = haf_steps(run, result)
    haf = result["arms"][ARM]
    claims = [{**c, "valid": cr.valid(c["cited"], lines),
               "missing_numbers": nc.missing(c["text"], [lines[i] for i in c["cited"] if i in lines])}
              for c in said(decision.get("claims", []), lines)]  # fmt: skip
    arms = [{"arm": name, "direction": a["direction"], "confidence": a.get("confidence"),
             "correct": outcome(a["direction"], truth["label"]), "ungated_shown": a.get("future_or_unproven_shown")}
            for name, a in result["arms"].items()]  # fmt: skip
    return {
        "set": {"id": entry["id"], "title": entry["title"]}, "sample_id": sample_id,
        "ticker": result["ticker"], "decision_at": result["decision_at"],
        "label": truth["label"], "label_return": float(truth["label_return"]), "label_window": truth["label_window"],
        "haf": {**{k: haf.get(k) for k in ("direction", "confidence", "abstain_reason", "summary")},
                "correct": outcome(haf["direction"], truth["label"]), "claims": claims},
        "specialists": specialists, "risk": risk, "arms": arms,
        "evidence": evidence_rows(lines, result["evidence"]["retrieved"], result["evidence"]["statement"]),
        "run": {"id": run.folder.name, "model": run.json("plan.json")["model"]["name"],
                "server_version": run.json("model/inspection.json")["server_version"],
                "calls": sum(c["arm"] == ARM for c in result["calls"])},
    }  # fmt: skip
