---
name: graphical-abstract
description: >-
  图形摘要（Graphical Abstract）生成与编辑，绘图与核对分离：从固定案例材料（论文 PDF/研究
  描述、源数据表、既有图源文件）中抽取"研究问题—方法—核心结果—结论"四要素叙事，写成带
  逐字证据定位的 ga_spec.json（narrative + 按阅读顺序排列的 panels），再由确定性脚本把
  机制/流程、数据图表、要点文本三类面板合成单页分层可编辑 SVG（角色标签 + 阅读顺序连接符），
  导出 PNG/PDF，最后由独立核对脚本做硬性门禁：四要素覆盖与逐字证据命中、机制面板实体/边/
  图例/语义/区室全量核对、图表数值对原始数据表的逐项重算复核、文本要点证据、主图结构/
  字体逐字形覆盖、导出像素检查。也支持对既有 SVG 做保源编辑并留修改记录。适用于"画图形
  摘要""把这篇论文做成单页图文摘要""按数据出结果图""编辑这张图并保留其余部分"等指令。
  调用最短路径：extract_case.py 解析案例 → 填写 ga_spec.json → run_case.py 一键完成
  合成/导出/核对/交付。Use for single-page graphical abstract generation/editing with a
  four-element (problem-method-result-conclusion) narrative, source-bound mechanism/chart/text
  panels, deterministic composition, editable layered SVG plus PNG/PDF export, and an
  independent hard verification gate. Pipeline: extract_case.py, author ga_spec.json,
  then run_case.py for the full render-export-check-deliver chain.
---

# 图形摘要（绘图与核对分离）

## 快速开始（三条命令）

```bash
SK=/skills/weekly-skill
# 1) 解析案例（清点材料、提取全文/数据、写诚实 stub 与规格骨架）
python $SK/scripts/extract_case.py --case /input/case.json --input /input \
    --outdir /app/work/parsed --output /app/output \
    --answers /app/work/answers.json --spec /app/work/ga_spec.json
# 2) 读 parsed/ 产物，按 docs/ga_spec.md 填写 /app/work/ga_spec.json
#    （四要素 narrative + panels；每条内容带材料逐字证据；编辑任务另写
#     /app/work/edits.json，模板见 templates/edits.json）
# 3) 一键完成合成→导出→核对→来源映射→交付（失败自动降级诚实 partial）
python $SK/scripts/run_case.py --case /input/case.json --input /input \
    --work /app/work --output /app/output --spec /app/work/ga_spec.json
```

要点：规格里的每个实体、关系、数值、要点都必须能在材料中逐字命中或从源表
重算；核对未通过时先修规格再重跑第 3 条，不要绕过核对。细节与分步命令见下文。

## 用途与触发条件

当任务提供固定科研材料（论文/研究描述、源数据表、既有图源文件）并要求完成**图形摘要
（单页"问题→方法→结果→结论"视觉摘要）的生成或编辑**时使用本 Skill。核心方法：**先把
整页写成结构化规格，再确定性渲染，最后独立机器核对**——图上的每个实体、每条关系、每个
数值、每句要点都必须来自规格，规格里的每条都必须带材料中的逐字证据或源数据定位；布局、
图表、图例、导出由脚本完成，核对由独立脚本完成，与绘制分离。目标对应本题评分的四件事：

- **四要素齐全**：narrative 的 problem/method/result/conclusion 各有陈述与逐字证据，
  每个要素至少由一个面板承载；材料确实不含某要素时，必须显式标记
  `{"status": "not_in_material", "reason": ...}` 并写入 uncertainties，**不允许编造**。
- **内容可追溯**：机制面板实体/边、图表面板的每个数值、文本面板的每句要点都带来源
  定位；核对脚本逐字命中引文、对表格绑定的数值**逐项从原始数据重算复核**。
- **图例-图面-数据一致**：机制面板图例由规格自动生成；图表轴标签含单位、多系列必须
  全部命名且图例与系列一一对应；配色默认色盲安全发散/分类色板。
- **可编辑可复现**：交付分层 SVG（`panel:`/`node:`/`edge:`/`chart:` 语义 id、真实
  `<text>` 不转曲）+ PNG/PDF 导出件 + 来源映射 + 核对报告；同一 ga_spec 重跑产出
  结构一致的图稿（`spec_resolved.json` 冻结，check 报告 stats 为一致性指纹）。

## 输入与运行环境约定

- 案例输入：`/input/case.json` 与 `/input/task.md`；材料在 `/input/` 下（用脚本递归
  清点，不要凭文件名猜测内容——实际文件是事实依据）。
- 工作目录 `/app/work`；最终交付 `/app/output/result.json`（必须）及其引用的全部产物。
- 本 Skill 脚本位于 SKILL.md 同级 `scripts/`（评测平台上为 `/skills/weekly-skill/`，
  下文记作 `$SK`）。全部脚本仅用 Python 3 标准库；PDF 文本按 pdftotext → PyMuPDF →
  pypdf 顺序探测；SVG 导出按 cairosvg → rsvg-convert → inkscape → chromium →
  matplotlib 顺序探测，全部缺失时如实记录，不假装已导出。
- 预算约定：extract_case.py 会立即写一份诚实的 partial `result.json`；此后任何阶段
  失败都要让 `result.json` 反映真实状态。先完成"解析→规格→合成→导出→核对→交付"
  单页闭环，再改进细节。

## 标准流程

### 0. 读题

读 `/input/task.md` 与 `/input/case.json`：记录 `case_id`、`output_contract` 全部字段、
要求的图型（图形摘要/机制图/流程图/图表/图编辑）、目标导出格式与尺寸、图面约束（配色、
语言、面板数）。若 `/input/` 含 workorder 类 JSON，它是对图面的正式工单，必须逐条阅读
——extract_case.py 会转存到 `parsed/workorder_*.json`。任务说明、工单与材料冲突时以
实际材料为准，冲突写入 `uncertainties`。

### 1. 解析案例（一条命令）

```bash
python $SK/scripts/extract_case.py --case /input/case.json --input /input \
    --outdir /app/work/parsed --output /app/output \
    --answers /app/work/answers.json --spec /app/work/ga_spec.json
```

`--output` 立即写诚实 stub `result.json`；`--answers` 预生成答案骨架；`--spec` 预生成
ga_spec 骨架（narrative 四要素就位、panels 故意留空——面板必须由你按材料撰写，
已填写的规格不会被覆盖重写）。

先读 `/app/work/parsed/summary.json`：确认材料清单、各材料角色（来源文档/源数据/既有
图源）、建议模式（generate/edit）、PDF 后端与全部警告。产物：

- `materials.json`：全部输入文件及角色猜测（含 SHA256 版本指纹）；逐个确认。
- `fulltext_*.md`：每份来源文档全文，含 `<!-- pN -->` 页码标记，证据定位以此为准。
- `evidence_candidates.json`：从全文中机械筛出的关系/数值候选句（含页码定位
  与 `id`，如 `C1`）。**证据优先按 id 引用**——任何 evidence 处写
  `{"ref": "C3"}`（或裸字符串 `"C3"`），管线自动展开为逐字 `{source_file,
  locator, quote}`，从根上消除引文转写差异；需要逐字引文时也可从候选句复制，
  不要凭阅读 PDF 的印象转写（换行连字符、连字、全半角差异是逐字匹配失败的
  头号原因）。
- `datafiles.json`：源数据文件（CSV/TSV/JSON）的列名与前几行，图表数据绑定据此设计。
- `sources.json`：检测到的既有可编辑图源（SVG/drawio/XML）；存在时进入编辑模式。

### 2. 写 ga_spec（绘制前必须完成，本 Skill 的核心）

**阅读策略**：按摘要 → 图题注 → 结果段 → 方法 的顺序选读 `fulltext_*.md`，其余位置用
关键词定位后只读上下文；源数据看 `datafiles.json` 的列名与样例行即可，数值上图前回查
原文。schema 与全部字段约定见 `docs/ga_spec.md`；骨架在 `/app/work/ga_spec.json`。

- `layout`：可选 `columns`；**`weights`**（与 panels 数组等长的正数列表）给
  承载核心结果的面板约 2 倍份额，如 `[1,1,2]` 或 `[1,1,2,2,1]`。
  **等栅格会被设计门禁判"四块相等是表格不是摘要"**——图形摘要必须有唯一主角。
- `narrative`：四要素各一条 `statement`（图面/图注用的一句话）+ `evidence`
  （**优先 `{"ref": "C3"}` 引用候选句 id**；或 `{source_file, locator, quote}`，
  quote 须从 `fulltext_*.md` / `evidence_candidates.json` 复制，核对脚本逐字
  命中检查）。
  **quote 必须从 `fulltext_*.md` 或 `evidence_candidates.json` 中复制**，不要凭阅读
  PDF 的印象转写——换行连字符、连字（ﬁ/ﬂ）、全半角、特殊空格差异是逐字匹配失败的
  头号原因（核对器已做排印归一，但同源复制最稳妥）。
  材料不支撑某要素时：标 `{"status": "not_in_material", "reason": "..."}`，并在
  `uncertainties` 登记；**不得**留空，更不得编造。
- `panels[]`：**数组顺序即阅读顺序**，面板种类：
  - `mechanism`：机制/通路面板（区室约束布局、五类语义箭头、自动图例、数据编码，
    完整词表见 `docs/ga_spec.md` 第 2–4 节）；
  - `flow`：流程/技术路线面板（同一引擎、无区室）；
  - `chart`：数据图表面板（bar/line；**每个系列必须绑定来源**：`mode: table` 给
    `source_file + category_column + value_column`，核对器从原始表逐项重算；
    `mode: quote` 给逐字引文且每个数值字符串必须出现在引文中）；轴标签与单位必填，
    多系列必须命名；
  - `text`：要点面板（每条 bullet 一句话 + 逐字证据），用于结论/ takeaway。
- 每个面板标 `role`（problem/method/result/conclusion）与 `title`；渲染时自动加角色
  色签与阅读顺序连接符。
- `canvas`/`layout.columns`：画布与栅格列数（默认 1200×760、2 列）。
- **分块写文件**：单次回复有 token 上限，ga_spec.json 较大时用文件编辑工具分
  2–3 次写入（先写 narrative 与前半 panels，再追加其余 panels），避免 JSON 被
  截断；写完用 `python -m json.tool` 验证可解析再进入渲染。
- `scale_bar`（可选）：任务或材料要求比例尺时声明
  `{"label": "100 μm", "evidence": {...}}`，核对器逐字命中证据；未要求
  时省略。图例（机制/图表面板自动生成）、单位（图表轴标签）、比例尺
  （本项）构成完整性三件套，按任务要求覆盖。

材料不足以支撑某实体、边、数值或要点时：删除它，或标注 `"evidence_status": "inferred"`
并记入 `uncertainties`。**不得**新增材料之外的实体、关系、数值或论断。

### 2F. 一键交付（推荐标准路径）

写好 `ga_spec.json` 后，用一条命令跑完"合成→导出→核对→来源映射→交付"全链路
（预算友好： Agent 的模型调用应花在第 2 步的科学判断上，而不是流程拼接上）：

```bash
python $SK/scripts/run_case.py --case /input/case.json --input /input \
    --work /app/work --output /app/output --spec /app/work/ga_spec.json
```

行为约定：**任何阶段失败都不静默**——诚实 partial `result.json` 始终存在（extract
阶段已写 stub）；核对未通过时产物保留、状态降级 partial 并把门禁 errors 写入
`exceptions`/`uncertainties`；规格未填（panels 为空）时**自动启用确定性兜底**：
用 evidence_candidates 的逐字候选句拼出 4 角色文本面板图（build_mode=
deterministic_auto、reviewed_by_agent=false、状态 partial），保证交付的是真实
图稿而非空骨架；进程**始终以退出码 0 结束**，异常落 partial 不崩溃。第 3–5 节是
同一链路的分步说明，用于调试与精细控制。

- **编辑模式自动识别**：`/app/work/edits.json` 存在时 run_case 自动走保源编辑——
  已生成图稿则改在生成图上（模式 A，完整 check_ga 门禁 + change_records）；
  否则改在材料中的既有 SVG 上（模式 B，check_figure `--svg-level basic`）。
- **契约字段自动落位**：交付前 run_case 把 output_contract 的空字段按名称映射到
  真实产物（editable_source→SVG 全文、export_artifact→导出报告、content_map→
  来源映射（编辑模式为修改记录）、compliance_checks→核对报告），Agent 已手填的
  字段不覆盖；sources/evidence/uncertainties 同步用真实材料清单与 narrative
  证据填充，不留骨架占位符；not_in_material 要素自动汇入 uncertainties，
  evidence_status=inferred 的条目自动汇入 human_confirm。

### 3. 合成与导出（分步路径；run_case 即这些步骤的串联）

```bash
python $SK/scripts/build_ga.py --spec /app/work/ga_spec.json \
    --outdir /app/work/figure
python $SK/scripts/export_figure.py --svg /app/work/figure/figure.svg \
    --outdir /app/work/figure --formats png,pdf
```

`build_ga.py` 逐面板调用确定性渲染器（机制/流程 → build_figure.py；图表 →
chart_std.py；文本 → 内置渲染），再按阅读顺序栅格化合成单页 `figure.svg`：
每面板 `panel:<pid>` 分组、内部 id 命名空间隔离、角色色签（PROBLEM/METHOD/RESULT/
CONCLUSION）、面板间阅读顺序连接符；`layout_ga.json` 记录全部几何与面板产物路径；
`spec_resolved.json` 冻结规格——**同一规格重跑必须得到相同的实体集、边集、图例项、
面板结构与数值**（措辞级差异只允许出现在自由文本 notes 中）。

`export_figure.py` 按探测链导出 PNG（默认 300 dpi 等效）与 PDF，写
`export_report.json`（每种格式：工具、尺寸、DPI、字体回退、成功与否），并对 PNG 做
**像素检查**（宽高、非白像素占比、空白判定）；探测链全失败时如实记录失败原因，**不得**
把 SVG 改名冒充 PNG/PDF。

### 3E. 编辑模式（材料含既有图源文件或 task.md 要求改图时）

本 Skill 的保源编辑（只改匹配项、不改文档结构）：按 `templates/edits.json` 写
`/app/work/edits.json`（rename-label / set-fill / set-stroke / set-marker / move，
每条带理由与证据），然后：

```bash
python $SK/scripts/edit_svg.py --source <既有图.svg> \
    --edits /app/work/edits.json --outdir /app/work/figure
python $SK/scripts/export_figure.py --svg /app/work/figure/figure_edited.svg \
    --outdir /app/work/figure --formats png,pdf
```

- **子模式 A（优先）**：先从材料生成规范图形摘要，再把任务要求的修改作为 edits 应用
  在生成图上，核对走完整 check_ga 门禁（`--svg` 指向 figure_edited.svg，另加
  `--change-records`）；改语义时必须同步改 spec，否则核对会拦住（这是特性）。
- **子模式 B（直接编辑外部 SVG）**：用 `check_figure.py --svg-level basic` 做基础核对
  （SVG 可解析、文本可编辑、导出与编辑记录），并在 `uncertainties` 说明"原图为外部
  来源，未重建语义结构"。
- 既有图只有位图时：按材料内容重绘为可编辑 SVG（回到第 2 步），并在 `uncertainties`
  明确说明。

### 4. 机器核对（必须通过，硬性门禁）

```bash
python $SK/scripts/check_ga.py --spec /app/work/ga_spec.json \
    --svg /app/work/figure/figure.svg --layout /app/work/figure/layout_ga.json \
    --parsed /app/work/parsed --export-report /app/work/figure/export_report.json \
    --outdir /app/work/check
# 编辑模式 A：--svg 指向 figure_edited.svg，另加 \
#   --change-records /app/work/figure/change_records.json
```

核对项（error / warning 两级，**存在任何 error 时退出码为 1**）：

- **narrative**：四要素齐全；每条陈述的 `evidence.quote` 在对应来源全文中逐字命中；
  `not_in_material` 必须给 reason（降级 warning，且须出现在 uncertainties）；有陈述
  但无承载面板给 warning。
- **schema**：面板 id 唯一、kind/role 合法、标题非空（warning）。
- **机制/流程面板**：作为子进程跑完整 check_figure 门禁（证据命中、实体/边覆盖、
  图例自洽、语义-样式一致、区室位置、数值溯源、可读可编辑、字体逐字形覆盖），错误
  逐条上抛并冠以面板 id。
- **图表面板**：每个数值对原始来源**逐项复核**——table 模式从源表按类别列重取单元格
  比对（容差 1e-9），quote 模式逐字命中且每个数值字符串在引文中；轴标签/单位、
  多系列全命名、图例条目与系列一致；chart SVG 可解析且文本可编辑。
- **文本面板**：每条 bullet 非空且带逐字证据。
- **主图**：可解析、每个 `panel:<pid>` 分组存在、含真实 `<text>`、画布与 layout 一致、
  全部文本逐字形可被字体链覆盖（缺字 error；matplotlib 缺失时降级 warning 并如实标注）。
- **导出件**：工具链、DPI 下限、像素检查非空白；**编辑记录**：ops 全部命中、结构保持。

**门禁规则：`status: pass`（退出码 0）才允许把图稿写入 `result.json` 并复制到
`/app/output/`。** 未通过：修复后重跑 build_ga → check_ga；预算耗尽仍无法通过时，
`result.json` 保持 `status: partial`，在 `uncertainties` 如实列出剩余 errors，绝不把
未通过核对的图稿当作正式结果。

### 4.5 重复运行一致性（可靠性要求）

同一案例多次运行必须产出**相同的面板结构、实体集、边集、图例项与数值**：以
`spec_resolved.json` 为唯一事实来源，渲染阶段不得新增内容；以 check_ga 报告的
`stats`（面板数/种类/角色/实体数/边数/图表数值数）为一致性指纹，两次运行必须一致。
可随时复跑内置回归题集确认脚本行为稳定：

```bash
python $SK/scripts/selfcheck.py       # 机制渲染/核对回归（15 用例）
python $SK/scripts/selfcheck_ga.py    # 图形摘要端到端回归（1 正例 + 5 负例）
```

### 5. 组装结果

先生成内容映射（契约要求的 content_map 与来源/修改记录）：

```bash
python $SK/scripts/build_content_map.py --spec /app/work/ga_spec.json \
    --figure-dir /app/work/figure --out /app/work/content_map.json \
    --export-report /app/work/figure/export_report.json \
    --check-report /app/work/check/check_ga.json \
    --change-records-out /app/work/figure/change_records.json
# 编辑模式：--edit-records 指向 edit_svg 的 change_records.json
```

再在 `/app/work/answers.json` 骨架上填充 `result`：

- `editable_source`：SVG 源文件说明（分层、语义 id、文本不转曲），文件本体用
  `--include` 随附；
- `export_artifact`：PNG/PDF 说明（工具、DPI、像素检查结论），报告随附；
- `content_map`：`"@file:/app/work/content_map.json"`（图元→来源逐条映射，含四要素、
  机制实体/边、图表系列数值绑定、文本要点）；
- `compliance_checks`：`"@file:/app/work/check/check_ga.json"`；
- `exceptions`：异常/限制说明列表（材料缺失、not_in_material 要素、导出降级等；无则
  `[]`），与 `uncertainties` 保持一致。

**长文本不要手工嵌进 JSON**，用 `@file:` 引用由脚本内联：

```bash
python $SK/scripts/build_result.py --case /input/case.json \
    --answers /app/work/answers.json --outdir /app/output \
    --include /app/work/figure/figure.svg --include /app/work/figure/figure.png \
    --include /app/work/figure/figure.pdf --include /app/work/ga_spec.json \
    --include /app/work/content_map.json --include /app/work/check/check_ga.json \
    --include /app/work/figure/export_report.json \
    --include /app/work/figure/change_records.json
```

契约字段会同时写入 result.json 顶层与 `result` 对象。（编辑模式把 figure.svg 换成
figure_edited.svg，change_records.json 为编辑记录。）最后按 `templates/checklist.md`
逐项自查。

## 异常处置

- **材料缺某要素**：narrative 标 `not_in_material` + reason，写入 `uncertainties`；
  不得编造四要素。
- **材料无方向信息**：机制边用 binding/undirected 或标 putative，写入
  `uncertainties`；不得猜上下游。
- **图表无数值来源**：该系列不得上图；或改用 quote 模式绑定原文逐字句。
- **输入数据与图示要求矛盾**：以源数据为准，冲突写入 `uncertainties`，不迎合错误要求。
- **实体过多图面不可读**：机制面板按主线/支线拆分，或省略 inferred 次要实体并说明；
  面板总数建议 2–6 个，超过时加大画布并保持阅读顺序。
- **workorder 要求逐项覆盖**：parsed 下每个 `workorder_*.json` 的导出格式、
  画布尺寸、比例尺、必需面板角色会被核对器逐项比对（workorder_coverage.json），
  不一致记 warning 并汇入 uncertainties——workorder 要求优先于你的版面偏好，
  写 spec 前先逐条核对 workorder。
- **预算不足时的保底降级**：剩余请求/时间紧张时，收缩为最小可行规格——3 面板
  （mechanism 简版 + chart + text）+ 四要素 narrative（证据齐全），一次跑通
  run_case；**宁可 3 面板全过门禁，不要 6 面板半成品**。已通过后可增量加面板
  重跑（同一命令）。
- **字体缺失/中文乱码**：label 默认拉丁字符；必须中文时在 `canvas.font_family`
  **显式声明覆盖 CJK 的字体族**（如 `Noto Sans CJK SC`）——导出渲染器不做
  逐字形回退，声明链中无 CJK 覆盖族时核对按 error 拦截（matplotlib 缺失时
  降级 warning）。
- **二进制数据表（xlsx 等）**：extract 如实警告且不做画像；图表数值改用
  quote 模式绑定原文逐字句，或先将相关工作表转成 CSV/TSV 并把转换过程
  写入 `uncertainties`。
- **面板缩放过小**（合成缩放 <0.55，layout warnings 记录）：加大画布、
  精简该面板实体数或调整栅格列数，不要硬塞。
- **导出失败**：记录探测链每步结果；全部失败时交付 SVG + export_report（含失败原因），
  status 记 partial。
- **预算紧张**：优先级 (1) extract_case + stub result，(2) narrative 四要素 + 主面板
  规格，(3) build/export/check 闭环，(4) 细节修饰与复核清单。

## 本 Skill 不做什么

- 不做统计分析与显著性计算（数值一律来自源数据，不重新计算）。
- 不写论文正文、不设计实验；图注以外不产出散文。
- 不生成材料之外的实体、关系、数值或论断；不把未通过核对的图稿记为成功。
- 不含任何预制答案；每次运行只处理当次案例实际提供的材料。

## 文件清单

- `scripts/extract_case.py`：案例清点 + 来源全文/源数据/既有图源提取 + stub
  result.json + ga_spec 骨架（已填写的规格/答案文件不会被覆盖）。
- `scripts/run_case.py`：一键管线驱动（extract→build→export→check→content_map→
  result），阶段失败如实降级 partial，推荐标准调用方式。
- `scripts/build_ga.py`：ga_spec → 逐面板渲染 → 单页合成（角色色签 + 阅读顺序连接符 +
  id 命名空间）。
- `scripts/build_figure.py`：机制/流程面板渲染器（区室约束布局、语义箭头、自动图例、
  数据编码）。
- `scripts/chart_std.py`：图表面板渲染器（纯标准库 bar/line，值绑定来源，输出
  chart_data.json 供复核）。
- `scripts/export_figure.py`：SVG → PNG/PDF 探测链导出 + 像素检查。
- `scripts/edit_svg.py`：既有 SVG 保源编辑，写 change_records.json。
- `scripts/check_ga.py`：图形摘要硬性门禁（narrative/schema/面板级/主图/字体/导出/
  编辑记录）。
- `scripts/check_figure.py`：机制面板全量核对器（被 check_ga 子进程调用，也可独立
  用于编辑模式 B）。
- `scripts/build_content_map.py`：content_map.json（四要素/实体/边/系列/要点 → 来源）
  与生成模式来源记录。
- `scripts/build_result.py`：按 output_contract 组装 result.json（契约字段同时写入
  顶层与 result 对象）。
- `scripts/fonts.py`、`scripts/pixels.py`、`scripts/common.py`：字体链与逐字形覆盖、
  PNG 像素检查、读写工具。
- `scripts/precheck.py`：提交包自检（文件类型白名单/大小上限/符号链接/
  frontmatter/GitHub 链接）——平台预检拒收不支持类型，提交前必跑。
- `scripts/selfcheck.py`、`scripts/selfcheck_ga.py`：机制回归题集（15 用例）与图形
  摘要端到端回归（6 用例）。
- `templates/ga_spec.json`、`templates/edits.json`、`templates/checklist.md`：规格骨架、
  编辑操作骨架、交稿自查清单。
- `docs/ga_spec.md`：绘图规范（narrative/面板 schema、机制词表、图表绑定约定、工程与
  导出参数）。
- `docs/failure_analysis.md`：基础 Agent 高频失败模式、对策与回归题集。
- `examples/minimal_example.md`：最小调用示例（示意输出，非正式案例结果）。
- `README.md`：使用与方法说明（依赖、调用步骤、适用范围、限制）。
