---
name: bio-mechanism-pathway
description: >
  Publication-grade biological mechanism and signaling pathway diagram skill (v3.1) equipped with
  a zero-false-positive Post-Render Geometry Eye for text-only agents. Combines strict
  primary-source grounding (original biological sources for figure03), Nature/Cell-grade organic
  layered SVG craft, source-preserving DOM editing, and deterministic geometry checks: dangling
  refs, box-text overflow, true Bezier curve edge-through-text collision, 8-backend real PDF/PNG
  rendering cascade, PyMuPDF PDF bbox overlap eye, and adaptive-background PNG edge-clipping check.
version: 3.1.0
tags: [biology, signaling-pathway, geometry-eye, svg, sbgn, pymupdf]
---

# Bio Mechanism & Pathway Diagrams (v3.1) — 一级生物溯源 + 零误报渲染后几何眼

纯文本 Agent 直接绘制生物机制图的最大盲区是**看不见真实渲染后的排版缺陷**（文字撑破蛋白框、曲线连线穿字、渲染后 PDF 字块互撞、PNG 外缘截字或悬空 `url(#id)`）。
本 Skill 让模型用**原生分层 SVG**发挥最高 Nature/Cell 级有机视觉表现力，再由 **`bio_geometry_eye.py`（渲染后几何眼）**把真实 SVG/PDF/PNG 缺陷翻译成精确 `node_id` / `edge_id` / 像素坐标，迭代修清至 `passed: true`。

> 容器挂载路径：`/skills/weekly-skill`
> - **核心工具（全命令非阻塞 `exit 0`）**：`/skills/weekly-skill/scripts/bio_geometry_eye.py`
> - **按需查阅**：
>   - [`references/BIO_VISUAL_SPEC.md`](references/BIO_VISUAL_SPEC.md) — SBGN 端型、有机组件与 `log2FC` 色条片段、16 项交付自检表
>   - [`references/FALLBACKS_AND_PROVENANCE.md`](references/FALLBACKS_AND_PROVENANCE.md) — 合成教学示例、未知方向/冲突文献/缺渲染器分级回退、溯源规范

---

## 一、科学溯源、双模式与视觉工艺铁律

1. **一级生物来源为唯一事实基准（Zero Textbook Hallucination）**：
   - 先完整读取 `/input` PDF、图注与附表：
     ```bash
     pdftotext -layout /input/<paper.pdf> /app/work/paper.txt
     pdftoppm -png -r 150 -f 1 -l 4 /input/<paper.pdf> /app/work/page
     ```
   - 严禁脑补未出现的上游激酶、具体磷酸化残基（如 `Ser473`）、复合体亚基或处理时间；
   - **明确区分“已证实调控边”与“待确认/未知方向边”**：原文实证边画**实线 + 对应箭头/T-bar**；原文未说明方向或标注为推测的关系必须用**灰虚线 `#arrow-uncertain` + 边上标 `?`**，并在图例与 `uncertainty[]` 双重标注 `Direction unspecified / hypothesized`，绝不盲猜；
   - **契约隔离**：`/input/case.json` 只读 `case_id` 与 `output_contract`；`/input/task.md` 只读画幅、编辑指令与交付格式。
2. **双模式分支（Mode A 新建有机 SVG vs. Mode B 保源原位编辑）**：
   - **Mode A（新建机制图）**：按病例自由组织区室（垂直跨膜分层、左右双条件对照如 WT vs Mutant，或线粒体/核内局部特写）；使用宽裕画布（推荐 `1400×900`）与 7 层语义 `<g>`；用柔和纯色区室底（全渲染器兼容不变黑）、弧形磷脂双分子层、真正跨膜的多域受体、曲线核膜与核孔、虚框复合体与编号因果步序（`① → ② → ③`）构建出版级结构；
   - **Mode B（保源修改既有 SVG）**：优先调用 `edit-svg` 原位修补，保全未改动图层/坐标/配色，并跑 `diff` 输出 `preserved_geometry_ratio` 与 `change_records[]`：
     ```bash
     python3 -B /skills/weekly-skill/scripts/bio_geometry_eye.py edit-svg \
       --input /input/<orig>.svg --output /app/output/<edited>.svg \
       --replace-text "OLD=NEW" --set-attr "edge_id:marker-end=url(#tbar-inhibit)" \
       --diff-out /app/work/edit_diff.json
     ```
3. **生物学实体命名、SBGN 端型、定量编码与防错参数**：
   - **基因**：斜体 `font-style="italic"`（如 *TP53*、*Myc*），置于核内启动子折角处；**蛋白/激酶**：正体圆角胶囊；**复合体**：虚线外框包裹物理贴合亚基；**代谢物**：浅色椭圆/六边形；
   - **调控端型强绑定**（`<defs>` 完整定义，禁悬空 `url(#id)`）：激活 `#arrow-activate` 尖三角；**抑制 `#tbar-inhibit` 平直 T 型钝端**（`refX="8"` 避免穿入节点）；结合 `#bind-dot` 圆点；跨膜/核易位 `#arrow-translocate` 绿色虚线；PTM 徽标 `P`/`Ub`/`Ac` 紧贴节点角落且不压字；
   - **一次画好防错参数**：统一字体 `Arial, Helvetica, Noto Sans CJK SC, sans-serif`；标题 `20–24px`、区室名 `13–14px`、分子名 `12–14px`、角标/图例 `10–12px`；节点左右内边距 `>= 12px`、相邻节点间距 `>= 24px`、画布四周留白 `>= 36px`；优先 Okabe-Ito 色盲友好配色（`#0072B2` / `#D55E00` / `#009E73` / `#334155`）满足 WCAG AA 对比度；
   - **定量数据与自洽图例**：若节点/边承载表达量、`log2FC`、显著性或置信度，必须与原文附表完全一致，并在图例盒内配齐全部端型、实虚线、`?` 边及连续色条（含数值范围与单位）。
4. **“Render → 零误报几何眼扫雷 → 定向修坐标 → Re-Render”闭环**：
   - 调用 `render-and-see` 必须清零以下 **6 类致命硬伤**（`passed == true`；`warnings` 中的多域贴合提示按需参考即可，勿盲目拆散有机多域受体或复合体）：
     1) `dangling_refs`（悬空 `url(#id)`）
     2) `box_text_overflows`（文字撑破框体，按 `suggested_min_w` 拉宽或 `<tspan>` 断行）
     3) `edge_text_collisions`（基于**真贝塞尔曲线采样**，穿字即微调 `C`/`Q` 控制点绕行）
     4) `pdf_text_overlaps` & `pdf_boundary_overflows`（PyMuPDF 真实渲染 PDF 字块互撞/出界）
     5) `png_edge_clipped` / `is_blank`（自适应底色扫描 PNG 外边界防截切）
     6) `editable_text_count == 0`（严禁文字转曲，保留可编辑 `<text>`）。

---

## 二、4 阶段预算节奏（Budget Pacing: 64 req / 900s）

- **Phase 1（Req 1–8）— 探环境、读原论文、建实证/待定清单**：
  ```bash
  python3 -B /skills/weekly-skill/scripts/bio_geometry_eye.py env-check
  ```
  读透 `/input` 材料并整理 `entities[]`（分类+斜正体+区室+来源页码）、`interactions[]`（含 `confirmed` vs `uncertain`）、`legend_items[]`。
- **Phase 2（Req 9–24）— 生成出版级分层 `.svg` → 首轮几何眼 → 早落盘初版 `result.json`**：
  ```bash
  python3 -B /skills/weekly-skill/scripts/bio_geometry_eye.py render-and-see \
    --svg /app/output/<pathway>.svg --out-dir /app/output
  ```
  立即写入初版 `/app/output/result.json`（保留 `case_id` 与全部 `output_contract` 字段，并附实体/边/图例来源页码与 `uncertainty[]`）。
- **Phase 3（Req 25–42）— 按几何眼坐标定向清零 `issues` 并重渲染**：
  - 逐条修复 `box_text_overflows`、`edge_text_collisions`、`pdf_text_overlaps`、`png_edge_clipped`，重跑 `render-and-see` 至 `passed: true`。
- **Phase 4（Req 43+）— 完善溯源、Mode B 跑 `diff`、执行非阻塞契约终检**：
  ```bash
  python3 -B /skills/weekly-skill/scripts/bio_geometry_eye.py validate \
    --result /app/output/result.json --case /input/case.json --output-dir /app/output
  ```

---

## 三、出版级原生分层 SVG 起手骨架（`1400×900`，区室按病例自由划分）

```xml
<?xml version="1.0" encoding="UTF-8"?>
<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1400 900" width="1400" height="900">
  <defs>
    <marker id="arrow-activate" viewBox="0 0 10 10" refX="8.5" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
      <path d="M 0 1.2 L 9 5 L 0 8.8 z" fill="#0072B2"/>
    </marker>
    <marker id="tbar-inhibit" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="7" markerHeight="8" orient="auto">
      <line x1="8" y1="0.8" x2="8" y2="9.2" stroke="#D55E00" stroke-width="2.8" stroke-linecap="round"/>
    </marker>
    <marker id="bind-dot" viewBox="0 0 10 10" refX="5" refY="5" markerWidth="6" markerHeight="6">
      <circle cx="5" cy="5" r="3.4" fill="#334155"/>
    </marker>
    <marker id="arrow-translocate" viewBox="0 0 10 10" refX="8.5" refY="5" markerWidth="7" markerHeight="7" orient="auto">
      <path d="M 0 1.5 L 8.5 5 L 0 8.5 z" fill="#009E73"/>
    </marker>
    <marker id="arrow-uncertain" viewBox="0 0 10 10" refX="8.5" refY="5" markerWidth="6.5" markerHeight="6.5" orient="auto">
      <path d="M 0 1.5 L 8.5 5 L 0 8.5 z" fill="#64748B"/>
    </marker>
  </defs>
  <g id="layer-compartments"><rect id="canvas-bg" x="0" y="0" width="1400" height="900" fill="#FFFFFF"/></g>
  <g id="layer-membranes"/>
  <g id="layer-edges"/>
  <g id="layer-nodes"/>
  <g id="layer-ptms"/>
  <g id="layer-labels"/>
  <g id="layer-legend"/>
</svg>
```
