# graphical-abstract — 使用与方法说明

可被 Agent 调用的 Skill：依据固定科研材料（论文/研究描述、源数据表、既有
图源文件）**生成或编辑单页图形摘要**，方法是"叙事与面板规格 → 确定性合成 →
机器核对"三段分离：Agent 只负责把材料提炼成带逐字证据的 `ga_spec.json`
（四要素 narrative + 按阅读顺序排列的 panels）；面板渲染（机制/流程的区室
约束布局与语义箭头、图表的源数据绑定绘制、文本要点）、单页合成（角色色签 +
阅读顺序连接符 + id 命名空间）、分层可编辑 SVG 与 PNG/PDF 导出全部由确定性
脚本完成；独立核对脚本做硬性门禁（四要素覆盖与逐字证据、机制面板全量核对、
图表数值对原始表逐项重算、文本要点证据、主图结构与字体覆盖、导出像素检查）。

## 依赖

- Python 3.8+（全部脚本仅用标准库）。
- PDF 文本提取（三选一，按序自动探测，全缺时如实报错）：`pdftotext`
  （poppler，推荐）、PyMuPDF (`fitz`)、`pypdf`。
- SVG 导出（按序自动探测）：`cairosvg`、`rsvg-convert`、`inkscape`、
  chromium 系无头浏览器（含常见安装路径探测）、**LibreOffice
  (`soffice`)**（PDF 直接转换；PNG 走 soffice→PDF→`pdftoppm`）；全部
  缺失时用 **matplotlib 主图级回退**从 layout_ga.json 与各面板的
  layout.json / chart_data.json / spec.json 重绘整页预览（数值仍取源
  绑定值，在 export_report 中标注 matplotlib-master-fallback）。
  机制/单面板图另有面板级回退。仅当连 matplotlib 也没有时才交付 SVG
  并在报告与 exceptions 中如实记录导出失败，不交付降级图。
- 中文字体：matplotlib 可用时自动构建 CJK 回退链（`scripts/fonts.py`），
  核对器逐字形检查标签覆盖；有 CJK 文本时强制要求声明的 font_family
  含实际覆盖的字体族（导出渲染器不做逐字形回退），否则按 error 拦截。
- 评测平台约定：Skill 安装于 `/skills/weekly-skill/`，案例输入
  `/input/case.json` 与 `/input/task.md`，工作目录 `/app/work`，交付
  `/app/output/result.json` 及引用产物。

## 调用步骤

```bash
SK=/skills/weekly-skill          # 本地使用时指向本目录

# 1. 解析案例：清点材料、提取来源全文/源数据/既有图源；
#    --output 立即写诚实 stub result.json（最终由 build_result 覆盖）
#    --spec 预生成 ga_spec 骨架（narrative 就位，panels 留空待填写；
#    已填写的规格不会被覆盖）
python $SK/scripts/extract_case.py --case /input/case.json --input /input \
    --outdir /app/work/parsed --output /app/output \
    --answers /app/work/answers.json --spec /app/work/ga_spec.json

# 2. 由 Agent 按骨架与 docs/ga_spec.md 填写 ga_spec.json：
#    narrative 四要素（每条带逐字证据）+ panels[]（数组顺序即阅读顺序）

# 2F. 一键交付（推荐）：合成→导出→核对→来源映射→交付全链路；
#     阶段失败如实降级 partial，不静默
python $SK/scripts/run_case.py --case /input/case.json --input /input \
    --work /app/work --output /app/output --spec /app/work/ga_spec.json

# ── 以下为分步路径（调试/精细控制；run_case 即其串联）──

# 3. 合成与导出（确定性，可重复）
python $SK/scripts/build_ga.py --spec /app/work/ga_spec.json \
    --outdir /app/work/figure
python $SK/scripts/export_figure.py --svg /app/work/figure/figure.svg \
    --outdir /app/work/figure --formats png,pdf

# 3E. 编辑模式（材料含既有 SVG 或任务要求改图时）
python $SK/scripts/edit_svg.py --source /input/<既有图>.svg \
    --edits /app/work/edits.json --outdir /app/work/figure

# 4. 机器核对（硬性门禁）：存在 error 时退出码为 1；
#    未通过的图稿不得写入 result.json
python $SK/scripts/check_ga.py --spec /app/work/ga_spec.json \
    --svg /app/work/figure/figure.svg --layout /app/work/figure/layout_ga.json \
    --parsed /app/work/parsed --export-report /app/work/figure/export_report.json \
    --outdir /app/work/check
# 编辑模式加 --change-records /app/work/figure/change_records.json

# 4.5 自检（可选）：内置合成回归题集
python $SK/scripts/selfcheck.py       # 机制渲染/核对 15 用例
python $SK/scripts/selfcheck_ga.py    # 图形摘要端到端 6 用例

# 5a. 生成 content_map（图元→来源映射）与来源/修改记录
python $SK/scripts/build_content_map.py --spec /app/work/ga_spec.json \
    --figure-dir /app/work/figure --out /app/work/content_map.json \
    --export-report /app/work/figure/export_report.json \
    --check-report /app/work/check/check_ga.json \
    --change-records-out /app/work/figure/change_records.json

# 5b. 组装最终交付（长文用 "@file:路径" 引用代替手工 JSON 转义；
#     契约字段同时写入 result.json 顶层与 result 对象）
python $SK/scripts/build_result.py --case /input/case.json \
    --answers /app/work/answers.json --outdir /app/output \
    --include /app/work/figure/figure.svg \
    --include /app/work/figure/figure.png \
    --include /app/work/figure/figure.pdf \
    --include /app/work/ga_spec.json \
    --include /app/work/content_map.json \
    --include /app/work/check/check_ga.json \
    --include /app/work/figure/export_report.json \
    --include /app/work/figure/change_records.json
```

自查清单：`templates/checklist.md`。最小示例：`examples/minimal_example.md`
（示意输出，非正式案例结果）。

## 输入与输出

输入：`case.json`（含 `case_id`、`output_contract`）、`task.md`（图型、导出
格式、图面约束）、材料文件（来源 PDF/文本、CSV/TSV/JSON 源数据、既有
SVG/drawio 图源），自动清点于 `parsed/materials.json`（含 SHA256 指纹）；
`parsed/evidence_candidates.json` 提供关系/数值候选句（页码定位），证据
引文从此复制可保证逐字命中（核对器另做排印归一与跨页匹配）。

输出（`/app/output/`）：

- `result.json`：`case_id`、诚实的 `status`（success/partial/failed）、
  契约字段（如 `editable_source`、`export_artifact`、`content_map`、
  `compliance_checks`、`exceptions`，同时位于顶层与 `result` 对象）、
  `evidence`、`sources`、`uncertainties`、`human_confirm`、`change_log`。
- `figure.svg`：单页分层可编辑源文件（layer-panels/layer-reading-order；
  `panel:`/`node:`/`edge:`/`chart:` 语义 id；文本不转曲）。
- `figure.png` / `figure.pdf`：导出件，工具、DPI 与像素检查记录于
  `export_report.json`。
- `ga_spec.json`：四要素叙事、全部面板内容及其逐字证据/数据绑定。
- `content_map.json`：图元 id → 来源文件/定位/引用的逐条映射。
- `check_ga.json`：核对报告（errors/warnings/stats）。
- `change_records.json`：生成模式的来源记录或编辑模式的修改记录。

## 适用范围与限制

- 面板种类：mechanism（机制/通路）、flow（流程/技术路线）、chart（bar/line
  数据图表）、text（要点）；单页 2–6 个面板为宜，阅读顺序由 panels[] 顺序
  与角色色签保证。可选 `scale_bar`（带逐字证据）覆盖比例尺要求。
- 数据编码：机制面板节点填色（发散色带）、边宽（证据强度）；图表面板数值
  必须绑定源表或逐字引文，核对器逐项重算/命中复核；xlsx 等二进制表
  先转 CSV/TSV 或改用 quote 绑定（extract 会如实警告）。
- 缩放保护：面板合成只缩不放，缩放 <0.55 记录 layout warning（文字过小
  风险），文本面板高度按内容自适应；图表类别标签按栏宽截断（省略号 +
  warning，完整标签在 chart_data.json）。
- 版本记录：每份输入材料记录 SHA256（materials.json、result.json 的
  sources 与 change_log.versions）；export_report 记录 python 与导出
  工具版本；编辑模式保留基图与改后图两份导出报告。
- 编辑对象：SVG（drawio 可先导出 SVG 再编辑）；仅有位图时按可见内容重绘
  并在 uncertainties 说明。
- 限制：机制布局为确定性启发式（拓扑列 + 重心排序 + 交叉规避），个别复杂
  交叉会在 layout warnings 如实记录；面板合成只缩不放，超大面板会被等比
  缩小（必要时加大画布）；不做统计计算（数值一律来自源数据）；图元语义
  判断由 Agent 在写规格时完成，核对脚本只验证规格-图面-材料三者一致。
- 失败处理：材料缺要素、方向不明、命名歧义、数据与要求矛盾、导出失败分别
  写入 `uncertainties` / `human_confirm`；任何阶段失败都保留诚实的 partial
  `result.json`。

## 提交前自检

平台服务端预检会**拒绝**含不支持文件类型的提交包（实测：.log/.jsonl/
.pdf 等均被拒，CLI dry-run 查不出来）。提交前必跑：

```bash
python $SK/scripts/precheck.py     # 白名单/大小/符号链接/frontmatter/GitHub 链接
```

## 失败分析与回归题集

`docs/failure_analysis.md` 记录基础 Agent 在本题上的高频失败模式、对策与
可复跑的合成验证用例（机制回归 15 例 + 图形摘要端到端 6 例：正例通过 +
数值/引文/角色/证据负例全部检出），当前全部通过。

## 维护

版本 1.0（2026-12）：初版。四要素叙事 schema、三类面板规格、确定性单页
合成器（角色色签 + 阅读顺序连接 + id 命名空间）、源数据绑定图表渲染器、
硬性门禁核对器（含面板级子核对与数值重算）、保源编辑器、探测链导出、
合成回归题集。词表与样式约定集中在 `docs/ga_spec.md` 与各脚本顶部常量。
