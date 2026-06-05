"""
Excel分类体系解析模块

解析选线数据分类体系Excel文件，提取：
- 影响因素根节点
- 分类表节点（每个sheet一个）
- 因素类型节点（每个sheet中的具体因素类型）
- 包含因素关系（影响因素 -> 分类表 -> 因素类型）

支持自动探测表头行、兼容多种列名别名
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pandas as pd

from .config import BuildConfig
from .utils import cleanup_factor_code, deduplicate_columns, detect_header_row, marker_is_present, normalize_text, pick_first_column


@dataclass
class SheetNode:
    """分类表节点数据"""
    node: dict[str, Any]


@dataclass
class FactorNode:
    """因素类型节点数据"""
    node: dict[str, Any]
    match_key_code: str | None
    match_key_name: str | None


@dataclass
class ClassificationParseResult:
    """
    Excel分类解析结果

    属性:
        influence_node: 影响因素根节点
        sheet_nodes: 分类表节点列表
        factor_nodes: 因素类型节点列表
        factor_lookup_by_code: 按编码索引的因素类型字典
        factor_lookup_by_name: 按名称索引的因素类型字典
        contains_factor_edges: 包含因素关系列表
        sheet_summaries: 各sheet解析摘要
        unknown_factor_node: 未匹配因素类型的默认节点
    """
    influence_node: dict[str, Any]
    sheet_nodes: list[dict[str, Any]]
    factor_nodes: list[dict[str, Any]]
    factor_lookup_by_code: dict[str, list[dict[str, Any]]]
    factor_lookup_by_name: dict[str, list[dict[str, Any]]]
    contains_factor_edges: list[dict[str, Any]]
    sheet_summaries: list[dict[str, Any]]
    unknown_factor_node: dict[str, Any]


def parse_classification_excel(config: BuildConfig) -> ClassificationParseResult:
    """
    解析分类体系Excel文件

    遍历所有sheet，提取分类表和因素类型节点

    参数:
        config: 构建配置

    返回:
        ClassificationParseResult实例
    """
    excel_path = config.excel_path
    workbook = pd.ExcelFile(excel_path)
    influence_node = {
        "id": "影响因素:root",
        "type": "影响因素",
        "name": "影响因素",
    }
    sheet_nodes: list[dict[str, Any]] = []
    factor_nodes: list[dict[str, Any]] = []
    contains_factor_edges: list[dict[str, Any]] = []
    factor_lookup_by_code: dict[str, list[dict[str, Any]]] = {}
    factor_lookup_by_name: dict[str, list[dict[str, Any]]] = {}
    sheet_summaries: list[dict[str, Any]] = []

    for sheet_name in workbook.sheet_names:
        # 跳过排除的sheet
        if sheet_name in config.excluded_sheets:
            continue

        # 读取原始数据（不指定表头）
        raw_frame = pd.read_excel(excel_path, sheet_name=sheet_name, header=None)
        # 自动探测表头行
        header_row = detect_header_row(raw_frame, config.factor_column_aliases, config.code_column_aliases)
        if header_row is None:
            sheet_summaries.append(
                {
                    "sheet_name": sheet_name,
                    "status": "skipped",
                    "reason": "header row not found",
                    "factor_count": 0,
                }
            )
            continue

        # 提取表头并去重
        columns = deduplicate_columns(raw_frame.iloc[header_row].tolist())
        # 提取数据部分
        data_frame = raw_frame.iloc[header_row + 1 :].copy()
        data_frame.columns = columns

        # 查找各列的实际名称
        factor_column = pick_first_column(list(data_frame.columns), config.factor_column_aliases)
        code_column = pick_first_column(list(data_frame.columns), config.code_column_aliases)
        secondary_column = pick_first_column(list(data_frame.columns), config.secondary_factor_aliases)
        geometry_columns = [column for column in data_frame.columns if column.strip() in config.geometry_columns]

        # 必须有因素类型列和代码列
        if factor_column is None or code_column is None:
            sheet_summaries.append(
                {
                    "sheet_name": sheet_name,
                    "status": "skipped",
                    "reason": "factor or code column missing",
                    "factor_count": 0,
                    "columns": list(data_frame.columns),
                }
            )
            continue

        sheet_node = {
            "id": f"分类表:{sheet_name}",
            "type": "分类表",
            "name": sheet_name,
            "source_excel": excel_path.name,
        }
        sheet_nodes.append(sheet_node)
        contains_factor_edges.append(
            {
                "source": influence_node["id"],
                "target": sheet_node["id"],
                "type": "包含因素",
                "properties": {},
            }
        )

        # 用于去重的因素类型字典，key为(编码, 名称)
        factor_map: dict[tuple[str, str], dict[str, Any]] = {}

        for _, row in data_frame.iterrows():
            # 提取因素名称和编码
            factor_name = str(row[factor_column]).strip() if pd.notna(row[factor_column]) else ""
            factor_code = cleanup_factor_code(row[code_column])
            if not factor_name or factor_code is None:
                continue

            # 提取几何类型标记
            factor_key = (factor_code, factor_name)
            geometry_kinds = [column.strip() for column in geometry_columns if marker_is_present(row[column])]
            secondary_name = None
            if secondary_column is not None and pd.notna(row[secondary_column]):
                secondary_name = str(row[secondary_column]).strip() or None

            # 累积或创建因素类型条目
            factor_entry = factor_map.setdefault(
                factor_key,
                {
                    "id": f"因素类型:{sheet_name}:{factor_code}",
                    "type": "因素类型",
                    "name": factor_name,
                    "code": factor_code,
                    "sheet_name": sheet_name,
                    "geometry_kinds": set(),
                    "secondary_category": secondary_name,
                },
            )
            factor_entry["geometry_kinds"].update(geometry_kinds)
            if factor_entry.get("secondary_category") is None and secondary_name:
                factor_entry["secondary_category"] = secondary_name

        # 统计每个编码出现的次数，用于处理同编码多名称的情况
        code_name_counts: dict[str, int] = {}
        for factor_code, _factor_name in factor_map.keys():
            code_name_counts[factor_code] = code_name_counts.get(factor_code, 0) + 1

        # 生成因素类型节点
        factor_count = 0
        for (factor_code, factor_name), factor_entry in sorted(factor_map.items(), key=lambda item: item[0]):
            # 如果同一编码对应多个名称，在ID中加入名称以避免冲突
            factor_id = (
                f"因素类型:{sheet_name}:{factor_code}"
                if code_name_counts[factor_code] == 1
                else f"因素类型:{sheet_name}:{factor_code}:{factor_name}"
            )
            factor_node = {
                "id": factor_id,
                "type": "因素类型",
                "name": factor_name,
                "code": factor_code,
                "sheet_name": sheet_name,
                "geometry_kinds": sorted(factor_entry["geometry_kinds"]),
                "secondary_category": factor_entry.get("secondary_category"),
            }
            factor_nodes.append(factor_node)
            contains_factor_edges.append(
                {
                    "source": sheet_node["id"],
                    "target": factor_node["id"],
                    "type": "包含因素",
                    "properties": {},
                }
            )
            factor_lookup_by_code.setdefault(factor_code, []).append(factor_node)
            factor_lookup_by_name.setdefault(normalize_text(factor_name) or factor_name, []).append(factor_node)
            factor_count += 1

        sheet_summaries.append(
            {
                "sheet_name": sheet_name,
                "status": "parsed",
                "factor_count": factor_count,
                "header_row_index": header_row,
                "factor_column": factor_column,
                "code_column": code_column,
                "geometry_columns": geometry_columns,
            }
        )

    # 创建未匹配因素类型的默认节点
    unknown_factor_node = {
        "id": "因素类型:unknown",
        "type": "因素类型",
        "name": "未匹配因素类型",
        "code": "unknown",
        "sheet_name": "",
        "geometry_kinds": [],
        "secondary_category": None,
    }
    factor_nodes.append(unknown_factor_node)

    return ClassificationParseResult(
        influence_node=influence_node,
        sheet_nodes=sheet_nodes,
        factor_nodes=factor_nodes,
        factor_lookup_by_code=factor_lookup_by_code,
        factor_lookup_by_name=factor_lookup_by_name,
        contains_factor_edges=contains_factor_edges,
        sheet_summaries=sheet_summaries,
        unknown_factor_node=unknown_factor_node,
    )
