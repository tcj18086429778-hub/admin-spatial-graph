"""
工具函数模块

提供各种通用工具函数：
- 文本标准化和清理
- 几何数据处理
- 类型转换
- 文件操作
"""

from __future__ import annotations

import json
import math
import unicodedata
from collections import Counter
from datetime import datetime
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd


def normalize_text(value: Any) -> str | None:
    """
    标准化文本值

    处理None、NaN，进行NFKC标准化和小写转换

    参数:
        value: 原始值

    返回:
        标准化后的字符串，或None
    """
    if value is None:
        return None
    if isinstance(value, float) and math.isnan(value):
        return None
    text = unicodedata.normalize("NFKC", str(value)).strip()
    if not text:
        return None
    return text.lower()


def marker_is_present(value: Any) -> bool:
    """
    检查几何类型标记是否存在

    过滤空值、反斜杠、nan等无效标记

    参数:
        value: 标记值

    返回:
        有效标记返回True
    """
    if value is None:
        return False
    if isinstance(value, float) and math.isnan(value):
        return False
    text = str(value).strip()
    return text not in {"", "\\", "nan", "None"}


def cleanup_factor_code(value: Any) -> str | None:
    """
    清理因素类型编码

    处理浮点数转字符串时的.0后缀

    参数:
        value: 原始编码值

    返回:
        清理后的字符串编码，或None
    """
    normalized = normalize_text(value)
    if normalized is None:
        return None
    return normalized[:-2] if normalized.endswith(".0") else normalized


def deduplicate_columns(values: list[Any]) -> list[str]:
    """
    对列名进行去重处理

    重复列名添加.1、.2等后缀

    参数:
        values: 原始列名列表

    返回:
        去重后的列名列表
    """
    seen: Counter[str] = Counter()
    result: list[str] = []
    for index, raw_value in enumerate(values):
        base = str(raw_value).strip() if pd.notna(raw_value) else f"col_{index}"
        seen[base] += 1
        result.append(base if seen[base] == 1 else f"{base}.{seen[base] - 1}")
    return result


def pick_first_column(columns: list[str], aliases: tuple[str, ...]) -> str | None:
    """
    从列名列表中查找第一个匹配的列

    参数:
        columns: 可用列名列表
        aliases: 要查找的列名别名

    返回:
        匹配的列名，或None
    """
    for alias in aliases:
        for column in columns:
            if column.strip() == alias:
                return column
    return None


def detect_header_row(raw_frame: pd.DataFrame, factor_aliases: tuple[str, ...], code_aliases: tuple[str, ...]) -> int | None:
    """
    自动探测Excel表头行

    在前8行中查找同时包含因素类型列和代码列的行

    参数:
        raw_frame: 原始数据框
        factor_aliases: 因素类型列的可能名称
        code_aliases: 代码列的可能名称

    返回:
        表头行索引，或None
    """
    for row_index in range(min(8, len(raw_frame))):
        values = [str(value).strip() if pd.notna(value) else "" for value in raw_frame.iloc[row_index].tolist()]
        has_factor = any(alias in values for alias in factor_aliases)
        has_code = any(alias in values for alias in code_aliases)
        if has_factor and has_code:
            return row_index
    return None


def geometry_to_bbox_list(geometry: Any) -> list[float] | None:
    """
    提取几何对象的边界框

    参数:
        geometry: Shapely几何对象

    返回:
        [minx, miny, maxx, maxy]列表，或None
    """
    if geometry is None:
        return None
    bounds = getattr(geometry, "bounds", None)
    if not bounds:
        return None
    return [float(value) for value in bounds]


def geometry_to_centroid_list(geometry: Any) -> list[float] | None:
    """
    提取几何对象的质心

    参数:
        geometry: Shapely几何对象

    返回:
        [x, y]列表，或None
    """
    if geometry is None:
        return None
    if geometry.is_empty:
        return None
    centroid = geometry.centroid
    return [float(centroid.x), float(centroid.y)]


def convert_scalar(value: Any) -> Any:
    """
    将各种类型转换为JSON兼容的标量值

    处理numpy类型、pandas类型、Path、datetime等

    参数:
        value: 原始值

    返回:
        转换后的值
    """
    if value is None:
        return None
    if isinstance(value, float):
        return None if math.isnan(value) else value
    if isinstance(value, (np.integer,)):
        return int(value)
    if isinstance(value, (np.floating,)):
        return None if math.isnan(float(value)) else float(value)
    if isinstance(value, (np.ndarray, list, tuple)):
        return [convert_scalar(item) for item in value]
    if isinstance(value, pd.Timestamp):
        return value.isoformat()
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, Path):
        return str(value)
    return value


def compact_properties(row: pd.Series, excluded_columns: set[str] | None = None) -> dict[str, Any]:
    """
    将数据行转换为紧凑的属性字典

    过滤None值和指定排除的列

    参数:
        row: pandas数据行
        excluded_columns: 需要排除的列名集合

    返回:
        属性字典
    """
    excluded = excluded_columns or set()
    properties: dict[str, Any] = {}
    for column, value in row.items():
        if column in excluded:
            continue
        converted = convert_scalar(value)
        if converted is None:
            continue
        properties[str(column)] = converted
    return properties


def ensure_directory(path: Path) -> None:
    """
    确保目录存在，不存在则创建

    参数:
        path: 目录路径
    """
    path.mkdir(parents=True, exist_ok=True)


def json_dumps(data: Any) -> str:
    """
    序列化为JSON字符串

    支持中文，带缩进格式化

    参数:
        data: 要序列化的数据

    返回:
        JSON字符串
    """
    return json.dumps(data, ensure_ascii=False, indent=2)
