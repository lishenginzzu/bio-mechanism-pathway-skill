# 合成教学示例、分级回退与溯源规范（v3.0）

> 声明：以下路径、基因与数值均为**【合成教学示例】**，严禁将其带入正式评测病例。

---

## 一、合成教学示例：几何眼抓错与修清闭环

假设 `/input/paper.pdf` 描述：“配体 LigM 激活跨膜受体 RecT，RecT 抑制下游 KinaseQ；文献同时提及 KinaseQ 可能关联 *GeneOut*，但未测试促进还是抑制方向。”

1. **首轮构图与 `render-and-see` 审计**：
   - 激活边用 `#arrow-activate`，抑制边用平直 `#tbar-inhibit`，未知方向边用灰虚线 `#arrow-uncertain` + `?` 连接 `KinaseQ -> *GeneOut*`；
   - 几何眼若返回：
     - `"box_text_overflows": [{"node_id": "node_kq", "text": "KinaseQ Complex", "est_text_w": 118.0, "box_w": 96.0, "suggested_min_w": 136.0}]`
     - `"edge_node_collisions": [{"edge_id": "e_trans", "node_id": "node_mid"}]`
2. **定向修复与终检**：
   - 将 `node_kq` 宽扩至 `144px`；把 `e_trans` 改写为向外绕行的三次贝塞尔曲线 `d="M ... C ..."` 避开 `node_mid`；
   - 重跑 `render-and-see` 确认 `passed == true`（全部 `issues == []`），写入 `/app/output/result.json` 并在 `uncertainty[]` 注明 `"KinaseQ -> GeneOut regulatory polarity not tested in source paper"`，最后运行 `validate` 确认契约与输出文件全部通过。

---

## 二、异常场景分级回退策略

| 异常情境 | 处置原则 | `status` 与 `uncertainty` 写法 |
|---|---|---|
| **文献未说明促进还是抑制** | 画灰虚线 `#arrow-uncertain` + `?` 标签，图例标明 `Direction unspecified in source` | `status="partial"`，逐条记录未定方向分子对与出处页码 |
| **不同章节机制互相矛盾** | 并列画出两个条件标注框或加双边注记，标注双处页码 | `status="partial"`，写明矛盾双方依据 |
| **容器完全缺失 SVG 渲染器** | 跑通 SVG 静态几何眼（含真曲线/重叠/对比度检查），真实交付 `.svg`，**绝不伪造假 PNG/PDF** | `status="partial"`，写明缺失渲染后端 |
| **Mode B 起始 SVG 需局部修改** | 用 `edit-svg` 原位补丁并运行 `diff`，保全未改动图层、坐标与配色 | 写齐 `change_records[]` 与 `preserved_geometry_ratio` |

---

## 三、溯源与 `result.json` 字段建议

- 始终保留 `/input/case.json` 的 `case_id` 与 `output_contract` 规定的每一个顶层及嵌套字段；
- 在溯源说明中按条列出：`entity_or_edge`、`evidence_location`（如 `Page 4, Fig. 3B` / `Table S2`）、`confidence`（`confirmed` / `hypothesized` / `uncertain`）；
- 所有在 `result.json` 中引用的 `.svg` / `.png` / `.pdf` 文件必须真实存在于 `/app/output` 且字节数 > 0。
