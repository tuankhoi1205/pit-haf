"""RQ3 claim labels: schedule-only draw, blinded merged items, label validation and scoring."""

import csv
import io
import json

import pytest

from pit_haf.research import final_claim_labels as cl
from pit_haf.research import final_pipeline as fp
from pit_haf.research import structured_coverage as archive


def sample(i, split="test", status="available", label="UP"):
    return {"sample_id": f"S{i:03d}", "split": split, "label_status": status, "label": label,
            "month": f"2025-{i % 12 + 1:02d}"}  # fmt: skip


def test_draw_reads_the_schedule_only():
    rows = [sample(i) for i in range(40)] + [sample(99, status="corporate_action_ex_date_in_window"),
                                             sample(98, split="validation")]  # fmt: skip
    first = cl.draw(rows, "test", 10, 7)
    flipped = [{**r, "label": "DOWN" if r["label"] == "UP" else "UP"} for r in rows]
    assert first == cl.draw(flipped, "test", 10, 7) and len(set(first)) == 10
    assert "S099" not in first and "S098" not in first and first == sorted(first)


def test_evidence_lines_read_the_last_evidence_block():
    text = ("Mã X.\n\nĐÁNH GIÁ CHUYÊN GIA:\n- news: negative\n\nBẰNG CHỨNG:\n[N1] cũ\n\nRỦI RO:\n{}\n\n"
            "BẰNG CHỨNG:\n[R1] báo cáo 2024 trang 3: doanh thu 1.234 tỷ\n[F2] dòng BCTC: lợi nhuận\n"
            "[T] tóm tắt giá: 5 phiên 1.00%\n\nTrả JSON: direction")  # fmt: skip
    lines = cl.evidence_lines(text)
    assert lines == {"R1": "báo cáo 2024 trang 3: doanh thu 1.234 tỷ", "F2": "dòng BCTC: lợi nhuận",
                     "T": "tóm tắt giá: 5 phiên 1.00%"}  # fmt: skip


def plan(**overrides):
    base = json.loads(
        (cl.Path(__file__).resolve().parents[1] / cl.PROFILE).read_text(encoding="utf-8")
    )
    return cl.Plan.model_validate_json(json.dumps({**base, **overrides}))


def write_request(folder, key, evidence):
    target = folder / "calls" / key / "attempt-01"
    target.mkdir(parents=True)
    content = (
        "task\n\nBẰNG CHỨNG:\n"
        + "\n".join(f"[{k}] {v}" for k, v in evidence.items())
        + "\n\nTrả JSON: x"
    )
    (target / "request.json").write_text(json.dumps({"messages": [{"role": "user", "content": content}]}),
                                         encoding="utf-8")  # fmt: skip


def test_items_merge_identical_claims_of_both_arms_and_hide_the_arm(tmp_path):
    write_request(tmp_path, "h", {"N1": "tin A", "T": "giá"})
    write_request(tmp_path, "a", {"N1": "tin A", "T": "giá"})
    shared = {"text": "Lợi nhuận tăng", "evidence": ["N1"]}
    result = {"ticker": "ACB", "decision_at": "2025-01-24T16:00:00+07:00",
              "arms": {"HAF_pit_hierarchical": {"claims": [shared]},
                       "A5_no_verifier": {"claims": [shared, {"text": "Giá giảm", "evidence": ["T", "X9"]}]}},
              "calls": [{"arm": "HAF_pit_hierarchical", "schema": "Decision", "key": "h"},
                        {"arm": "A5_no_verifier", "schema": "Decision", "key": "a"}]}  # fmt: skip
    p = plan(sample_ids=["S1"])
    items = cl.items_for({"S1": result}, p, {"S1": tmp_path})
    assert len(items) == 2 and {i["item_id"] for i in items} == {"C001", "C002"}
    merged = next(i for i in items if i["claim"] == "Lợi nhuận tăng")
    assert merged["arms"] == ["HAF_pit_hierarchical", "A5_no_verifier"]
    assert merged["cited_evidence"] == "[N1] tin A"
    other = next(i for i in items if i["claim"] == "Giá giảm")
    assert other["cited_evidence"] == "[T] giá\n[X9] (ID không có trong bằng chứng)"
    sheet = list(csv.DictReader(io.StringIO(cl.sheet_csv(items).decode("utf-8-sig"))))
    assert list(sheet[0]) == cl.COLUMNS and all(r["label"] == "" for r in sheet)
    assert "HAF" not in cl.sheet_csv(items).decode("utf-8-sig")


def test_labels_must_be_complete_and_known():
    raw = "﻿item_id,label\nC001,supported\nC002,\n".encode()
    with pytest.raises(ValueError, match="Missing or unknown"):
        cl.read_labels(raw, ["C001", "C002"], ["supported"])
    with pytest.raises(ValueError, match="exactly"):
        cl.read_labels(raw, ["C001"], ["supported"])


def test_scoring_counts_factual_claims_per_arm_and_raw_agreement():
    p = plan(sample_ids=["S1", "S2"])
    both, haf, a5 = (
        ["HAF_pit_hierarchical", "A5_no_verifier"],
        ["HAF_pit_hierarchical"],
        ["A5_no_verifier"],
    )
    key = {"C001": {"sample_id": "S1", "arms": both}, "C002": {"sample_id": "S1", "arms": a5},
           "C003": {"sample_id": "S2", "arms": haf}, "C004": {"sample_id": "S2", "arms": a5},
           "C005": {"sample_id": "S2", "arms": both}}  # fmt: skip
    labels = {"C001": "supported", "C002": "insufficient", "C003": "supported",
              "C004": "contradicted", "C005": "not_factual"}  # fmt: skip
    out = cl.score_claims(p, key, labels, {"S1": "2025-01", "S2": "2025-02"},
                          {"R001": "supported", "R002": "supported"}, {"R001": "C001", "R002": "C004"},
                          resamples=200, seed=1)  # fmt: skip
    assert out["unsupported_rate"] == {"HAF_pit_hierarchical": 0.0, "A5_no_verifier": 2 / 3}
    assert out["RQ3"]["estimate"] == pytest.approx(-2 / 3) and out["RQ3"]["blocks"] == 2
    assert out["relabel_raw_agreement"] == 0.5 and out["relabel_items"] == 2
    assert out["label_counts"]["not_factual"] == 1


def fake_test_run(root, run_id, sample_ids, *, split="test", plan_sha="c" * 64):
    folder = root / "outputs" / fp.NAMESPACE / run_id
    (folder / "samples").mkdir(parents=True)
    manifest = {"selection": {"split": split}, "plan_sha256": plan_sha, "prompt_sha256": "p" * 64}
    (folder / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    for s in sample_ids:
        (folder / "samples" / f"{s}.json").write_text(
            json.dumps({"sample_id": s}), encoding="utf-8"
        )
    archive.seal(folder.resolve())
    return run_id


def test_sheets_read_monthly_test_runs_bound_to_the_lock(tmp_path):
    root = tmp_path.resolve()
    (root / "configs").mkdir()
    lock = {"config_sha256": "c" * 64, "prompt_sha256": "p" * 64}
    (root / fp.TEST_LOCK).write_text(json.dumps(lock), encoding="utf-8")
    p = plan(sample_ids=["S1", "S3"])
    a = fake_test_run(root, "20261201T000000Z-0000000a", ["S1", "S2"])
    b = fake_test_run(root, "20261201T000000Z-0000000b", ["S3"])
    results, folders, seals = cl.run_results(root, p, [a, b])
    assert set(results) == {"S1", "S2", "S3"} and set(seals) == {a, b}
    assert folders["S1"].name == a and folders["S3"].name == b
    with pytest.raises(ValueError, match="lack registered samples: S3"):
        cl.run_results(root, p, [a])
    c = fake_test_run(root, "20261201T000000Z-0000000c", ["S3"])
    with pytest.raises(ValueError, match="two test runs"):
        cl.run_results(root, p, [a, b, c])
    d = fake_test_run(root, "20261201T000000Z-0000000d", ["S3"], plan_sha="0" * 64)
    with pytest.raises(ValueError, match="than the test lock"):
        cl.run_results(root, p, [a, d])
    e = fake_test_run(root, "20261201T000000Z-0000000e", ["S3"], split="validation")
    with pytest.raises(ValueError, match="only from a test run"):
        cl.run_results(root, p, [a, e])
