"""
配置模块

定义图谱构建所需的配置项，包括：
- 数据源路径（Excel、GPKG、行政区划数据）
- 输出目录
- 列名别名映射
- 图层与sheet的对应关系
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path


@dataclass(frozen=True)
class BuildConfig:
    """
    图谱构建配置类

    属性:
        project_root: 项目根目录
        excel_path: 分类体系Excel文件路径
        gpkg_path: GPKG空间数据文件路径
        admin_data_dir: 行政区划数据目录
        output_dir: 输出目录
        excluded_sheets: 需要排除的Excel sheet名称列表
        factor_column_aliases: 因素类型列的可能名称
        code_column_aliases: 代码列的可能名称
        secondary_factor_aliases: 二级因素列的可能名称
        geometry_columns: 几何类型标记列（点/线/面）
        layer_sheet_hints: GPKG图层到Excel sheet的映射提示
        admin_source: 行政区划数据来源信息
    """
    project_root: Path
    excel_path: Path
    gpkg_path: Path
    admin_data_dir: Path
    output_dir: Path
    excluded_sheets: tuple[str, ...] = ("选线要素分类及代码",)
    factor_column_aliases: tuple[str, ...] = ("因素类型", "要素中类", "要素类型")
    code_column_aliases: tuple[str, ...] = ("代码",)
    secondary_factor_aliases: tuple[str, ...] = ("二层因素", "要素大类", "要素中类")
    geometry_columns: tuple[str, ...] = ("点", "线", "面")
    layer_sheet_hints: dict[str, str] = field(default_factory=dict)
    admin_source: dict[str, str] = field(default_factory=dict)

    @classmethod
    def from_json(cls, path: str | Path) -> "BuildConfig":
        """
        从JSON配置文件加载配置

        参数:
            path: 配置文件路径

        返回:
            BuildConfig实例
        """
        config_path = Path(path).resolve()
        with config_path.open("r", encoding="utf-8") as handle:
            payload = json.load(handle)
        project_root = config_path.parent
        return cls(
            project_root=project_root,
            excel_path=Path(payload["excel_path"]).resolve(),
            gpkg_path=Path(payload["gpkg_path"]).resolve(),
            admin_data_dir=_resolve_path(project_root, payload["admin_data_dir"]),
            output_dir=_resolve_path(project_root, payload["output_dir"]),
            excluded_sheets=tuple(payload.get("excluded_sheets", ["选线要素分类及代码"])),
            layer_sheet_hints=dict(payload.get("layer_sheet_hints", {})),
            admin_source=dict(payload.get("admin_source", {})),
        )

    @property
    def admin_json_path(self) -> Path:
        """行政区划综合JSON文件路径"""
        return self.admin_data_dir / "china_admin.json"

    @property
    def province_geojson_path(self) -> Path:
        """省级行政区GeoJSON文件路径"""
        return self.admin_data_dir / "china_province.geojson"

    @property
    def city_geojson_path(self) -> Path:
        """市级行政区GeoJSON文件路径"""
        return self.admin_data_dir / "china_city.geojson"

    @property
    def district_geojson_path(self) -> Path:
        """县区级行政区GeoJSON文件路径"""
        return self.admin_data_dir / "china_district.geojson"


def _resolve_path(project_root: Path, value: str) -> Path:
    """
    解析路径，支持绝对路径和相对路径

    参数:
        project_root: 项目根目录
        value: 路径字符串

    返回:
        解析后的绝对路径
    """
    candidate = Path(value)
    if candidate.is_absolute():
        return candidate.resolve()
    return (project_root / candidate).resolve()
