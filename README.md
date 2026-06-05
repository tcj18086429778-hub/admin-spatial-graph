# 行政区划与空间数据实例图谱

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/python-3.10+-blue.svg)](https://www.python.org/downloads/)

行政区划与空间数据实例图谱构建系统，支持从 Excel 分类体系、GPKG 空间数据和行政区划边界数据自动生成知识图谱。

## 功能特性

- **Excel 分类体系解析**：自动探测表头，提取因素类型和编码
- **GPKG 空间数据读取**：逐图层读取 feature，生成数据实例节点
- **行政区划层级构建**：省/市/县三级行政区划树
- **空间相交分析**：自动建立数据实例与行政区的关联
- **多格式输出**：JSON、Mermaid、HTML、验证报告
- **Neo4j 支持**：可选写入 Neo4j 图数据库

## 节点类型

| 节点类型 | 说明 | 数量 |
|----------|------|------|
| 行政区 | 根节点 | 1 |
| 省 | 省级行政区 | 34 |
| 市 | 市级行政区 | 363 |
| 县 | 县/区级行政区 | 2,874 |
| 影响因素 | 根节点 | 1 |
| 分类表 | Excel sheet | 22 |
| 因素类型 | 具体因素类型 | 134 |
| 数据实例 | GPKG feature | 15,326 |

## 边类型

| 边类型 | 说明 | 数量 |
|--------|------|------|
| 下级 | 行政区层级关系 | 3,129 |
| 包含因素 | 分类关系 | 155 |
| 包含数据 | 数据挂载关系 | 15,326 |
| 涉及行政区 | 空间关联关系 | 16,314 |

## 快速开始

### 环境要求

- Python 3.10+
- 依赖库：pandas, geopandas, pyogrio, shapely, neo4j (可选)

### 安装

```bash
cd gpt_5.5
pip install -e .
```

### 运行

```bash
python run_build.py
```

### 写入 Neo4j（可选）

```bash
python run_build.py --neo4j-uri neo4j://localhost:7687 --neo4j-user neo4j --neo4j-password your_password
```

## 输出文件

| 文件 | 说明 |
|------|------|
| `admin_spatial_instance_graph.json` | 图谱主数据 |
| `validation_report.json` | 验证报告 |
| `source_inventory.json` | 数据来源清单 |
| `graph_mermaid.md` | Mermaid 图谱 |
| `graph_visual.html` | HTML 可视化 |

## 数据来源

| 数据源 | 说明 |
|--------|------|
| 选线数据分类体系20260422.xlsx | 分类体系 |
| gaohaiba_features_wgs84_standard.gpkg | 空间数据 |
| GeoToolCN 2.0.1 | 行政区划边界 |

## 项目结构

```
admin-spatial-graph/
├── README.md                           # 项目说明
├── LICENSE                             # MIT 许可证
├── 代码审核报告.md                      # 代码审核文档
├── 最终方案_行政区划与空间数据实例图谱_交接文档.md  # 交接文档
├── 新版图谱_节点和边规划.html           # 规划说明页
└── gpt_5.5/                            # 核心代码
    ├── README.md                       # 详细文档
    ├── build_config.json               # 构建配置
    ├── run_build.py                    # 入口脚本
    ├── pyproject.toml                  # 项目配置
    ├── src/admin_spatial_graph/        # 源代码
    │   ├── config.py                   # 配置加载
    │   ├── excel_parser.py             # Excel 解析
    │   ├── admin_loader.py             # 行政区加载
    │   ├── pipeline.py                 # 主处理流水线
    │   ├── neo4j_writer.py             # Neo4j 写入
    │   ├── output_writer.py            # 输出格式化
    │   └── utils.py                    # 工具函数
    ├── tests/                          # 测试代码
    └── data/admin_boundaries/          # 行政区划数据
```

## 相关项目

- [smart_KG](https://github.com/tcj18086429778-hub/smart_KG) - 电塔选址知识图谱与成本栅格系统

## 许可证

本项目采用 MIT 许可证 - 详见 [LICENSE](LICENSE) 文件

## 作者

- **tcj18086429778-hub** - [GitHub](https://github.com/tcj18086429778-hub)

## 致谢

- [GeoToolCN](https://pypi.org/project/geotool-cn/) - 行政区划边界数据
- [Neo4j](https://neo4j.com/) - 图数据库
