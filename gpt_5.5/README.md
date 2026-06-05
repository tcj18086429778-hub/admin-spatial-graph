# 行政区划与空间数据实例图谱

这个目录实现了你确认过的新版图谱方案，目标是把：

- 行政区
- 省
- 市
- 县
- 影响因素
- 分类表
- 因素类型
- 数据实例

以及：

- 下级
- 包含因素
- 包含数据
- 涉及行政区

统一构建成一份可验证、可导出、可选写入 Neo4j 的图谱。

## 当前实现

- 读取 Excel 分类体系并自动探测真实表头，生成 `影响因素 -> 分类表 -> 因素类型` 层级
- 兼容 `因素类型` 和 `要素中类` 两种因素列
- 读取 GPKG 所有图层，逐条 feature 生成 `数据实例`
- `数据实例.name` 自动去掉图层名末尾的 `WGS84`，保留 `source_table` 作为原始图层名
- 将 `geometry_type`、`bbox`、`centroid`、`crs` 作为 `数据实例` 属性写入
- 按 `S_STYP_CD -> S_STYP_NM -> S_TYP_NM/layer hint` 匹配到因素类型
- 读取本地省/市/县边界数据，生成 `行政区 -> 省 -> 市 -> 县` 层级
- 使用县级空间相交生成 `数据实例 -> 涉及行政区 -> 县`
- 输出 JSON / Mermaid / HTML / 验证报告 / 来源清单

## 行政区数据

项目内已经内置离线边界数据：

- `data/admin_boundaries/geotoolcn/china_province.geojson`
- `data/admin_boundaries/geotoolcn/china_city.geojson`
- `data/admin_boundaries/geotoolcn/china_district.geojson`
- `data/admin_boundaries/geotoolcn/china_admin.json`

来源：

- [GeoToolCN 2.0.1](https://pypi.org/project/geotool-cn/)

## 运行

```powershell
cd C:\Users\11215\Desktop\问数_图谱化\gpt_5.5
python .\run_build.py
```

如果需要写入 Neo4j：

```powershell
python .\run_build.py --neo4j-uri neo4j://localhost:7687 --neo4j-user neo4j --neo4j-password qqqq1111
```

## 内网访问 Neo4j

当前本机 Neo4j 已配置为内网可访问：

```text
Browser: http://10.10.4.21:7474
Bolt: neo4j://10.10.4.21:7687
User: neo4j
Password: qqqq1111
```

另一台公司内网电脑访问 `http://10.10.4.21:7474` 即可打开图谱。若本机内网 IP 变化，需要同步更新 `D:\Neo4j\neo4j-community-5.26.23\conf\neo4j.conf` 中的 `server.default_advertised_address`。

## 输出

默认输出到 `output/`：

- `admin_spatial_instance_graph.json`
- `validation_report.json`
- `source_inventory.json`
- `graph_mermaid.md`
- `graph_visual.html`

## Neo4j Browser 配色

项目提供了 Neo4j Browser 样式文件：

```text
C:\Users\11215\Desktop\问数_图谱化\gpt_5.5\neo4j-browser-style.grass
```

当前版本不再写入通用标签 `GraphNode`，只保留业务标签。因此 Neo4j Browser 在执行 `:style reset` 后，会直接使用它自带的按标签配色系统。

如果你想使用项目自定义配色，再打开 Browser 输入 `:style`，把上面的 `.grass` 文件内容粘贴进去并保存，即可按业务标签显示不同颜色：

- `行政区`：深蓝色
- `省`：蓝色
- `市`：浅蓝色
- `县`：淡蓝色
- `影响因素`：深绿色
- `分类表`：绿色
- `因素类型`：橙色
- `数据实例`：红色

## 测试

```powershell
cd C:\Users\11215\Desktop\问数_图谱化\gpt_5.5
python -m pytest
```
