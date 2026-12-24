"""Synthetic sealed runs only; no model, no market data."""

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from pit_haf.data.hub import file_sha
from pit_haf.research import structured_coverage as archive
from pit_haf.ui import final_runs
from pit_haf.ui.api import create_app

SAMPLE = "GAS:2025-01-24:demo"
RUN, EVALUATION, PANEL = (f"2026010{n}T000000Z-0000000{n}" for n in (1, 2, 3))


def put(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False), encoding="utf-8")


def seal(folder):
    archive.seal(folder)
    return file_sha(folder / "integrity.json")


@pytest.fixture
def root(tmp_path):
    panel = tmp_path / "outputs/final-market-panels" / PANEL
    put(panel / "samples.json", [{"sample_id": SAMPLE, "ticker": "GAS", "month": "2025-01", "label": "DOWN",
                                  "label_return": "-0.02", "label_window": ["2025-02-03", "2025-02-07"]}])  # fmt: skip
    run = tmp_path / "outputs/final-runs" / RUN
    put(run / "plan.json", {"model": {"name": "demo"}, "market_panel": {
        "namespace": "final-market-panels", "run": PANEL, "seal_sha256": seal(panel)}})  # fmt: skip
    put(run / "manifest.json", {"selection": {"split": "test", "sample_ids": [SAMPLE]}})
    put(run / "model/inspection.json", {"server_version": "0.0.0"})
    block = "BẰNG CHỨNG:\n[R1] annual_report 2023 trang 5: lãi 100 tỷ\n[F1] dòng BCTC hợp nhất 2023 trang 8: LNST 11.793 tỷ\n\nTrả JSON"  # fmt: skip
    outputs = [
        ("a", "Findings", "Vai trò: chuyên gia cơ bản. ", {"stance": "positive", "summary": "tốt", "claims": [
            {"text": "Lãi 100 tỷ", "evidence": ["/R1"]}, {"text": "Lãi 900 tỷ", "evidence": ["R1"]}]}),
        ("b", "Verification", "", {"verdicts": [{"claim": 1, "note": "đúng", "verdict": "supported"},
                                               {"claim": 2, "note": "sai", "verdict": "contradicted"}]}),
        ("c", "Risk", "", {"level": "normal", "risks": [], "conflicts": ["x"]}),
        ("d", "Decision", "", {"claims": [{"text": "LNST 21.793 tỷ", "evidence": ["F1"]}, {"text": "Lãi", "evidence": ["R9"]}]}),
    ]  # fmt: skip
    calls = []
    for key, schema, role, output in outputs:
        put(run / f"calls/{key}/attempt-01/request.json", {"messages": [{"content": role + block}]})
        put(run / f"calls/{key}/result.json", {"status": "schema_valid", "output": output})
        calls.append({"arm": final_runs.ARM, "schema": schema, "key": key, "status": "schema_valid"})  # fmt: skip
    hit = {"version_id": "v1", "page": 5, "available_at": "2024-04-01T00:00:00+07:00"}
    put(run / final_runs.sample_name(SAMPLE), {
        "sample_id": SAMPLE, "ticker": "GAS", "decision_at": "2025-01-24T16:00:00+07:00", "calls": calls,
        "evidence": {"retrieved": {"reports": [hit], "news": []}, "statement": {"version_id": "v2"}},
        "arms": {final_runs.ARM: {"direction": "UP", "confidence": 0.7, "abstain_reason": "none", "summary": "s"},
                 "D2_ungated_rag": {"direction": "ABSTAIN", "future_or_unproven_shown": 2}}})  # fmt: skip
    folder = tmp_path / final_runs.EVALUATIONS / EVALUATION
    put(folder / "manifest.json", {"runs": {RUN: seal(run)}})
    put(folder / "evaluation.json", {
        "primary_v1_0": {"splits": {"test": {"arms": {final_runs.ARM: {"samples": 1, "balanced_accuracy": 0.5}},
                                             "endpoints": {"RQ1": {"estimate": 0.3}}}}},
        "primary_with_rq3": {"status": "pending_human_labels"},
        "splits": {"test": {"portfolio": {"arms": {final_runs.ARM: {"total_return": -0.03}}}}}})  # fmt: skip
    put(tmp_path / final_runs.CONFIG, {"view": "final_view_v1.0", "sets": [
        {"id": "main", "title": "Bản chính", "evaluation": {"run": EVALUATION, "seal_sha256": seal(folder)}},
        {"id": "other", "title": "Khác", "evaluation": {"run": RUN, "seal_sha256": "0" * 64}}]})  # fmt: skip
    return tmp_path


def test_the_board_shows_the_stored_answer_next_to_the_outcome(root):
    assert [s["available"] for s in final_runs.sets(root)] == [True, False]
    board = final_runs.board(root, "main", "test")
    assert board["samples"] == [{"sample_id": SAMPLE, "ticker": "GAS", "month": "2025-01",
                                 "direction": "UP", "label": "DOWN", "correct": False}]  # fmt: skip
    assert board["arms"][0]["net_return"] == -0.03
    assert board["questions"] == {"RQ1": {"estimate": 0.3}, "RQ3": None}
    with pytest.raises(FileNotFoundError):
        final_runs.board(root, "main", "validation")


def test_a_sample_is_rebuilt_with_verdicts_sources_and_flags(root):
    data = final_runs.detail(root, "main", "test", SAMPLE)
    claims = data["specialists"][0]["claims"]
    assert data["specialists"][0]["role"] == "fundamental"
    assert [(c["cited"], c["verdict"]) for c in claims] == [(["R1"], "supported"), (["R1"], "contradicted")]  # fmt: skip
    assert [(c["valid"], c["missing_numbers"]) for c in data["haf"]["claims"]] == [(True, ["21.793"]), (False, [])]  # fmt: skip
    assert [(e["id"], e["version_id"], e["page"]) for e in data["evidence"]] == [("R1", "v1", 5), ("F1", "v2", 8)]  # fmt: skip
    assert data["haf"]["correct"] is False and data["arms"][1]["correct"] is None
    assert data["risk"]["conflicts"] == ["x"] and data["run"]["calls"] == 4


def test_a_changed_file_or_seal_is_refused(root):
    path = root / final_runs.RUNS / RUN / final_runs.sample_name(SAMPLE)
    path.write_text(path.read_text(encoding="utf-8").replace('"UP"', '"DOWN"'), encoding="utf-8")
    with pytest.raises(ValueError, match="niêm phong"):
        final_runs.board(root, "main", "test")
    (root / final_runs.RUNS / RUN / "integrity.json").write_text('{"files": {}}')
    with pytest.raises(ValueError, match="Niêm phong"):
        final_runs.detail(root, "main", "test", SAMPLE)


def test_the_api_reads_and_reports_missing_or_changed_results(root):
    client = TestClient(create_app(root))
    base = "/api/research/final-runs"
    assert [s["id"] for s in client.get(base).json()["sets"]] == ["main", "other"]
    assert client.get(f"{base}/main/test").json()["samples"][0]["ticker"] == "GAS"
    detail = client.get(f"{base}/main/test/{SAMPLE}")
    assert detail.status_code == 200 and detail.json()["evidence"][0]["pdf"] is False
    assert client.get(f"{base}/main/test/none").status_code == 404
    assert client.get(f"{base}/main/validation").status_code == 404
    assert client.get(f"{base}/other/test").status_code == 404
    assert client.get(f"{base}/main/development").status_code == 422
    (root / final_runs.EVALUATIONS / EVALUATION / "evaluation.json").write_text("{}")
    assert client.get(f"{base}/main/test").status_code == 503


def test_the_tracked_config_pins_two_evaluations():
    config = json.loads((Path(__file__).resolve().parents[1] / final_runs.CONFIG).read_text(encoding="utf-8"))  # fmt: skip
    assert [s["id"] for s in config["sets"]] == ["main", "instruct"]
    assert all(final_runs.RUN_ID.fullmatch(s["evaluation"]["run"]) for s in config["sets"])
