from __future__ import annotations

from admin_spatial_graph.neo4j_writer import _group_edge_rows


def test_group_edge_rows_uses_business_labels_only() -> None:
    payload = {
        "nodes": [
            {"id": "行政区:root", "type": "行政区", "name": "行政区"},
            {"id": "行政区:省:420000", "type": "省", "name": "湖北省"},
            {"id": "影响因素:root", "type": "影响因素", "name": "影响因素"},
            {"id": "分类表:1保护区", "type": "分类表", "name": "1保护区"},
            {"id": "因素类型:1保护区:1101", "type": "因素类型", "name": "自然保护区"},
            {"id": "数据实例:生态红线WGS84:41", "type": "数据实例", "name": "生态红线_41"},
            {"id": "行政区:县区:420115", "type": "县", "name": "江夏区"},
        ],
        "edges": [
            {"source": "行政区:root", "target": "行政区:省:420000", "type": "下级"},
            {"source": "影响因素:root", "target": "分类表:1保护区", "type": "包含因素"},
            {"source": "分类表:1保护区", "target": "因素类型:1保护区:1101", "type": "包含因素"},
            {"source": "因素类型:1保护区:1101", "target": "数据实例:生态红线WGS84:41", "type": "包含数据"},
            {
                "source": "数据实例:生态红线WGS84:41",
                "target": "行政区:县区:420115",
                "type": "涉及行政区",
                "properties": {"admin_level": "县", "county": "江夏区"},
            },
        ],
    }

    grouped = list(_group_edge_rows(payload))

    assert ("下级", "行政区", "省", [{"source": "行政区:root", "target": "行政区:省:420000", "type": "下级", "properties": {}}]) in grouped
    assert ("包含因素", "影响因素", "分类表", [{"source": "影响因素:root", "target": "分类表:1保护区", "type": "包含因素", "properties": {}}]) in grouped
    assert ("包含因素", "分类表", "因素类型", [{"source": "分类表:1保护区", "target": "因素类型:1保护区:1101", "type": "包含因素", "properties": {}}]) in grouped
    assert ("包含数据", "因素类型", "数据实例", [{"source": "因素类型:1保护区:1101", "target": "数据实例:生态红线WGS84:41", "type": "包含数据", "properties": {}}]) in grouped
    assert (
        "涉及行政区",
        "数据实例",
        "县",
        [
            {
                "source": "数据实例:生态红线WGS84:41",
                "target": "行政区:县区:420115",
                "type": "涉及行政区",
                "properties": {"admin_level": "县", "county": "江夏区"},
            }
        ],
    ) in grouped
