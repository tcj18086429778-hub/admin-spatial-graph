"""
输出写入模块

负责将图谱数据写入各种格式：
- JSON：全量图谱数据
- Mermaid：图谱结构摘要（适合文档展示）
- HTML：可视化摘要页面（含统计表格）
"""

from __future__ import annotations

from collections import Counter
from pathlib import Path
from typing import Any

from .utils import json_dumps


def write_json(path: Path, payload: Any) -> None:
    """
    写入JSON文件

    参数:
        path: 输出文件路径
        payload: 要写入的数据
    """
    path.write_text(json_dumps(payload), encoding="utf-8")


def write_mermaid(path: Path, payload: dict[str, Any], validation_report: dict[str, Any]) -> None:
    """
    写入Mermaid摘要文件

    生成图谱结构摘要和高频因素/县列表

    参数:
        path: 输出文件路径
        payload: 图谱数据
        validation_report: 验证报告
    """
    node_counts = validation_report["node_counts"]
    edge_counts = validation_report["edge_counts"]
    top_factors = validation_report["top_factors"][:10]
    top_districts = validation_report["top_districts"][:10]

    lines = [
        "# 图谱 Mermaid 摘要",
        "",
        "全量图谱规模较大，不适合直接展开成完整 Mermaid 图。",
        "下面输出的是结构摘要 + 高频因素/县样例。",
        "",
        "```mermaid",
        "graph TD",
        f'  admin["行政区 {node_counts.get("行政区", 0)}"] --> province["省 {node_counts.get("省", 0)}"]',
        f'  province --> city["市 {node_counts.get("市", 0)}"]',
        f'  city --> county["县 {node_counts.get("县", 0)}"]',
        f'  influence["影响因素 {node_counts.get("影响因素", 0)}"] --> sheet["分类表 {node_counts.get("分类表", 0)}"]',
        f'  sheet --> factor["因素类型 {node_counts.get("因素类型", 0)}"]',
        f'  factor --> instance["数据实例 {node_counts.get("数据实例", 0)}"]',
        f'  instance --> county',
        "```",
        "",
        "## 边计数",
        "",
    ]
    for edge_type, count in edge_counts.items():
        lines.append(f"- `{edge_type}`: {count}")
    lines.append("")
    lines.append("## 高频因素类型（按实例数）")
    lines.append("")
    for item in top_factors:
        lines.append(f"- `{item['name']}` ({item['code']}, {item['sheet_name']}): {item['instance_count']}")
    lines.append("")
    lines.append("## 高频县（按涉及行政区边数）")
    lines.append("")
    for item in top_districts:
        lines.append(f"- `{item['name']}` / `{item['city']}` / `{item['province']}`: {item['instance_edge_count']}")
    path.write_text("\n".join(lines), encoding="utf-8")


def write_visual_html(path: Path, validation_report: dict[str, Any], source_inventory: dict[str, Any]) -> None:
    """
    写入HTML可视化摘要页面

    生成包含统计卡片、高频因素表格、来源表统计等内容的HTML页面

    参数:
        path: 输出文件路径
        validation_report: 验证报告
        source_inventory: 数据来源清单
    """
    node_counts = validation_report["node_counts"]
    edge_counts = validation_report["edge_counts"]
    top_factors = validation_report["top_factors"][:15]
    top_districts = validation_report["top_districts"][:15]
    layer_stats = validation_report["source_table_stats"][:20]

    html = f"""<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>行政区划与空间数据实例图谱</title>
  <style>
    :root {{
      --bg: #f5f7fb;
      --panel: #ffffff;
      --line: #dbe3ee;
      --text: #1f2a37;
      --muted: #56657a;
      --blue: #2563eb;
      --green: #0f766e;
      --amber: #b45309;
    }}
    * {{ box-sizing: border-box; }}
    body {{ margin: 0; font-family: "Microsoft YaHei", "PingFang SC", sans-serif; background: linear-gradient(180deg, #f8fbff 0%, var(--bg) 100%); color: var(--text); }}
    main {{ max-width: 1280px; margin: 0 auto; padding: 32px 24px 48px; }}
    h1 {{ margin: 0 0 8px; font-size: 32px; }}
    p.lead {{ margin: 0 0 24px; color: var(--muted); line-height: 1.7; }}
    .grid {{ display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 16px; margin-bottom: 24px; }}
    .card {{ background: var(--panel); border: 1px solid var(--line); border-radius: 14px; padding: 18px; box-shadow: 0 10px 30px rgba(15, 23, 42, 0.05); }}
    .k {{ font-size: 13px; color: var(--muted); margin-bottom: 10px; }}
    .v {{ font-size: 28px; font-weight: 700; }}
    .section {{ margin-top: 24px; }}
    .section h2 {{ font-size: 20px; margin: 0 0 12px; }}
    table {{ width: 100%; border-collapse: collapse; background: var(--panel); border: 1px solid var(--line); border-radius: 14px; overflow: hidden; }}
    th, td {{ padding: 10px 12px; border-bottom: 1px solid var(--line); text-align: left; vertical-align: top; font-size: 14px; }}
    th {{ background: #edf3fb; }}
    tr:last-child td {{ border-bottom: 0; }}
    code {{ background: #eef4ff; padding: 2px 6px; border-radius: 6px; }}
    .two {{ display: grid; grid-template-columns: 1fr 1fr; gap: 16px; }}
    @media (max-width: 960px) {{
      .grid, .two {{ grid-template-columns: 1fr; }}
    }}
  </style>
</head>
<body>
  <main>
    <h1>行政区划与空间数据实例图谱</h1>
    <p class="lead">这个页面展示本次构建结果的摘要，而不是把全量图谱直接渲染到浏览器。全量图谱已输出为 JSON。</p>

    <section class="grid">
      <div class="card"><div class="k">影响因素</div><div class="v">{node_counts.get("影响因素", 0)}</div></div>
      <div class="card"><div class="k">分类表</div><div class="v">{node_counts.get("分类表", 0)}</div></div>
      <div class="card"><div class="k">因素类型</div><div class="v">{node_counts.get("因素类型", 0)}</div></div>
      <div class="card"><div class="k">数据实例</div><div class="v">{node_counts.get("数据实例", 0)}</div></div>
    </section>

    <section class="grid">
      <div class="card"><div class="k">行政区根节点</div><div class="v">{node_counts.get("行政区", 0)}</div></div>
      <div class="card"><div class="k">省</div><div class="v">{node_counts.get("省", 0)}</div></div>
      <div class="card"><div class="k">市</div><div class="v">{node_counts.get("市", 0)}</div></div>
      <div class="card"><div class="k">县</div><div class="v">{node_counts.get("县", 0)}</div></div>
    </section>

    <section class="grid">
      <div class="card"><div class="k">涉及行政区边</div><div class="v">{edge_counts.get("涉及行政区", 0)}</div></div>
      <div class="card"><div class="k">因素匹配率</div><div class="v">{validation_report["factor_matching"]["matched_rate"]:.2%}</div></div>
      <div class="card"><div class="k">县命中率</div><div class="v">{validation_report["spatial_linking"]["linked_rate"]:.2%}</div></div>
      <div class="card"><div class="k">空间摘要位置</div><div class="v">实例属性</div></div>
    </section>

    <section class="section two">
      <div>
        <h2>高频因素类型</h2>
        <table>
          <thead><tr><th>因素类型</th><th>代码</th><th>分类表</th><th>实例数</th></tr></thead>
          <tbody>
            {"".join(f"<tr><td>{item['name']}</td><td><code>{item['code']}</code></td><td>{item['sheet_name']}</td><td>{item['instance_count']}</td></tr>" for item in top_factors)}
          </tbody>
        </table>
      </div>
      <div>
        <h2>高频县</h2>
        <table>
          <thead><tr><th>县</th><th>市</th><th>省</th><th>涉及实例边数</th></tr></thead>
          <tbody>
            {"".join(f"<tr><td>{item['name']}</td><td>{item['city']}</td><td>{item['province']}</td><td>{item['instance_edge_count']}</td></tr>" for item in top_districts)}
          </tbody>
        </table>
      </div>
    </section>

    <section class="section">
      <h2>来源表统计</h2>
      <table>
        <thead><tr><th>来源表</th><th>实例数</th><th>按代码匹配</th><th>按名称匹配</th><th>unknown</th><th>涉及县边数</th></tr></thead>
        <tbody>
          {"".join(f"<tr><td>{item['source_table']}</td><td>{item['instance_count']}</td><td>{item['matched_by_code']}</td><td>{item['matched_by_name']}</td><td>{item['unknown_count']}</td><td>{item['county_edge_count']}</td></tr>" for item in layer_stats)}
        </tbody>
      </table>
    </section>

    <section class="section">
      <h2>数据来源</h2>
      <table>
        <thead><tr><th>来源</th><th>路径</th><th>大小</th></tr></thead>
        <tbody>
          {"".join(f"<tr><td>{key}</td><td>{value['path']}</td><td>{value.get('size_bytes', '')}</td></tr>" for key, value in source_inventory['files'].items())}
        </tbody>
      </table>
    </section>
  </main>
</body>
</html>
"""
    path.write_text(html, encoding="utf-8")


def summarize_type_counts(items: list[dict[str, Any]], key: str) -> dict[str, int]:
    """
    统计列表中各类型的数量

    参数:
        items: 数据列表
        key: 用于统计的字段名

    返回:
        类型到数量的映射字典，按类型名排序
    """
    counter = Counter(item[key] for item in items)
    return dict(sorted(counter.items(), key=lambda item: item[0]))
