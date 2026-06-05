"""
图谱构建入口脚本

命令行工具，用于：
- 读取配置文件
- 执行图谱构建管线
- 可选写入Neo4j数据库
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

# 设置项目根目录和源码目录
PROJECT_ROOT = Path(__file__).resolve().parent
SRC_DIR = PROJECT_ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from admin_spatial_graph.config import BuildConfig
from admin_spatial_graph.neo4j_writer import write_graph_to_neo4j
from admin_spatial_graph.pipeline import build_graph


def parse_args() -> argparse.Namespace:
    """
    解析命令行参数

    返回:
        参数命名空间
    """
    parser = argparse.ArgumentParser(description="Build the administrative + spatial instance graph.")
    parser.add_argument(
        "--config",
        default=Path(__file__).with_name("build_config.json"),
        type=Path,
        help="Path to the build config JSON file.",
    )
    parser.add_argument("--neo4j-uri", default=None, help="Optional Neo4j URI, for example neo4j://localhost:7687")
    parser.add_argument("--neo4j-user", default=None, help="Optional Neo4j username")
    parser.add_argument("--neo4j-password", default=None, help="Optional Neo4j password")
    parser.add_argument("--neo4j-database", default="neo4j", help="Optional Neo4j database name")
    return parser.parse_args()


def main() -> None:
    """
    主函数

    执行流程：
    1. 解析命令行参数
    2. 加载配置
    3. 执行图谱构建
    4. 输出结果路径
    5. 可选写入Neo4j
    """
    # 解析参数并加载配置
    args = parse_args()
    config = BuildConfig.from_json(args.config)

    # 执行图谱构建
    result = build_graph(config)

    # 输出结果文件路径
    print(f"Graph JSON: {result.graph_json_path}")
    print(f"Validation report: {result.validation_report_path}")
    print(f"Source inventory: {result.source_inventory_path}")
    print(f"Mermaid: {result.mermaid_path}")
    print(f"Visual HTML: {result.visual_html_path}")

    # 如果提供了Neo4j连接信息，则写入数据库
    if args.neo4j_uri and args.neo4j_user and args.neo4j_password:
        write_graph_to_neo4j(
            graph_payload=result.graph_payload,
            uri=args.neo4j_uri,
            user=args.neo4j_user,
            password=args.neo4j_password,
            database=args.neo4j_database,
        )
        print(f"Neo4j import completed into database: {args.neo4j_database}")


if __name__ == "__main__":
    main()
