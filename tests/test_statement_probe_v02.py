"""Frozen v0.2 probe: issuer groups, v0.1 comparison and 2024 regression on synthetic data."""

import copy
import json
from pathlib import Path

import pytest
import test_statement_lines as lines
import test_statement_lines_v13 as v13_tests

from pit_haf.llm.ollama import OllamaAdapter, write_json
from pit_haf.research import statement_probe_v02 as probe
from pit_haf.research import structured_coverage as archive

ROOT = Path(__file__).resolve().parents[1]


class Source:
    info = {
        "version_id": "v1",
        "content_hash": lines.HASH,
        "source_url": "https://example.invalid/report.pdf",
        "ticker": "AAA",
    }

    def __init__(self, tables, texts):
        self.tables, self.texts = tables, texts

    def page_count(self):
        return len(self.texts)

    def text(self, n):
        return self.texts[n - 1]

    def table(self, n):
        return copy.deepcopy(self.tables[n])

    def close(self):
        pass


def document():
    income = lines.statement(
        "BÁO CÁO KẾT QUẢ HOẠT ĐỘNG KINH DOANH HỢP NHẤT",
        [
            ("01", "Doanh thu bán hàng và cung cấp dịch vụ", "10.000", "9.000"),
            ("02", "Các khoản giảm trừ doanh thu", "1.000", "500"),
            ("10", "Doanh thu thuần về bán hàng và cung cấp dịch vụ", "9.000", "8.500"),
        ],
        columns=("2024", "2023"),
        title="CHỈ TIÊU",
    )
    flows = lines.statement(
        "BÁO CÁO LƯU CHUYỂN TIỀN TỆ HỢP NHẤT",
        [
            ("20", "Lưu chuyển tiền thuần từ hoạt động kinh doanh", "5.000", "4.000"),
            ("30", "Lưu chuyển tiền thuần từ hoạt động đầu tư", "(1.000)", "(900)"),
            ("40", "Lưu chuyển tiền thuần từ hoạt động tài chính", "(1.000)", "(1.100)"),
        ],
        columns=("2024", "2023"),
        title="CHỈ TIÊU",
    )
    tables = {n: v13_tests.bind(p, number=n) for n, p in [(1, lines.balance()), (2, income), (3, flows)]}
    texts = [
        "BẢNG CÂN ĐỐI KẾ TOÁN HỢP NHẤT 2024",
        "BÁO CÁO KẾT QUẢ HOẠT ĐỘNG KINH DOANH HỢP NHẤT 2024",
        "BÁO CÁO LƯU CHUYỂN TIỀN TỆ HỢP NHẤT 2024",
    ]
    return Source(tables, texts)


def doc(version, ticker, group, year="2024"):
    return {
        "version_id": version,
        "content_hash": lines.HASH,
        "pages": 3,
        "ticker": ticker,
        "year": year,
        "kind": "annual_report",
        "group": group,
    }


@pytest.fixture
def setup(tmp_path, monkeypatch):
    for name in [probe.PROFILE, *probe.policy_paths().values()]:
        target = tmp_path / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes((ROOT / name).read_bytes())
    monkeypatch.setattr(
        OllamaAdapter, "extract", lambda *a, **k: pytest.fail("Probe generated model output")
    )
    table = document().tables[1]
    total = next(
        c for c in table["cells"] if c["year"] == "2024" and c["fields"]["line_code"]["text"] == "270"
    )
    env = {
        "documents": [
            doc("r1", "AAA", "regression_2024"),
            doc("d1", "BBB", "development_issuers"),
            doc("h1", "CCC", "held_out_issuers", year="2019"),
        ],
        "exclusions": {"parent_only_scope": 1},
        "baseline": {
            "d1": {
                "status": "no_complete_consolidated_statement_set",
                "locate_diagnosis": "no_period_header_on_candidate_pages",
                "resolved_lines": [],
                "identity_statuses": {},
            },
            "h1": {
                "status": "no_complete_consolidated_statement_set",
                "locate_diagnosis": "no_text_layer_caption_candidates",
                "resolved_lines": [],
                "identity_statuses": {},
            },
        },
        "expected": {
            "AAA:total_assets": {
                "value": "100.000",
                "physical_cell": [lines.HASH, 1, total["fields"]["value"]["word_ids"]],
            },
            "AAA:net_revenue": {"value": "9.000", "physical_cell": [lines.HASH, 9, [1]]},
        },
        "source": lambda selected: document(),
    }
    return tmp_path, env


def test_groups_v01_transitions_and_regression_are_reported_separately(setup):
    root, env = setup
    folder, result = probe.build(root, test_fixture=True, env=env)
    groups = result["groups"]
    assert groups["development_issuers"]["transitions_from_v01"] == {
        "no_complete_consolidated_statement_set -> statement_set_located": 1
    }
    assert groups["held_out_issuers"]["statuses"] == {"no_complete_consolidated_statement_set": 1}
    assert groups["regression_2024"]["statuses"] == {"statement_set_located": 1}
    assert groups["development_issuers"]["identity_bases"]["catalog_template"] >= 1
    assert result["regression_2024_all_same_cells"] is False
    rows = result["regression_2024"][0]["lines"]
    assert rows["total_assets"]["same_physical_cell"] is True
    assert rows["net_revenue"]["same_physical_cell"] is False
    record = json.loads((folder / "documents/doc-002-BBB-2024.json").read_bytes())
    assert record["v01_outcome"]["status"] == "no_complete_consolidated_statement_set"
    assert record["verified_facts"] == [] and record["independent_gold"] is False
    assert json.loads((folder / "manifest.json").read_bytes())["generation_calls"] == 0
    assert probe.replay(root, folder, test_fixture=True, env=env) == result
    path = folder / "documents/doc-002-BBB-2024.json"
    record["lines"]["total_assets"]["value"] = "1"
    write_json(path, record)
    archive.seal(folder)
    with pytest.raises(ValueError, match="differs"):
        probe.replay(root, folder, test_fixture=True, env=env)


def test_frozen_v02_policies_and_disjoint_groups_are_required(setup):
    root, env = setup
    with pytest.raises(ValueError, match="test fixture"):
        probe.build(root, env=env)
    raw = json.loads((root / probe.PROFILE).read_bytes())
    raw["held_out_issuers"].append(raw["development_issuers"][0])
    with pytest.raises(ValueError, match="overlap"):
        probe.build(root, json.dumps(raw).encode(), test_fixture=True, env=env)
    path = root / probe.parser.POLICY
    value = json.loads(path.read_bytes())
    value["label_block_offset_font_heights"] = 2.0
    write_json(path, value)
    with pytest.raises(ValueError, match="frozen"):
        probe.build(root, test_fixture=True, env=env)
