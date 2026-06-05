"""
Neo4j写入模块

将图谱数据写入Neo4j数据库，包括：
- 创建节点（仅保留业务标签）
- 创建关系
- 设置唯一性约束

支持批量写入以提高性能
"""

from __future__ import annotations

import json
from itertools import islice
from collections import defaultdict
from typing import Any, Iterable

from neo4j import GraphDatabase


# 允许的节点类型
ALLOWED_NODE_TYPES = ("行政区", "省", "市", "县", "影响因素", "分类表", "因素类型", "数据实例")
# 允许的边类型
ALLOWED_EDGE_TYPES = ("下级", "包含因素", "包含数据", "涉及行政区")
NODE_ID_CONSTRAINTS = {
    "行政区": "node_id_xingzhengqu",
    "省": "node_id_sheng",
    "市": "node_id_shi",
    "县": "node_id_xian",
    "影响因素": "node_id_yingxiangyinsu",
    "分类表": "node_id_fenleibiao",
    "因素类型": "node_id_yinsuleixing",
    "数据实例": "node_id_shujushili",
}


def write_graph_to_neo4j(graph_payload: dict[str, Any], uri: str, user: str, password: str, database: str = "neo4j", batch_size: int = 500) -> None:
    """
    将图谱数据写入Neo4j

    参数:
        graph_payload: 图谱数据（包含nodes和edges）
        uri: Neo4j连接URI
        user: 用户名
        password: 密码
        database: 数据库名
        batch_size: 批量写入大小
    """
    driver = GraphDatabase.driver(uri, auth=(user, password))
    try:
        with driver.session(database=database) as session:
            session.run("DROP CONSTRAINT graph_node_id IF EXISTS")
            for node_type in ALLOWED_NODE_TYPES:
                session.run(
                    f"CREATE CONSTRAINT {NODE_ID_CONSTRAINTS[node_type]} IF NOT EXISTS "
                    f"FOR (n:`{node_type}`) REQUIRE n.id IS UNIQUE"
                )

            # 按类型批量写入节点
            for node_type in ALLOWED_NODE_TYPES:
                rows = [_serialize_node_for_neo4j(node) for node in graph_payload["nodes"] if node["type"] == node_type]
                if not rows:
                    continue
                # 使用MERGE确保幂等性（重复导入不会创建重复节点）
                query = f"""
                UNWIND $rows AS row
                MERGE (n:`{node_type}` {{id: row.id}})
                SET n = row
                REMOVE n:GraphNode
                """
                for batch in _chunked(rows, batch_size):
                    session.run(query, rows=batch)

            # 按起点/终点标签分组写入关系，避免依赖通用 GraphNode 标签。
            for edge_type, source_type, target_type, rows in _group_edge_rows(graph_payload):
                query = f"""
                UNWIND $rows AS row
                MATCH (source:`{source_type}` {{id: row.source}})
                MATCH (target:`{target_type}` {{id: row.target}})
                MERGE (source)-[r:`{edge_type}`]->(target)
                SET r += row.properties
                """
                for batch in _chunked(rows, batch_size):
                    session.run(query, rows=batch)
    finally:
        driver.close()


def _serialize_node_for_neo4j(record: dict[str, Any]) -> dict[str, Any]:
    """
    将节点数据序列化为Neo4j兼容格式

    处理嵌套字典和复杂列表，将其转为JSON字符串

    参数:
        record: 节点数据

    返回:
        序列化后的字典
    """
    converted: dict[str, Any] = {}
    for key, value in record.items():
        if isinstance(value, dict):
            # 嵌套字典转JSON字符串
            converted[key] = json.dumps(value, ensure_ascii=False)
        elif isinstance(value, list):
            # 简单类型列表保持原样，复杂列表转JSON字符串
            if all(isinstance(item, (str, int, float, bool)) or item is None for item in value):
                converted[key] = value
            else:
                converted[key] = json.dumps(value, ensure_ascii=False)
        else:
            converted[key] = value
    return converted


def _serialize_edge_for_neo4j(record: dict[str, Any]) -> dict[str, Any]:
    """
    将边数据序列化为Neo4j兼容格式

    参数:
        record: 边数据

    返回:
        序列化后的字典
    """
    return {
        "source": record["source"],
        "target": record["target"],
        "type": record["type"],
        "properties": {key: _serialize_edge_value(value) for key, value in record.get("properties", {}).items()},
    }


def _group_edge_rows(graph_payload: dict[str, Any]) -> Iterable[tuple[str, str, str, list[dict[str, Any]]]]:
    """
    按边类型、起点标签、终点标签分组。

    这样关系写入时可以直接使用业务标签做 MATCH，不再依赖 GraphNode 通用标签。
    """
    node_type_by_id = {node["id"]: node["type"] for node in graph_payload["nodes"]}
    grouped: dict[tuple[str, str, str], list[dict[str, Any]]] = defaultdict(list)

    for edge in graph_payload["edges"]:
        edge_type = edge["type"]
        if edge_type not in ALLOWED_EDGE_TYPES:
            continue
        source_type = node_type_by_id[edge["source"]]
        target_type = node_type_by_id[edge["target"]]
        grouped[(edge_type, source_type, target_type)].append(_serialize_edge_for_neo4j(edge))

    for key, rows in grouped.items():
        yield key[0], key[1], key[2], rows


def _serialize_edge_value(value: Any) -> Any:
    """
    序列化边属性值

    参数:
        value: 属性值

    返回:
        序列化后的值
    """
    if isinstance(value, (dict, list)):
        return json.dumps(value, ensure_ascii=False)
    return value


def _chunked(rows: list[dict[str, Any]], batch_size: int) -> Iterable[list[dict[str, Any]]]:
    """
    将列表分割为指定大小的批次

    参数:
        rows: 数据列表
        batch_size: 批次大小

    返回:
        批次列表的迭代器
    """
    iterator = iter(rows)
    while True:
        batch = list(islice(iterator, batch_size))
        if not batch:
            return
        yield batch
