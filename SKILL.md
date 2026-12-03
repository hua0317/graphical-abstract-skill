---
name: graphical-abstract
description: 依据论文、研究描述或实验记录生成或编辑单页图形摘要（问题→方法→结果→结论），交付分层可编辑 SVG、300dpi PNG、矢量 PDF、逐元素来源映射与机器核验记录。当任务要求制作 graphical abstract、科研示意图、机制/流程图或数据图表，且要求可编辑源文件、来源可追溯、导出合规时使用。本 Skill 不做统计方法选择与论文正文写作。
---

# 图形摘要：材料 → 证据规格 → 确定性渲染 → 机器核验

工作方式：你从材料中提炼带逐字证据的 `ga_spec.json`（这是本任务的核心智力工作），
渲染、导出、核对全部由确定性脚本完成；核验不通过时只改 spec 重渲染，绝不手改 SVG。

环境约定：`SK=/skills/weekly-skill`（本地使用时指向本目录）；输入 `/input/case.json`
与 `/input/task.md`，材料在 `/input/`；工作目录 `/app/work`；交付 `/app/output/`。
**预算有限（约 60 次请求 / 15 分钟）：每步只做一次，失败按对应处置继续，不反复重试。**

## Step 1　解析与保底（一条命令）

```bash
SK=/skills/weekly-skill
python $SK/scripts/extract_case.py --case /input/case.json --input /input \
    --outdir /app/work/parsed --output /app/output/result.json \
    --answers /app/work/answers.json --spec /app/work/ga_spec.json
```

该命令**立即**在 `/app/output/result.json` 写入诚实的 stub（后续任何失败都有保底交付），
并把材料全文抽到 `/app/work/parsed/`（`fulltext_*.md`、`evidence_candidates.json`、
`datafiles.json`、`case_info.json`）。读 `case_info.json` 记下 `case_id` 与
`output_contract` 全部字段；若 `/input/` 含 workorder 类 JSON，它是对图面的正式工单，
逐条照做（必需的画布、比例尺、面板角色会被核验器逐项核对）。

## Step 2　撰写 ga_spec.json（你的核心工作，无脚本）

在 `/app/work/ga_spec.json` 骨架上填写（骨架已就位、panels 留空待你写）。
schema 全文见 `docs/ga_spec.md`；证据不足时先看 `/app/work/parsed/evidence_candidates.json`。

**证据纪律（核验器逐字回查，编造必被抓）：**

- narrative 四要素（problem/method/result/conclusion）各一条陈述 + 逐字 `evidence.quote`
  （从 `fulltext_*.md` 复制，只修 PDF 换行）；材料确实没有某要素时标
  `not_in_material` 并给 reason，绝不编造。
- 每个实体、每条边、每个图表数值、每条文本要点都必须带逐字证据；材料里没有的
  数字绝不上图；无方向信息的关系画 binding/undirected 或标 putative，不猜上下游。

**面板设计纪律（Judge 直接看图，图面质量就是分数）：**

- `panels[]` 数组顺序即阅读顺序，3–6 个面板，按 问题→方法→结果→结论 组织，
  每个面板标 `role` 与非空 `title`；核心结果面板用 `layout.weights` 给约 2 倍版面
  （如 `[1,1,2,1]`）。
- 面板种类：`mechanism`（机制/通路，区室布局、五类语义箭头、自动图例）、
  `flow`（流程/路线）、`chart`（bar/line，每系列必须 `source` 绑定来源：有数据表用
  `mode: table`，只有正文数字用 `mode: quote`）、`text`（结论要点，每条一句话+证据）。
- 画布默认 1200×760 即可；材料丰富时加大（如 1800×1000）并保持 `layout.columns`
  与面板数协调；图例由脚本自动生成，轴标签必须含单位，多系列全部命名。

## Step 3　渲染与导出（两条命令）

```bash
python $SK/scripts/build_ga.py --spec /app/work/ga_spec.json --outdir /app/work/figure
python $SK/scripts/export_figure.py --svg /app/work/figure/figure.svg \
    --outdir /app/work/figure --formats png,pdf
```

产出 `figure.svg`（分层可编辑、`panel:<id>` 分组、角色色签、阅读顺序连接符）、
`figure.png`（≥300dpi）、`figure.pdf`、`layout_ga.json`、`export_report.json`。
导出失败不中断，进 `export_report.json.failures` 并如实记录。

## Step 4　机器核验（一条命令，硬性门禁）

```bash
python $SK/scripts/check_ga.py --spec /app/work/ga_spec.json \
    --svg /app/work/figure/figure.svg --layout /app/work/figure/layout_ga.json \
    --parsed /app/work/parsed --export-report /app/work/figure/export_report.json \
    --outdir /app/work/check
```

核对 narrative 证据逐字命中、面板 schema、机制/图表/文本面板逐项复核（图表数值
对源数据重算比对）、主图良构与字体覆盖、导出件合规。**退出码非 0 时**：读
`/app/work/check/` 报告，**只改 ga_spec.json** 后重跑 Step 3–4。最多修两轮；
仍不过则保持 `status: partial`，把剩余 errors 如实写进 `uncertainties`——
带说明的 partial 远好于把未通过核验的图稿当正式结果。

## Step 5　组装交付（两条命令）

```bash
python $SK/scripts/build_content_map.py --spec /app/work/ga_spec.json \
    --figure-dir /app/work/figure --out /app/work/content_map.json \
    --export-report /app/work/figure/export_report.json \
    --check-report /app/work/check/check_ga.json \
    --change-records-out /app/work/figure/change_records.json
```

然后在 `/app/work/answers.json` 的 `result` 里填契约字段（`editable_source`、
`export_artifact`、`content_map: "@file:/app/work/content_map.json"`、
`compliance_checks: "@file:/app/work/check/check_ga.json"`、`exceptions` 列表），
长文本一律用 `@file:` 引用，最后：

```bash
python $SK/scripts/build_result.py --case /input/case.json \
    --answers /app/work/answers.json --outdir /app/output \
    --include /app/work/figure/figure.svg --include /app/work/figure/figure.png \
    --include /app/work/figure/figure.pdf --include /app/work/ga_spec.json \
    --include /app/work/content_map.json --include /app/work/check/check_ga.json \
    --include /app/work/figure/export_report.json
```

契约字段会自动同时写入 result.json 顶层与 `result` 对象；未提供的字段标 null 并
说明，不编造。完成后打开 PNG 肉眼复核一遍：阅读顺序是否一目了然、箭头方向与材料
陈述是否一致、图例与编码是否对应。

## 编辑模式（材料含既有图源或 task.md 要求改图）

- **优先**：先生成规格化图稿，再把要求的修改写成 `/app/work/edits.json`（格式见
  `templates/edits.json`），跑 `python $SK/scripts/edit_svg.py --source <图.svg>
  --edits /app/work/edits.json --outdir /app/work/figure`，核验时 `--svg` 指向
  `figure_edited.svg` 并加 `--change-records /app/work/figure/change_records.json`；
  改语义必须同步改 spec。
- 直接编辑外部 SVG 时：只改匹配项、不改文档结构，并在 `uncertainties` 说明
  "原图为外部来源，未重建语义结构"。只有位图则按材料重绘（回到 Step 2）并说明。

## 异常速查（先保底，再如实记录）

| 情况 | 处置 |
|---|---|
| 材料缺 narrative 某要素 | 标 `not_in_material` + reason，进 `uncertainties` |
| PDF 是扫描件/文字极少 | 按可读部分设计，缺口进 `uncertainties`，不编造 |
| 输入要求与源数据矛盾 | 以源数据为准，冲突写进 `uncertainties` |
| 实体过多图面不可读 | 面板按主线/支线拆分，或省略次要实体并说明 |
| 预算紧张 | 收缩为 3 面板最小规格（机制/图表/文本各一），**宁可 3 面板全过门禁，不要 6 面板半成品** |
| 脚本报错 | 读 stderr 与对应 report JSON 修 spec/输入；修不了就保持 partial 并记录 |

## 参考

- `docs/ga_spec.md`：ga_spec 逐字段规范（机制词表、图表绑定、编码约定）
- `docs/failure_analysis.md`：失败模式档案
- `templates/ga_spec.json`、`templates/edits.json`、`templates/checklist.md`
- `examples/minimal_example.md`：最小调用示例
- 红线：**如实记录，绝不编造**；未过核验不交正式结果；不改 SVG 只改 spec。
