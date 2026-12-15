# 生物学视觉语义、有机组件片段与 16 项自检矩阵（v3.0）

## 一、实体样式、确信度线型与空间布局规则

| 要素 | 规范写法与造型 | 几何眼常见扣分项 |
|---|---|---|
| **基因（Gene）** | **斜体** `font-style="italic"`，搭配核内启动子折角箭头 | 用正体字体；核外放靶基因 |
| **蛋白 / 激酶（Protein）** | 正体圆角胶囊（`rx="12"`），左右内边距 `>= 12px` | `box_text_overflows`：文字撑出矩形两边 |
| **跨膜受体（Receptor）** | 跨过弧形磷脂双分子层上下边界（胞外配体域 + 跨膜段 + 胞内激酶域） | 把受体完全画在细胞质内 |
| **复合体（Complex）** | 虚线外框（`stroke-dasharray="6,4" fill="none"`）包裹相邻亚基 | 亚基互撞触发 `node_box_overlaps` |
| **已证实激活 / 抑制** | 实线尖箭头 `#arrow-activate` / **实线平直 `#tbar-inhibit`** | 抑制误画尖箭头；悬空 `url(#id)` |
| **不确定 / 推测边** | **灰虚线 `#arrow-uncertain` + `?` 徽标**（图例写明 `Direction unknown`） | 缺证据时盲猜激活或抑制 |
| **修饰（PTM）角标** | 贴附节点角落 `P` / `Ub` / `Ac` 小圆标，不脑补具体残基位点 | 凭记忆添 `Ser473`；角标盖住蛋白名字 |
| **定量色条（log2FC）** | 蓝-白-红连续渐变条 + 最小/中值/最大数值刻度与单位 | 有热色节点却缺色条或单位 |

---

## 二、常用有机生物学 SVG 组件片段（可直接嵌入对应 `<g>` 图层）

### 1. 弧形磷脂双分子层（置于 `#layer-membranes`）
```xml
<path id="membrane-outer" d="M 40 235 Q 700 205 1360 235" fill="none" stroke="#CBD5E1" stroke-width="14" stroke-linecap="round"/>
<path id="membrane-inner" d="M 40 235 Q 700 205 1360 235" fill="none" stroke="#FEF9C3" stroke-width="6" stroke-linecap="round"/>
```

### 2. 曲线核膜与核孔（置于 `#layer-membranes`）
```xml
<path id="nuclear-envelope" d="M 90 660 Q 700 615 1310 660" fill="none" stroke="#8B5CF6" stroke-width="4" stroke-dasharray="28,10" stroke-linecap="round"/>
```

### 3. 核内 DNA 双线与启动子折角（置于 `#layer-nodes`）
```xml
<g id="dna-promoter">
  <line x1="560" y1="765" x2="860" y2="765" stroke="#475569" stroke-width="3"/>
  <path d="M 650 765 L 650 740 L 690 740" fill="none" stroke="#0072B2" stroke-width="2.2" marker-end="url(#arrow-activate)"/>
  <text x="700" y="745" font-size="14" font-style="italic" font-weight="600" fill="#0F172A">TargetGene</text>
</g>
```

### 4. PTM 磷酸化角标与编号因果步序（置于 `#layer-ptms` / `#layer-labels`）
```xml
<g id="ptm-p1"><circle cx="482" cy="348" r="10" fill="#F59E0B" stroke="#92400E" stroke-width="1.5"/><text x="482" y="352" font-size="11" font-weight="700" text-anchor="middle" fill="#FFFFFF">P</text></g>
<g id="step-1"><circle cx="310" cy="290" r="11" fill="#0F172A"/><text x="310" y="294" font-size="11" font-weight="700" text-anchor="middle" fill="#FFFFFF">1</text></g>
```
### 5. 定量 `log2FC` 连续色条（置于 `#layer-legend`，多色块写法跨全渲染器兼容）
```xml
<g id="legend-colorbar">
  <text x="980" y="844" font-size="11" font-weight="600" fill="#0F172A">log2FC</text>
  <rect x="980" y="850" width="24" height="12" fill="#2166AC"/><rect x="1004" y="850" width="24" height="12" fill="#67A9CF"/>
  <rect x="1028" y="850" width="24" height="12" fill="#F7F7F7" stroke="#CBD5E1" stroke-width="0.6"/>
  <rect x="1052" y="850" width="24" height="12" fill="#EF8A62"/><rect x="1076" y="850" width="24" height="12" fill="#B2182B"/>
  <text x="980" y="875" font-size="10" fill="#334155">-2.0</text>
  <text x="1040" y="875" font-size="10" text-anchor="middle" fill="#334155">0</text>
  <text x="1100" y="875" font-size="10" text-anchor="end" fill="#334155">+2.0</text>
</g>
```

---

## 三、交付前 16 项逐条自检矩阵

1. **[一级生物来源]** 每个分子、修饰与边均有 `/input` 原论文页/图注/附表直接出处。
2. **[零教科书脑补]** 未添画输入中不存在的磷酸化残基位点、亚基或处理时间。
3. **[契约隔离]** 严格隔离 `case.json` 契约字段与 `task.md` 绘图指令。
4. **[实体命名精确]** 基因斜体、蛋白正体、复合物虚框、代谢物胶囊清晰分明。
5. **[T-bar 钝端准确]** 所有抑制关系均绑定 `#tbar-inhibit` 平直钝端。
6. **[确信度可视化区分]** 缺调控方向或推测关系画成灰虚线 + `?`，不武断定性。
7. **[区室跨膜拓扑]** 胞外配体 → 跨膜受体 → 胞浆 → 细胞器 → 核膜/DNA 层级严密。
8. **[零悬空引用]** `dangling_refs == []`。
9. **[节点文字不撑框]** `box_text_overflows == []` 且 `node_box_overlaps == []`。
10. **[真曲线不穿字/不穿节点]** `edge_text_collisions == []` 且 `edge_node_collisions == []`。
11. **[画布与 PDF 零出界/零重叠]** `viewbox_overflows == []`、`pdf_text_overlaps == []`、`pdf_boundary_overflows == []`。
12. **[PNG 无截切无空白]** `edge_clipped == False` 且 `is_blank == False`。
13. **[对比度与图例自洽]** 文本对比度满足 WCAG AA；图例覆盖全部端型、线型、`?` 边与定量色条单位。
14. **[可编辑与分层]** `<g id="layer-...">` 语义清晰，`editable_text_count > 0`。
15. **[保源编辑与保真]** Mode B 用 `edit-svg` 原位修补并附 `diff`（高 `preserved_geometry_ratio`）与 `change_records[]`。
16. **[诚实边界校准]** 缺本地渲染器、原文冲突或方向未明时披露于 `uncertainty[]` 并设 `status="partial"`。
