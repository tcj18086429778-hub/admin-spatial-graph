"""
行政区划数据加载模块

加载省、市、县区三级行政区划GeoJSON数据，生成：
- 行政区根节点
- 省、市、县节点
- 下级关系边（行政区 -> 省 -> 市 -> 县）
- 用于空间相交的县区GeoDataFrame
"""

from __future__ import annotations

import geopandas as gpd

from .config import BuildConfig
from .utils import convert_scalar


def load_admin_boundaries(config: BuildConfig) -> tuple[list[dict], list[dict], gpd.GeoDataFrame, dict]:
    """
    加载行政区划数据

    参数:
        config: 构建配置

    返回:
        (节点列表, 边列表, 县区GeoDataFrame, 摘要信息)元组
    """
    # 读取三级行政区划GeoJSON
    province_frame = gpd.read_file(config.province_geojson_path)
    city_frame = gpd.read_file(config.city_geojson_path)
    district_frame = gpd.read_file(config.district_geojson_path)

    # 确保adcode为字符串类型
    province_frame["adcode"] = province_frame["adcode"].astype(str)
    city_frame["adcode"] = city_frame["adcode"].astype(str)
    district_frame["adcode"] = district_frame["adcode"].astype(str)

    # 建立adcode到行数据的索引
    province_lookup = {row["adcode"]: row for _, row in province_frame.iterrows()}
    city_lookup = {row["adcode"]: row for _, row in city_frame.iterrows()}

    nodes: list[dict] = [
        {
            "id": "行政区:root",
            "type": "行政区",
            "name": "行政区",
            "level": "根",
        }
    ]
    edges: list[dict] = []

    # 生成省级节点，并建立行政区->省的下级关系
    for _, row in province_frame.iterrows():
        adcode = row["adcode"]
        nodes.append(
            {
                "id": _admin_node_id("省", adcode),
                "type": "省",
                "name": row["name"],
                "level": "省",
                "province": row["name"],
                "city": "",
                "county": "",
                "admin_code": adcode,
                "center": convert_scalar(row.get("center")),
                "centroid": convert_scalar(row.get("centroid")),
            }
        )
        edges.append({"source": "行政区:root", "target": _admin_node_id("省", adcode), "type": "下级", "properties": {}})

    # 生成市级节点，并建立省->市的下级关系
    for _, row in city_frame.iterrows():
        adcode = row["adcode"]
        # 根据adcode前2位推断所属省份
        province_code = f"{adcode[:2]}0000"
        province_row = province_lookup.get(province_code)
        province_name = province_row["name"] if province_row is not None else ""
        nodes.append(
            {
                "id": _admin_node_id("市", adcode),
                "type": "市",
                "name": row["name"],
                "level": "市",
                "province": province_name,
                "city": row["name"],
                "county": "",
                "admin_code": adcode,
                "center": convert_scalar(row.get("center")),
                "centroid": convert_scalar(row.get("centroid")),
            }
        )
        if province_row is not None:
            edges.append({"source": _admin_node_id("省", province_code), "target": _admin_node_id("市", adcode), "type": "下级", "properties": {}})

    # 生成县区级节点，并建立市->县区的下级关系
    district_records: list[dict] = []
    for _, row in district_frame.iterrows():
        adcode = row["adcode"]
        # 根据adcode前2位和4位推断所属省和市
        province_code = f"{adcode[:2]}0000"
        city_code = f"{adcode[:4]}00"
        province_row = province_lookup.get(province_code)
        city_row = city_lookup.get(city_code)
        province_name = province_row["name"] if province_row is not None else ""
        city_name = city_row["name"] if city_row is not None else ""

        nodes.append(
            {
                "id": _admin_node_id("县区", adcode),
                "type": "县",
                "name": row["name"],
                "level": "县",
                "province": province_name,
                "city": city_name,
                "county": row["name"],
                "admin_code": adcode,
                "center": convert_scalar(row.get("center")),
                "centroid": convert_scalar(row.get("centroid")),
            }
        )
        if city_row is not None:
            edges.append({"source": _admin_node_id("市", city_code), "target": _admin_node_id("县区", adcode), "type": "下级", "properties": {}})

        # 记录县区数据用于空间相交
        district_records.append(
            {
                "admin_id": _admin_node_id("县区", adcode),
                "admin_code": adcode,
                "name": row["name"],
                "province": province_name,
                "city": city_name,
                "county": row["name"],
                "geometry": row.geometry,
            }
        )

    # 创建用于空间连接的GeoDataFrame
    district_join_frame = gpd.GeoDataFrame(district_records, geometry="geometry", crs=district_frame.crs)
    # 构建摘要信息
    summary = {
        "source": config.admin_source,
        "province_count": int(len(province_frame)),
        "city_count": int(len(city_frame)),
        "county_count": int(len(district_frame)),
        "crs": str(district_frame.crs),
    }
    return nodes, edges, district_join_frame, summary


def _admin_node_id(level: str, adcode: str) -> str:
    """
    生成行政区节点ID

    参数:
        level: 行政区级别（省/市/县）
        adcode: 行政区划代码

    返回:
        格式为"行政区:{level}:{adcode}"的节点ID
    """
    return f"行政区:{level}:{adcode}"
