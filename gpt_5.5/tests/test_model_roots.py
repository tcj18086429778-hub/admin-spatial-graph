from __future__ import annotations

from pathlib import Path

from admin_spatial_graph.admin_loader import load_admin_boundaries
from admin_spatial_graph.config import BuildConfig
from admin_spatial_graph.excel_parser import parse_classification_excel


PROJECT_ROOT = Path(__file__).resolve().parents[1]


def _config() -> BuildConfig:
    return BuildConfig.from_json(PROJECT_ROOT / "build_config.json")


def test_admin_root_links_to_all_provinces() -> None:
    nodes, edges, _district_frame, summary = load_admin_boundaries(_config())

    assert [node for node in nodes if node["id"] == "行政区:root"] == [
        {"id": "行政区:root", "type": "行政区", "name": "行政区", "level": "根"}
    ]
    assert sum(1 for node in nodes if node["type"] == "省") == summary["province_count"]
    assert sum(1 for node in nodes if node["type"] == "市") == summary["city_count"]
    assert sum(1 for node in nodes if node["type"] == "县") == summary["county_count"]
    assert sum(1 for edge in edges if edge["source"] == "行政区:root" and edge["type"] == "下级") == summary["province_count"]


def test_influence_root_links_to_all_classification_sheets() -> None:
    classification = parse_classification_excel(_config())

    assert classification.influence_node == {"id": "影响因素:root", "type": "影响因素", "name": "影响因素"}
    sheet_ids = {node["id"] for node in classification.sheet_nodes}
    root_targets = {
        edge["target"]
        for edge in classification.contains_factor_edges
        if edge["source"] == "影响因素:root" and edge["type"] == "包含因素"
    }
    assert root_targets == sheet_ids
