import json
import shutil
from pathlib import Path

import pytest

from pit_haf.research import final_claim_check as cc
from pit_haf.research import final_claim_replication as rp

CONFIGS = (rp.PROFILE, cc.PROFILE, rp.cl.PROFILE, "configs/final_protocol_v1_0.json")
PLAN = rp.Plan.model_validate_json(Path(rp.PROFILE).read_bytes())


def item(n, claim, passage, ticker="FPT"):
    return {"item_id": f"N{n:03d}", "ticker": ticker, "decision_at": "2025-01-24T16:00:00",
            "claim": claim, "cited_evidence": f"[R{n}] {passage}"}  # fmt: skip


ITEMS = [item(1, "Doanh thu tăng 20%", "a"), item(2, "Lợi nhuận giảm", "b"), item(3, "Nợ xấu 1%", "c")]  # fmt: skip


class Fake:
    """Says ``insufficient`` for claims that hold a given text."""

    def __init__(self, text):
        self.text = text

    def inspect(self, destination):
        destination.mkdir(parents=True)
        return {"digest": PLAN.model.digest, "server_version": PLAN.model.server_version}

    def extract(self, messages, destination, *, schema):
        attempt = destination / "attempt-01"
        attempt.mkdir(parents=True)
        cc.dump(attempt / "request.json", {"messages": messages})
        verdict = "insufficient" if self.text in messages[-1]["content"] else "supported"
        output = {"parts": [{"fact": "f", "quote": "q", "status": "stated"}], "verdict": verdict}
        (attempt / "content.txt").write_text(json.dumps(output), encoding="utf-8")
        cc.dump(destination / "result.json", {"output": output})
        return {"output": output}


def write_labels(path, labels):
    path.write_text("item_id,label,note\n" + "".join(f"{k},{v},\n" for k, v in labels.items()), encoding="utf-8")  # fmt: skip
    return path


@pytest.fixture
def root(tmp_path):
    (tmp_path / "configs").mkdir()
    for name in CONFIGS:
        shutil.copy(name, tmp_path / name)
    return tmp_path


@pytest.fixture
def sheet_run(root):
    folder = rp.transport.new_folder(root, rp.NAMESPACE)
    (folder / "sheet.csv").write_bytes(rp.cl.sheet_csv(ITEMS))
    rp.dump(folder / "key.json", {i["item_id"]: {"sample_id": i["item_id"], "arms": ["HAF_pit_hierarchical"]} for i in ITEMS})  # fmt: skip
    rp.close(folder, "sheet", (root / rp.PROFILE).read_bytes(), runs={})
    return folder.name


def test_the_plan_keeps_the_first_prompt_and_model():
    plan, _ = rp.load(Path("."))
    assert plan.prompt == "parts" and plan.prompt_sha256 == cc.prompt_sha()
    assert plan.model == cc.load(Path("."))[0].model


def test_only_claims_and_passages_the_first_sheet_never_held_stay():
    first = [item(9, "Doanh thu tăng 20%", "x"), item(8, "Khác", "b")]
    kept, dropped = rp.fresh([*ITEMS, item(4, "Nợ xấu 1%", "d"), item(5, "Lợi nhuận giảm", "b", "HPG")], first)  # fmt: skip
    assert [i["item_id"] for i in kept] == ["N003", "N005"]
    assert dropped == {"claims_repeated": 2, "passages_seen": 1}


def test_samples_of_the_first_sheet_and_unlabelled_samples_are_left_out():
    rows = [("a", "test", "available"), ("b", "test", "available"), ("c", "test", "missing"),
            ("d", "validation", "available")]  # fmt: skip
    panel = [{"sample_id": s, "split": p, "label_status": a} for s, p, a in rows]
    assert rp.other_samples(panel, ["b"]) == ["a"]


def test_the_third_label_decides_exactly_the_disputed_items():
    first, second = {"a": "supported", "b": "supported"}, {"a": "supported", "b": "insufficient"}
    assert rp.combine(first, second, {"b": "contradicted"}) == {"a": "supported", "b": "contradicted"}  # fmt: skip
    for third in ({}, {"a": "supported", "b": "supported"}):
        with pytest.raises(ValueError, match="exactly: b"):
            rp.combine(first, second, third)


def test_agreement_counts_the_kind_of_error_only_in_the_four_labels():
    first = {"a": "contradicted", "b": "supported", "c": "supported", "d": "insufficient"}
    second = {"a": "insufficient", "b": "supported", "c": "not_factual", "d": "supported"}
    result = rp.agreement(first, second)
    assert (result["four_labels"], result["lacks_support"]) == (0.25, 0.75)
    assert result["lacks_support_kappa"] == pytest.approx(0.5)


def test_labels_are_sealed_first_and_the_sheet_is_read_once(root, sheet_run, monkeypatch, tmp_path):
    with pytest.raises(ValueError, match="another step"):
        rp.read(root, sheet_run, "", Fake("giảm"))
    a = write_labels(tmp_path / "a.csv", {"N001": "supported", "N002": "insufficient", "N003": "supported"})  # fmt: skip
    b = write_labels(tmp_path / "b.csv", {"N001": "supported", "N002": "insufficient", "N003": "contradicted"})  # fmt: skip
    with pytest.raises(ValueError, match="exactly: N003"):
        rp.labels(root, sheet_run, a, b)
    third = write_labels(tmp_path / "c.csv", {"N003": "contradicted"})
    labels_run, result = rp.labels(root, sheet_run, a, b, third)
    assert result["label_counts"] == {"contradicted": 1, "insufficient": 1, "supported": 1}

    read_run, made = rp.read(root, labels_run.name, "", Fake("giảm"))
    assert made["labels_run"] == labels_run.name
    with pytest.raises(ValueError, match="read once"):
        rp.read(root, labels_run.name, "", Fake("giảm"))

    earlier = root / "earlier"
    earlier.mkdir()
    rp.dump(earlier / "evaluation.json", {"model_youden": 1, "model_minus_digits_youden": 2})
    monkeypatch.setattr(cc, "pinned", lambda *_: earlier)
    monkeypatch.setattr(cc, "digit_flags", lambda *_: {i["item_id"]: False for i in ITEMS})
    monkeypatch.setattr(rp.cl, "panel_samples", lambda *_: [{"sample_id": i["item_id"], "month": "2025-01"} for i in ITEMS])  # fmt: skip
    _, score = rp.evaluate(root, read_run.name)
    assert score["detection"]["model"]["unsupported_found"] == 1
    assert score["detection"]["model"]["supported_flagged"] == 0
    assert (score["unsupported"], score["undisputed_only"]["unsupported"]) == (2, 1)
    assert score["first_check"] == {"model_youden": 1, "model_minus_digits_youden": 2}
