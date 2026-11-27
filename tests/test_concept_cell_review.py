"""Sealed concept review runs over an explicitly synthetic, injected environment."""

import json
from pathlib import Path

import pytest
import test_statement_lines as lines

from pit_haf.llm.ollama import OllamaAdapter, write_json
from pit_haf.research import concept_cell_review as review
from pit_haf.research import structured_coverage as archive

ROOT = Path(__file__).resolve().parents[1]
ASSETS = "Nguồn nêu thông tin nào về tài sản và nghĩa vụ nợ?\nPhạm vi tài liệu: báo cáo năm 2024."
REVENUE = "Nguồn công bố chỉ tiêu doanh thu hoặc thu nhập nào cho năm 2024?\nPhạm vi tài liệu: báo cáo năm 2024."
RISK = "Nguồn nêu rủi ro hoặc khó khăn cụ thể nào?\nPhạm vi tài liệu: báo cáo năm 2024."
SELECTED = {"version_id": "v1", "content_hash": lines.HASH, "pages": 6}


class Source(lines.Source):
    info = {
        "version_id": "v1",
        "content_hash": lines.HASH,
        "source_url": "https://example.invalid/report.pdf",
        "ticker": "AAA",
    }

    def close(self):
        self.closed = True


def total_assets_cell():
    table = lines.balance().bind(2)
    cell = next(
        c
        for c in table["cells"]
        if c["year"] == "2024" and c["fields"]["line_code"]["text"] == "270"
    )
    return {
        "label": cell["fields"]["label"]["text"],
        "value": cell["fields"]["value"]["text"],
        "page": 2,
        "content_hash": lines.HASH,
        "citations": {"value": cell["fields"]["value"]},
    }


def row(row_id, question, mode="exploratory_current", baseline=None):
    strict = mode == "strict_point_in_time"
    return {
        "row_id": row_id,
        "case_id": f"fixture-{row_id}",
        "query": {
            "ticker": "AAA",
            "question": question,
            "mode": mode,
            "decision_at": "2024-12-31T16:59:59+00:00" if strict else None,
            "run_kind": "test_fixture",
        },
        "selected": None if strict else SELECTED,
        "baseline": baseline
        or {
            "status": "no_prepared_candidates",
            "automatic_check_reasons": [],
            "review_candidates": [],
            "blocked_candidate": None,
        },
    }


@pytest.fixture
def setup(tmp_path, monkeypatch):
    for name in [review.PROFILE, *review.policy_paths().values()]:
        target = tmp_path / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes((ROOT / name).read_bytes())
    monkeypatch.setattr(
        OllamaAdapter, "extract", lambda *a, **k: pytest.fail("Concept review generated output")
    )
    opened, checks = [], []
    blocked = {
        "status": "blocked_candidate_checks",
        "automatic_check_reasons": ["selection_depends_on_order"],
        "review_candidates": [],
        "blocked_candidate": total_assets_cell(),
    }
    rows = [
        row(1, ASSETS, baseline=blocked),
        row(2, REVENUE),
        row(3, RISK),
        row(4, ASSETS, "strict_point_in_time"),
    ]

    def source(selected):
        opened.append(selected["version_id"])
        built = lines.document()
        return Source(built.tables, built.texts)

    def scope_check(query, selected, allowed):
        checks.append((query.mode, selected["version_id"], allowed))

    env = review.Environment(
        rows=rows,
        gateways={
            "exploratory_current": {
                "allowed_set": None,
                "allowed": None,
                "audit_entries": 0,
                "audit_sha256": "0" * 64,
            },
            "strict_point_in_time": {
                "allowed_set": set(),
                "allowed": [],
                "audit_entries": 0,
                "audit_sha256": "0" * 64,
            },
        },
        bindings={"fixture": "synthetic"},
        source=source,
        scope_check=scope_check,
    )
    return tmp_path, env, opened, checks


def test_build_resolves_scoped_lines_once_per_document_and_never_generates(setup):
    root, env, opened, checks = setup
    folder, result = review.build(root, test_fixture=True, env=env)
    current, strict = result["groups"]
    assert current["statuses"] == {"outside_cell_resolution_scope": 1, "resolved_needs_review": 2}
    assert strict["statuses"] == {"no_gateway_source_or_selected_document": 1}
    assert strict["review_candidates"] == 0
    assert current["aspect_statuses"] == {"resolved": 3}
    assert current["baseline_cell_relation"] == {"no_baseline_cell": 2, "same_as_resolved_line": 1}
    assert opened == ["v1"] and checks == [("exploratory_current", "v1", None)] * 2
    assets = json.loads((folder / "case-001/result.json").read_bytes())
    assert [a["candidate"]["value"] for a in assets["aspects"]] == ["100.000", "45.000"]
    assert assets["verified_facts"] == [] and assets["prediction"] == "ABSTAIN"
    assert assets["independent_gold"] is False and assets["semantic_accuracy"] is None
    assert assets["admitted_pages"] == [2] and assets["order_permutations_checked"] == 3
    revenue = json.loads((folder / "case-002/result.json").read_bytes())
    assert revenue["aspects"][0]["candidate"]["value"] == "9.000"
    assert revenue["aspects"][0]["identity_support"] == ["income_net_revenue"]
    assert sorted(p.name for p in (folder / "documents").iterdir()) == [lines.HASH[:16] + "-2024"]
    manifest = json.loads((folder / "manifest.json").read_bytes())
    assert manifest["run_kind"] == "test_fixture" and manifest["generation_calls"] == 0
    assert "Phiếu đối chiếu" in (folder / "REVIEW_PACKET.md").read_text(encoding="utf-8")
    assert review.replay(root, folder, test_fixture=True, env=env) == result


@pytest.mark.parametrize(
    "target", ["case-001/result.json", "REVIEW_PACKET.md", "concept_review.py"]
)
def test_replay_rejects_edited_and_resealed_archives(setup, target):
    root, env, _, _ = setup
    folder, _ = review.build(root, test_fixture=True, env=env)
    path = folder / target
    if target.endswith(".json"):
        value = json.loads(path.read_bytes())
        value["aspects"][0]["candidate"]["value"] = "999.999"
        write_json(path, value)
    else:
        path.write_bytes(path.read_bytes() + b"\n# edited\n")
    archive.seal(folder)
    with pytest.raises(ValueError, match="differs"):
        review.replay(root, folder, test_fixture=True, env=env)


def test_injection_and_gateway_boundaries_fail_closed(setup, monkeypatch):
    root, env, opened, _ = setup
    with pytest.raises(ValueError, match="test fixture"):
        review.build(root, env=env)
    env.gateways["exploratory_current"]["allowed_set"] = {"other-version"}
    with pytest.raises(ValueError, match="gateway"):
        review.build(root, test_fixture=True, env=env)
    env.gateways["exploratory_current"]["allowed_set"] = None
    calls = []

    def unstable(question, year, items, policy):
        calls.append(1)
        return {"status": str(len(calls)), "aspects": [], "identity_checks": []}

    monkeypatch.setattr(review.resolver, "resolve", unstable)
    with pytest.raises(ValueError, match="input order"):
        review.build(root, test_fixture=True, env=env)


def test_policy_edit_requires_new_config_hash(setup):
    root, env, _, _ = setup
    path = root / review.concepts.PROFILE
    value = json.loads(path.read_bytes())
    value["concepts"]["total_assets"]["aliases"].append("tong tai san rieng")
    write_json(path, value)
    with pytest.raises(ValueError, match="policy differs"):
        review.build(root, test_fixture=True, env=env)
