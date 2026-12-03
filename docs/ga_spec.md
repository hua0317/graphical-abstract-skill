# 绘图规范（ga_spec.json 词表与图面约定）

本文件是 ga_spec.json 的完整约定。合成器（build_ga.py）、面板渲染器
（build_figure.py / chart_std.py）与核对器（check_ga.py）都以此文件为准；
三者保持一致是本 Skill 正确性的来源。

## 1. 顶层结构

```json
{
  "title": "整页标题（不得含材料外论断）",
  "mode": "generate | edit",
  "canvas": {"width": 1200, "height": 760,
             "font_family": "Arial, Helvetica, sans-serif",
             "language": "en"},
  "layout": {"columns": 2},
  "narrative": {"problem": {...}, "method": {...},
                "result": {...}, "conclusion": {...}},
  "panels": [ ... ],
  "notes": ""
}
```

- `narrative` 每个角色：`{"statement": "...", "evidence": {...}}`。
- `evidence`：`{source_file, locator, quote}`；quote 为材料逐字片段（排印
  归一+空白归一后逐字命中）。**推荐引用式写法**：`{"ref": "C3"}`（或裸
  `"C3"`）引用 `evidence_candidates.json` 中的候选句 id，管线在构建与核对
  前自动展开；未解析的 id 会在门禁按 evidence 缺失报错。
  材料不支撑时：`{"status": "not_in_material", "reason": "..."}`（核对
  降级为 warning，reason 必填且须同步写入 uncertainties）。
- `panels[]` **数组顺序即阅读顺序**；每个面板：
  `{"id", "kind": mechanism|flow|chart|text, "role": problem|method|
  result|conclusion, "title", "spec": {...}}`。
- `scale_bar`（可选）：`{"label": "100 μm", "evidence": {...}}`——任务或
  材料要求比例尺时声明；渲染在画布右下角，核对器逐字命中证据并检查
  图面存在。未要求时省略。
- 合成规则：栅格列数默认 `layout.columns`（缺省按面板数 1/2/2/3 取），
  面板等比缩小放入格子（**只缩不放**，保证字号可读），自动加角色色签
  （PROBLEM 紫 / METHOD 绿 / RESULT 红 / CONCLUSION 蓝）与面板间阅读
  顺序连接符；面板内部 id 以 `p<序号>_` 前缀隔离，互不冲突。

## 2. 机制/流程面板（kind: mechanism | flow）实体分型

机制面板词表即 `scripts/build_figure.py` 的完整机制规范（实体/相互作用/区室/编码）；flow 面板为同一引擎、无区室
（`compartments: []`），用于流程/技术路线。

| type | 形状 | 用途与命名约定 |
|-|-|-|
| gene | 直角矩形，标签斜体 | 基因 / 转录本。人类基因全大写（HGNC），小鼠首字母大写 |
| protein | 圆角矩形 | 蛋白，非斜体；与同名基因区分（如 `TNFAIP3` 基因 vs `A20` 蛋白） |
| receptor | 圆角矩形（置于膜带时自动跨膜加高） | 膜受体；compartment 应为膜类区室 |
| complex | 双边矩形 | 蛋白复合物；不得画成单一蛋白 |
| metabolite | 椭圆 | 小分子 / 代谢物 / 离子 |
| cell_type | 虚线大圆角容器 | 细胞类型或组织区域 |
| process | 胶囊形 | 生物学过程或流程步骤节点 |
| other | 直角矩形 | 以上不适用时 |

## 3. 相互作用语义（interaction.type → 图元映射，SBGN 风格）

| type | 线型 | 端点 marker | 额外要求 |
|-|-|-|
| activation | 实线 | 实心三角箭头 | — |
| inhibition | 实线 | T 形端（垂直短杠） | — |
| binding | 实线 | 空心圆点 | 结合 / 募集 / 组装；无方向证据的关系一律用此类 |
| modification | 实线 | 空心三角箭头 | 必须有 label（如 `pS32`、`Ub`、`Ac`、`Me`） |
| transport | 虚线 `7,4` | 实心三角箭头 | 跨区室转运 / 转位 |

证据强度 `strength` → 线宽：strong 3.0 / moderate 2.0 / weak 1.2 /
putative 1.2 且虚线 `4,3`。**任何强度与虚线约定都会自动进入图例**，不得
手写图例。`feedback: true` 的边画成外侧回弧。方向不明的关系：用 binding
或标 putative，并在 uncertainties 说明——**禁止猜方向**。

## 4. 区室与数据编码（机制面板）

- `compartments[]` 自上而下定义分区；`kind: membrane` 绘为双线膜带，
  `kind: space` 绘为浅色底带。典型层级：extracellular → plasma_membrane
  → cytoplasm → nucleus。节点质心必在其区室带内（核对器检查）。
- `encoding.node_fill`：发散色带默认蓝-白-红 `#2166AC/#F7F7F7/#B2182B`
  （色盲安全），实体 `data.value` 线性插值；**value 必须在源数据或全文
  中逐字出现**。深填充节点标签自动切换为白色。

## 5. 图表面板（kind: chart）

```json
{"chart_type": "bar | line",
 "title": "", "x_label": "Treatment", "y_label": "Cell viability",
 "unit": "%",
 "categories": ["Control", "DrugA"],
 "series": [{"name": "Viability", "values": [100, 42],
             "color": "#2166AC",
             "source": {"mode": "table",
                        "source_file": "expr.csv",
                        "category_column": "group",
                        "value_column": "viability"}}],
 "value_labels": true}
```

- **数值绑定（强制）**：每个系列必须带 `source`：
  - `mode: table`：`source_file`（CSV/TSV/JSON 表）+ `category_column` +
    `value_column`；核对器按类别从原始表重取单元格与图上值逐项比对
    （数值容差 1e-9）。
  - `mode: quote`：`source_file` + `locator` + `quote`（逐字）；核对器
    逐字命中且要求每个数值字符串出现在引文中。
  - 无来源的数值**不得上图**（核对 error）。
- 轴与单位：`y_label` 必填（缺失 warning），`unit` 非空（缺失 warning；
  无量纲时在 uncertainties 说明）；单位由渲染器自动拼入 y 轴标签，
  保证"轴—单位—数据"一致。
- 图例：单系列可省略图例（记录于 chart_data.json）；**多系列必须全部
  命名**，图例条目由系列自动生成，匿名系列按 error 处理。
- 色板：默认分类色板 `#2166AC/#B2182B/#1B7837/#7570B3/#E08214/#666666`
  （色盲安全）；y 轴刻度由 nice-step 算法确定性生成；bar 强制含零基线。
- 数值标签：`value_labels: true` 时在每个柱/点旁标注原始值（%g 格式）。

## 6. 文本面板（kind: text）

`{"bullets": [{"text": "一句话要点", "evidence": {...}}]}`。每条 bullet
非空且必须带逐字证据；用于结论/takeaway/研究问题陈述。渲染自动换行。

## 7. 图面工程约定

- 画布默认 1200×760；标题带 44px；面板格含角色色签（高 22）与等比缩放
  内容区；面板 2–6 个为宜。
- SVG 分层：主图 `layer-panels` / `layer-reading-order`；机制面板内
  `layer-compartments` / `layer-edges` / `layer-nodes` / `layer-labels` /
  `layer-legend`。图元 id：`panel:<pid>`、`node:<实体id>`、
  `edge:<关系id>`、`chart:<pid>`、`bar:<pid>:s<i>:c<j>`、
  `legend:<pid>:<系列名>`。文本一律为真实 `<text>`（不转曲）。
- 导出：PNG 默认 300 dpi 等效、PDF 矢量；探测链 cairosvg → rsvg-convert
  → inkscape → chromium → matplotlib。PNG 导出后必须做像素检查（宽高、
  非白像素占比、blank 判定），结果写入 export_report.json，空白图按
  error 处理。
- 中文标签：默认建议拉丁标签；必须中文时在 font_family 声明 CJK 回退链，
  出现缺字方块按 error 处理并回退拉丁标签。
- 缩放保护：面板只缩不放；合成缩放低于 0.55 时 build_ga 在 layout
  warnings 记录"文字可能过小"，check_ga 以 warning 上抛——此时应加大
  画布、精简面板内容或调整栅格。
- 末行居中：最后一行面板数不足列数时整体水平居中，消除尾部空格；
  全部几何确定性计算，同一规格重排版式逐字节一致。
- 版面权重 `layout.weights`：与 panels 数组等长的正数列表，按行归一化分配
  单元格宽度（如 `[1,1,2,2,1]`）。图形摘要要求唯一主角——核心结果面板给约
  2 倍份额；check_ga 的 design 门禁按单元格分配比（最大/平均 ≥ 1.5）检查，
  等分栅格会被提醒"四块相等是表格，不是摘要"。
- 设计门禁（design_report.json，warning 级不拦截交付）：主角分配比、
  词预算（画布文字 ≤60，图例/坐标轴除外）、可读下限（最小有效字号 =
  面板内字号 × 版面缩放 ≥ 画布宽度的 0.5%）。这些是把"缩略图 3 秒、
  全图 30 秒"的评审体验量化成可修复指标；修复对象是规格（权重/内容量），
  不是阈值。

## 8. 编辑模式（edits.json 操作词表）

| op | 参数 | 语义 |
|-|-|-|
| rename-label | match, value | 将内容为 match 的 `<text>` 改为 value |
| set-fill | target, value | 改元素（或其组内形状）填充色 |
| set-stroke | target, value[, width] | 改描边色 / 线宽 |
| set-marker | target, value | 改边端点（必须与语义表一致，否则核对报错） |
| move | target, dx, dy | 平移元素（translate 叠加，不改其余属性） |

编辑必须保源：未涉及的元素一字节不动；change_records.json 记录改前/改后；
未命中即失败。涉及科学语义的编辑（改标签、改端点）必须附 evidence。
