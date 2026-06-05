"""
图谱构建管线模块

核心模块，负责协调整个图谱构建流程：
1. 解析Excel分类体系
2. 加载行政区划数据
3. 读取GPKG空间数据并生成数据实例
4. 建立因素类型匹配关系
5. 执行空间相交分析建立行政区关联
6. 输出图谱JSON、验证报告和可视化文件
"""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

import geopandas as gpd
import pandas as pd
import pyogrio
from shapely import make_valid

from .admin_loader import load_admin_boundaries
from .config import BuildConfig
from .excel_parser import ClassificationParseResult, parse_classification_excel
from .output_writer import summarize_type_counts, write_json, write_mermaid, write_visual_html
from .utils import compact_properties, convert_scalar, ensure_directory, geometry_to_bbox_list, geometry_to_centroid_list, normalize_text


@dataclass
class BuildResult:
    """
    图谱构建结果

    属性:
        graph_payload: 图谱数据（包含metadata、nodes、edges）
        graph_json_path: 图谱JSON文件路径
        validation_report_path: 验证报告文件路径
        source_inventory_path: 数据来源清单文件路径
        mermaid_path: Mermaid摘要文件路径
        visual_html_path: HTML可视化文件路径
    """
    graph_payload: dict[str, Any]
    graph_json_path: Path
    validation_report_path: Path
    source_inventory_path: Path
    mermaid_path: Path
    visual_html_path: Path


def build_graph(config: BuildConfig) -> BuildResult:
    """
    构建图谱的主函数

    参数:
        config: 构建配置

    返回:
        BuildResult实例，包含图谱数据和输出文件路径
    """
    ensure_directory(config.output_dir)
    classification = parse_classification_excel(config)
    admin_nodes, admin_edges, district_frame, admin_summary = load_admin_boundaries(config)

    nodes = [classification.influence_node] + list(classification.sheet_nodes) + list(classification.factor_nodes) + list(admin_nodes)
    edges = list(classification.contains_factor_edges) + list(admin_edges)

    factor_match_stats = Counter()
    spatial_stats = Counter()
    source_table_stats: dict[str, Counter] = defaultdict(Counter)
    factor_instance_counts: Counter = Counter()
    district_edge_counts: Counter = Counter()
    unknown_examples: list[dict[str, Any]] = []

    layer_list = pyogrio.list_layers(config.gpkg_path)
    gpkg_crs = None

    for layer_name, _geometry_type in layer_list:
        source_table = str(layer_name)
        data_frame = pyogrio.read_dataframe(config.gpkg_path, layer=source_table)
        if gpkg_crs is None:
            gpkg_crs = str(data_frame.crs)
        prepared_instances = _prepare_instances(
            config=config,
            classification=classification,
            source_table=source_table,
            data_frame=data_frame,
            factor_match_stats=factor_match_stats,
            source_table_stats=source_table_stats,
            factor_instance_counts=factor_instance_counts,
            unknown_examples=unknown_examples,
        )
        nodes.extend(prepared_instances["instance_nodes"])
        edges.extend(prepared_instances["factor_edges"])

        spatial_summary = _link_instances_to_districts(
            source_table=source_table,
            data_frame=data_frame,
            district_frame=district_frame,
            edges=edges,
            source_table_stats=source_table_stats,
            spatial_stats=spatial_stats,
            district_edge_counts=district_edge_counts,
        )
        source_table_stats[source_table]["invalid_geometry"] += spatial_summary["invalid_geometry"]
        source_table_stats[source_table]["unmatched_count"] += spatial_summary["unmatched_count"]
        source_table_stats[source_table]["multi_match_count"] += spatial_summary["multi_match_count"]

    graph_payload = {
        "metadata": {
            "generated_at": datetime.now().isoformat(),
            "graph_name": "行政区划与空间数据实例图谱",
            "node_types": ["行政区", "省", "市", "县", "影响因素", "分类表", "因素类型", "数据实例"],
            "edge_types": ["下级", "包含因素", "包含数据", "涉及行政区"],
        },
        "nodes": nodes,
        "edges": edges,
    }

    validation_report = _build_validation_report(
        graph_payload=graph_payload,
        classification=classification,
        admin_summary=admin_summary,
        factor_match_stats=factor_match_stats,
        spatial_stats=spatial_stats,
        source_table_stats=source_table_stats,
        factor_instance_counts=factor_instance_counts,
        district_edge_counts=district_edge_counts,
        unknown_examples=unknown_examples,
    )
    source_inventory = _build_source_inventory(config, admin_summary, gpkg_crs)

    graph_json_path = config.output_dir / "admin_spatial_instance_graph.json"
    validation_report_path = config.output_dir / "validation_report.json"
    source_inventory_path = config.output_dir / "source_inventory.json"
    mermaid_path = config.output_dir / "graph_mermaid.md"
    visual_html_path = config.output_dir / "graph_visual.html"

    write_json(graph_json_path, graph_payload)
    write_json(validation_report_path, validation_report)
    write_json(source_inventory_path, source_inventory)
    write_mermaid(mermaid_path, graph_payload, validation_report)
    write_visual_html(visual_html_path, validation_report, source_inventory)

    return BuildResult(
        graph_payload=graph_payload,
        graph_json_path=graph_json_path,
        validation_report_path=validation_report_path,
        source_inventory_path=source_inventory_path,
        mermaid_path=mermaid_path,
        visual_html_path=visual_html_path,
    )


def _prepare_instances(
    config: BuildConfig,
    classification: ClassificationParseResult,
    source_table: str,
    data_frame: gpd.GeoDataFrame,
    factor_match_stats: Counter,
    source_table_stats: dict[str, Counter],
    factor_instance_counts: Counter,
    unknown_examples: list[dict[str, Any]],
) -> dict[str, Any]:
    """
    为单个GPKG图层准备数据实例节点和因素类型边

    参数:
        config: 构建配置
        classification: Excel分类解析结果
        source_table: GPKG图层名
        data_frame: 图层数据
        factor_match_stats: 因素匹配统计计数器
        source_table_stats: 来源表统计计数器
        factor_instance_counts: 因素实例计数器
        unknown_examples: 未匹配示例列表

    返回:
        包含instance_nodes和factor_edges的字典
    """
    instance_nodes: list[dict[str, Any]] = []
    factor_edges: list[dict[str, Any]] = []

    hinted_sheet = config.layer_sheet_hints.get(source_table)

    for row_index, row in data_frame.iterrows():
        fid = _resolve_feature_id(row, row_index)
        instance_id = f"数据实例:{source_table}:{fid}"
        factor_node, match_method = _match_factor_node(classification, row, hinted_sheet)
        geometry = row.geometry if "geometry" in row.index else None

        if factor_node["id"] == classification.unknown_factor_node["id"] and len(unknown_examples) < 20:
            unknown_examples.append(
                {
                    "source_table": source_table,
                    "instance_id": instance_id,
                    "S_STYP_CD": convert_scalar(row.get("S_STYP_CD")),
                    "S_STYP_NM": convert_scalar(row.get("S_STYP_NM")),
                    "S_TYP_NM": convert_scalar(row.get("S_TYP_NM")),
                }
            )

        factor_match_stats[match_method] += 1
        source_table_stats[source_table]["instance_count"] += 1
        source_table_stats[source_table][f"matched_by_{match_method}"] += 1
        factor_instance_counts[factor_node["id"]] += 1

        instance_node = {
            "id": instance_id,
            "type": "数据实例",
            "name": f"{_display_source_name(source_table)}_{fid}",
            "source_table": source_table,
            "fid": fid,
            "factor_code": factor_node.get("code"),
            "factor_name": factor_node.get("name"),
            "factor_match_method": match_method,
            "geometry_type": geometry.geom_type if geometry is not None else None,
            "bbox": geometry_to_bbox_list(geometry),
            "centroid": geometry_to_centroid_list(geometry),
            "crs": str(data_frame.crs),
            "properties": compact_properties(row, excluded_columns={"geometry"}),
        }

        instance_nodes.append(instance_node)
        factor_edges.append({"source": factor_node["id"], "target": instance_id, "type": "包含数据", "properties": {}})

    return {
        "instance_nodes": instance_nodes,
        "factor_edges": factor_edges,
    }


def _display_source_name(source_table: str) -> str:
    """
    Return a cleaner display name for GPKG layers.

    The raw layer name is still kept in source_table and id for traceability.
    """
    return source_table.removesuffix("WGS84")


def _match_factor_node(classification: ClassificationParseResult, row: pd.Series, hinted_sheet: str | None) -> tuple[dict[str, Any], str]:
    """
    将GPKG数据行匹配到因素类型节点

    匹配优先级：
    1. S_STYP_CD（子类型编码）匹配因素类型code
    2. S_STYP_NM（子类型名称）匹配因素类型name
    3. S_TYP_NM（类型名称）辅助匹配

    参数:
        classification: Excel分类解析结果
        row: GPKG数据行
        hinted_sheet: 图层对应的sheet提示

    返回:
        (因素类型节点, 匹配方法)元组
    """
    code_key = _normalize_code(row.get("S_STYP_CD"))
    name_key = normalize_text(row.get("S_STYP_NM"))
    type_name_key = normalize_text(row.get("S_TYP_NM"))

    if code_key:
        code_hits = classification.factor_lookup_by_code.get(code_key, [])
        narrowed = _narrow_to_sheet(code_hits, hinted_sheet)
        narrowed = _narrow_to_name(narrowed, name_key)
        if len(narrowed) == 1:
            return narrowed[0], "code"

    if name_key:
        name_hits = classification.factor_lookup_by_name.get(name_key, [])
        narrowed = _narrow_to_sheet(name_hits, hinted_sheet)
        if len(narrowed) == 1:
            return narrowed[0], "name"

    if type_name_key:
        type_hits = classification.factor_lookup_by_name.get(type_name_key, [])
        narrowed = _narrow_to_sheet(type_hits, hinted_sheet)
        if len(narrowed) == 1:
            return narrowed[0], "type_name"

    return classification.unknown_factor_node, "unknown"


def _narrow_to_sheet(candidates: list[dict[str, Any]], hinted_sheet: str | None) -> list[dict[str, Any]]:
    """
    根据sheet提示缩小候选因素类型范围

    参数:
        candidates: 候选因素类型列表
        hinted_sheet: 提示的sheet名称

    返回:
        过滤后的候选列表，若无匹配则返回原列表
    """
    if hinted_sheet is None or not candidates:
        return candidates
    narrowed = [candidate for candidate in candidates if candidate.get("sheet_name") == hinted_sheet]
    return narrowed or candidates


def _narrow_to_name(candidates: list[dict[str, Any]], normalized_name: str | None) -> list[dict[str, Any]]:
    """
    根据名称缩小候选因素类型范围

    参数:
        candidates: 候选因素类型列表
        normalized_name: 标准化后的名称

    返回:
        过滤后的候选列表，若无匹配则返回原列表
    """
    if normalized_name is None or len(candidates) <= 1:
        return candidates
    narrowed = [candidate for candidate in candidates if normalize_text(candidate.get("name")) == normalized_name]
    return narrowed or candidates


def _resolve_feature_id(row: pd.Series, row_index: int) -> int:
    """
    解析feature的唯一标识符

    按优先级尝试从S_ID、fid、FID、OBJECTID字段获取，否则使用行索引

    参数:
        row: 数据行
        row_index: 行索引

    返回:
        feature的整数ID
    """
    for candidate in ("S_ID", "fid", "FID", "OBJECTID"):
        value = row.get(candidate)
        if value is None:
            continue
        try:
            return int(value)
        except (TypeError, ValueError):
            continue
    return int(row_index)


def _normalize_code(value: Any) -> str | None:
    """
    标准化因素类型编码

    处理浮点数转字符串时的.0后缀

    参数:
        value: 原始编码值

    返回:
        标准化后的字符串编码，或None
    """
    normalized = normalize_text(value)
    if normalized is None:
        return None
    return normalized[:-2] if normalized.endswith(".0") else normalized


def _link_instances_to_districts(
    source_table: str,
    data_frame: gpd.GeoDataFrame,
    district_frame: gpd.GeoDataFrame,
    edges: list[dict[str, Any]],
    source_table_stats: dict[str, Counter],
    spatial_stats: Counter,
    district_edge_counts: Counter,
) -> dict[str, int]:
    """
    将数据实例与行政区建立空间关联

    使用空间相交(intersects)判断数据实例与哪些县区相交，并建立"涉及行政区"边

    参数:
        source_table: 来源表名
        data_frame: GPKG数据
        district_frame: 县区边界数据
        edges: 边列表（会被修改）
        source_table_stats: 来源表统计
        spatial_stats: 空间关联统计
        district_edge_counts: 县区边计数

    返回:
        包含invalid_geometry、unmatched_count、multi_match_count的字典
    """
    if data_frame.empty:
        return {"invalid_geometry": 0, "unmatched_count": 0, "multi_match_count": 0}

    link_frame = data_frame[["geometry"]].copy()
    link_frame["instance_id"] = [f"数据实例:{source_table}:{_resolve_feature_id(row, index)}" for index, row in data_frame.iterrows()]
    link_frame["geometry_valid"] = link_frame.geometry.notna() & ~link_frame.geometry.is_empty
    link_frame.loc[link_frame["geometry_valid"] & ~link_frame.geometry.is_valid, "geometry"] = link_frame.loc[
        link_frame["geometry_valid"] & ~link_frame.geometry.is_valid, "geometry"
    ].map(make_valid)

    valid_frame = link_frame[link_frame["geometry_valid"]].copy()
    invalid_count = int((~link_frame["geometry_valid"]).sum())
    spatial_stats["invalid_geometry"] += invalid_count

    if valid_frame.empty:
        return {"invalid_geometry": invalid_count, "unmatched_count": 0, "multi_match_count": 0}

    joined = gpd.sjoin(
        valid_frame[["instance_id", "geometry"]],
        district_frame[["admin_id", "name", "province", "city", "county", "geometry"]],
        how="left",
        predicate="intersects",
    )

    grouped_matches: dict[str, list[dict[str, str]]] = defaultdict(list)
    for _, match in joined.dropna(subset=["admin_id"]).iterrows():
        grouped_matches[match["instance_id"]].append(
            {
                "admin_id": match["admin_id"],
                "name": match["name"],
                "province": match["province"],
                "city": match["city"],
                "county": match["county"],
            }
        )

    unmatched_count = 0
    multi_match_count = 0
    for instance_id in valid_frame["instance_id"].tolist():
        match_rows = grouped_matches.get(instance_id, [])
        if not match_rows:
            unmatched_count += 1
            spatial_stats["unmatched"] += 1
            continue

        unique_rows = {row["admin_id"]: row for row in match_rows}
        if len(unique_rows) > 1:
            multi_match_count += 1
            spatial_stats["multi_match"] += 1
        else:
            spatial_stats["linked"] += 1

        for admin_id, row in unique_rows.items():
            edges.append(
                {
                    "source": instance_id,
                    "target": admin_id,
                    "type": "涉及行政区",
                    "properties": {
                        "admin_level": "县",
                        "province": row["province"],
                        "city": row["city"],
                        "county": row["county"],
                    },
                }
            )
            source_table_stats[source_table]["county_edge_count"] += 1
            district_edge_counts[admin_id] += 1

    return {
        "invalid_geometry": invalid_count,
        "unmatched_count": unmatched_count,
        "multi_match_count": multi_match_count,
    }


def _build_validation_report(
    graph_payload: dict[str, Any],
    classification: ClassificationParseResult,
    admin_summary: dict[str, Any],
    factor_match_stats: Counter,
    spatial_stats: Counter,
    source_table_stats: dict[str, Counter],
    factor_instance_counts: Counter,
    district_edge_counts: Counter,
    unknown_examples: list[dict[str, Any]],
) -> dict[str, Any]:
    """
    构建验证报告

    包含节点/边计数、因素匹配率、空间关联统计、高频因素/县区等信息

    参数:
        graph_payload: 图谱数据
        classification: Excel分类解析结果
        admin_summary: 行政区划摘要
        factor_match_stats: 因素匹配统计
        spatial_stats: 空间关联统计
        source_table_stats: 来源表统计
        factor_instance_counts: 因素实例计数
        district_edge_counts: 县区边计数
        unknown_examples: 未匹配示例

    返回:
        验证报告字典
    """
    node_counts = summarize_type_counts(graph_payload["nodes"], "type")
    edge_counts = summarize_type_counts(graph_payload["edges"], "type")

    total_instances = sum(factor_match_stats.values())
    matched_instances = total_instances - factor_match_stats.get("unknown", 0)
    linked_instances = spatial_stats.get("linked", 0) + spatial_stats.get("multi_match", 0)
    spatial_denominator = linked_instances + spatial_stats.get("unmatched", 0)

    orphan_instance_count = _count_orphan_instances(graph_payload)
    duplicate_node_ids = _count_duplicate_ids(graph_payload["nodes"])

    top_factors = []
    factor_lookup = {node["id"]: node for node in graph_payload["nodes"] if node["type"] == "因素类型"}
    for factor_id, instance_count in factor_instance_counts.most_common(20):
        factor_node = factor_lookup.get(factor_id)
        if factor_node is None:
            continue
        top_factors.append(
            {
                "id": factor_id,
                "name": factor_node["name"],
                "code": factor_node["code"],
                "sheet_name": factor_node.get("sheet_name"),
                "instance_count": instance_count,
            }
        )

    district_lookup = {node["id"]: node for node in graph_payload["nodes"] if node["type"] == "县"}
    top_districts = []
    for admin_id, edge_count in district_edge_counts.most_common(20):
        district_node = district_lookup.get(admin_id)
        if district_node is None:
            continue
        top_districts.append(
            {
                "id": admin_id,
                "name": district_node["name"],
                "province": district_node["province"],
                "city": district_node["city"],
                "instance_edge_count": edge_count,
            }
        )

    source_table_rows = []
    for source_table, stats in sorted(source_table_stats.items()):
        source_table_rows.append(
            {
                "source_table": source_table,
                "instance_count": stats.get("instance_count", 0),
                "matched_by_code": stats.get("matched_by_code", 0),
                "matched_by_name": stats.get("matched_by_name", 0),
                "matched_by_type_name": stats.get("matched_by_type_name", 0),
                "unknown_count": stats.get("matched_by_unknown", 0),
                "county_edge_count": stats.get("county_edge_count", 0),
                "invalid_geometry": stats.get("invalid_geometry", 0),
                "unmatched_count": stats.get("unmatched_count", 0),
                "multi_match_count": stats.get("multi_match_count", 0),
            }
        )

    return {
        "generated_at": datetime.now().isoformat(),
        "requirements": {
            "node_types_only": sorted(set(node["type"] for node in graph_payload["nodes"])),
            "edge_types_only": sorted(set(edge["type"] for edge in graph_payload["edges"])),
            "orphan_data_instances": orphan_instance_count,
            "every_instance_has_spatial_summary": _every_instance_has_spatial_summary(graph_payload),
            "duplicate_node_ids": duplicate_node_ids,
        },
        "classification": {
            "sheet_count": len(classification.sheet_nodes),
            "factor_count": len([node for node in classification.factor_nodes if node["id"] != classification.unknown_factor_node["id"]]),
            "sheet_summaries": classification.sheet_summaries,
        },
        "admin_data": admin_summary,
        "node_counts": node_counts,
        "edge_counts": edge_counts,
        "factor_matching": {
            "total_instances": total_instances,
            "matched_by_code": factor_match_stats.get("code", 0),
            "matched_by_name": factor_match_stats.get("name", 0),
            "matched_by_type_name": factor_match_stats.get("type_name", 0),
            "unknown_count": factor_match_stats.get("unknown", 0),
            "matched_rate": (matched_instances / total_instances) if total_instances else 0.0,
            "unknown_rate": (factor_match_stats.get("unknown", 0) / total_instances) if total_instances else 0.0,
            "unknown_examples": unknown_examples,
        },
        "spatial_linking": {
            "linked": spatial_stats.get("linked", 0),
            "multi_match": spatial_stats.get("multi_match", 0),
            "unmatched": spatial_stats.get("unmatched", 0),
            "invalid_geometry": spatial_stats.get("invalid_geometry", 0),
            "linked_rate": (linked_instances / spatial_denominator) if spatial_denominator else 0.0,
            "status_model": ["linked", "multi_match", "unmatched", "invalid_geometry"],
        },
        "source_table_stats": source_table_rows,
        "top_factors": top_factors,
        "top_districts": top_districts,
    }


def _count_orphan_instances(graph_payload: dict[str, Any]) -> int:
    """
    统计孤立的数据实例数量（没有挂到任何因素类型下的实例）

    参数:
        graph_payload: 图谱数据

    返回:
        孤立实例数量
    """
    factor_targets = {edge["target"] for edge in graph_payload["edges"] if edge["type"] == "包含数据"}
    orphan_count = 0
    for node in graph_payload["nodes"]:
        if node["type"] != "数据实例":
            continue
        if node["id"] not in factor_targets:
            orphan_count += 1
    return orphan_count


def _every_instance_has_spatial_summary(graph_payload: dict[str, Any]) -> bool:
    """
    检查是否每个数据实例都有空间摘要字段

    参数:
        graph_payload: 图谱数据

    返回:
        所有实例都有空间摘要则返回True
    """
    required_keys = {"geometry_type", "bbox", "centroid", "crs"}
    for node in graph_payload["nodes"]:
        if node["type"] == "数据实例" and not required_keys.issubset(node.keys()):
            return False
    return True


def _count_duplicate_ids(nodes: list[dict[str, Any]]) -> int:
    """
    统计重复的节点ID数量

    参数:
        nodes: 节点列表

    返回:
        重复ID的数量
    """
    counter = Counter(node["id"] for node in nodes)
    return sum(count - 1 for count in counter.values() if count > 1)


def _build_source_inventory(config: BuildConfig, admin_summary: dict[str, Any], gpkg_crs: str | None) -> dict[str, Any]:
    """
    构建数据来源清单

    记录各数据源文件的路径、大小、修改时间等信息

    参数:
        config: 构建配置
        admin_summary: 行政区划摘要
        gpkg_crs: GPKG坐标系

    返回:
        数据来源清单字典
    """
    def file_metadata(path: Path) -> dict[str, Any]:
        stat = path.stat()
        return {
            "path": str(path),
            "size_bytes": stat.st_size,
            "last_modified": datetime.fromtimestamp(stat.st_mtime).isoformat(),
        }

    return {
        "generated_at": datetime.now().isoformat(),
        "files": {
            "excel": file_metadata(config.excel_path),
            "gpkg": {**file_metadata(config.gpkg_path), "crs": gpkg_crs},
            "admin_json": file_metadata(config.admin_json_path),
            "admin_province_geojson": file_metadata(config.province_geojson_path),
            "admin_city_geojson": file_metadata(config.city_geojson_path),
            "admin_district_geojson": file_metadata(config.district_geojson_path),
        },
        "admin_source": admin_summary["source"],
    }
