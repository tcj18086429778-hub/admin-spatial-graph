from __future__ import annotations

import pandas as pd

from admin_spatial_graph.utils import cleanup_factor_code, deduplicate_columns, detect_header_row, marker_is_present


def test_detect_header_row_with_blank_intro_row() -> None:
    frame = pd.DataFrame(
        [
            [None, None, None, None],
            ["序号", "二层因素", "因素类型", "代码"],
            [1, "保护区", "自然保护区", 1101],
        ]
    )
    assert detect_header_row(frame, ("因素类型", "要素中类"), ("代码",)) == 1


def test_deduplicate_columns_keeps_suffixes_stable() -> None:
    values = ["是/否", "是/否", "代码", None]
    assert deduplicate_columns(values) == ["是/否", "是/否.1", "代码", "col_3"]


def test_cleanup_factor_code_removes_float_suffix() -> None:
    assert cleanup_factor_code(1101.0) == "1101"
    assert cleanup_factor_code("3007") == "3007"


def test_marker_is_present_filters_blank_markers() -> None:
    assert marker_is_present("√") is True
    assert marker_is_present("\\") is False
    assert marker_is_present("") is False
