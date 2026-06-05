from __future__ import annotations

from admin_spatial_graph.pipeline import _display_source_name, _narrow_to_name, _narrow_to_sheet


def test_narrow_to_sheet_prefers_hinted_candidates() -> None:
    candidates = [
        {"id": "因素类型:1", "sheet_name": "1保护区"},
        {"id": "因素类型:2", "sheet_name": "2景观环境"},
    ]
    narrowed = _narrow_to_sheet(candidates, "2景观环境")
    assert narrowed == [{"id": "因素类型:2", "sheet_name": "2景观环境"}]


def test_narrow_to_sheet_falls_back_when_hint_missing() -> None:
    candidates = [{"id": "因素类型:1", "sheet_name": "1保护区"}]
    assert _narrow_to_sheet(candidates, "22道路") == candidates


def test_narrow_to_name_resolves_same_code_multi_name() -> None:
    candidates = [
        {"id": "因素类型:19能源设施:1903:光伏", "sheet_name": "19能源设施", "name": "光伏"},
        {"id": "因素类型:19能源设施:1903:光伏场", "sheet_name": "19能源设施", "name": "光伏场"},
    ]
    narrowed = _narrow_to_name(candidates, "光伏场")
    assert narrowed == [{"id": "因素类型:19能源设施:1903:光伏场", "sheet_name": "19能源设施", "name": "光伏场"}]


def test_display_source_name_removes_wgs84_suffix_only() -> None:
    assert _display_source_name("生态红线WGS84") == "生态红线"
    assert _display_source_name("核心区缓冲区WGS84") == "核心区缓冲区"
    assert _display_source_name("交通线") == "交通线"
