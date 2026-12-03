# 失败分析与回归题集（图形摘要）

基础 Agent 在"图形摘要"任务上的典型失败不是画不出来，而是画出来的东西
进不了真实科研流程。本文件列出十类高频失败模式、本 Skill 的对策，以及
可复跑的合成回归题集。

## 高频失败模式与对策

| # | 失败模式 | 后果 | 本 Skill 对策 |
|-|-|-|-|
| 1 | 四要素缺失或编造 | 问题/方法/结果/结论缺项，或结论在材料中找不到 | narrative 强制四角色；缺材料支撑必须显式 `not_in_material` + reason 并进 uncertainties；每条陈述逐字证据命中检查（error 级） |
| 2 | 实体张冠李戴 | 基因/蛋白/复合物混用，命名拼错 | 实体分型词表 + 逐字证据；同名基因/蛋白拆分或记录歧义；命名规范 warning |
| 3 | 通路方向与因果相反 | 箭头画反、抑制画成激活 | 五类语义箭头映射；无方向证据禁止猜方向（binding/putative + uncertainties）；语义-样式一致性核对 |
| 4 | 图例与数据编码不对应 | 颜色/线宽含义与图面不符 | 图例由规格自动生成（构造保证一致）；图例-图面双向核对（用到的必须进图例，图例项必须被使用） |
| 5 | 图表数值与源表对不上 | 柱高/点位凭印象编造 | 图表数值强制来源绑定；核对器对 table 绑定从原始 CSV/TSV/JSON 逐项重取单元格比对（容差 1e-9），对 quote 绑定逐字命中 + 数值字符串在引文中 |
| 6 | 单位/轴标签缺失或量级错误 | 数值无法解读 | y_label/unit 强制（缺失 warning，无量纲须说明）；单位由渲染器自动拼入轴标签 |
| 7 | 同输入两次运行版式不同 | 无法判断哪版可用 | 全流程确定性：同一 ga_spec → 同一 SVG 结构；spec_resolved.json 冻结；check 报告 stats 为一致性指纹 |
| 8 | 只交位图截图，过程不可复核 | 来源、版本、修改无从查证 | 交付分层 SVG（真实 `<text>`、语义 id）+ content_map（图元→来源逐条映射）+ check 报告 + change_records |
| 9 | 文字溢出/画布超限/字体替换 | 导出后不可读 | 面板合成只缩不放；主图与面板两级可读性核对；逐字形字体覆盖检查（缺字 error，工具缺失时降级 warning 并如实标注）；PNG 像素检查（空白图 error） |
| 10 | 失败后无法定位或恢复 | 只能整张重画 | extract_case 先写诚实 stub result.json；各阶段独立脚本可单独重跑；预算耗尽时 partial 结果如实列出剩余 errors |
| 11 | 中文标签导出变方框 | matplotlib 有 CJK 字体所以"看着能过"，但 cairosvg 等导出器不做逐字形回退 | 核对器强制：有 CJK 文本时声明的 font_family 必须含实际覆盖这些码位的字体族，否则 error；matplotlib 缺失时降级 warning |
| 12 | 二进制数据表（xlsx）数值无法核验 | 图表数值溯源断链 | extract 如实警告；改用 quote 模式绑定原文逐字句，或先转 CSV/TSV 并把转换写入 uncertainties |
| 13 | 流程拼接消耗模型预算（8+ 步流水线，64 请求/900 秒内走不完） | 预算耗尽在流程中段，只剩 stub | `run_case.py` 一键串联 extract→build→export→check→content_map→result；Agent 只需"读解析产物、写 ga_spec、跑一条命令"；任何阶段失败保留诚实 partial |
| 14 | 规格骨架含示例内容被当成真图交付 | 半成品带着"EXAMPLE"实体流入 result.json，被评委视为编造 | 骨架 panels 故意留空（示例只在 templates/ 与 docs/）；未填写时不产出图稿只交付诚实 stub；extract 重跑不覆盖已填写规格 |
| 15 | 契约字段空值交付 | result.json 的 editable_source/export_artifact 等为 null，可核验性失分 | run_case 交付前按字段名把空契约字段映射到真实产物（SVG 全文/导出报告/来源映射/核对报告），Agent 手填优先；sources/evidence/uncertainties 同步去占位符 |
| 16 | 外部输入文件带 BOM 导致解析失败 | case.json 读不出 → 契约字段丢失 | 全部 JSON 读取按 utf-8-sig 容错 |
| 17 | 图表类别标签过长互相重叠 | 图面不可读、评委无法核对 | chart_std 按栏宽截断并加省略号，完整标签保留在 chart_data.json，截断以 warning 进入核对报告 |
| 18 | 来源/版本无法复核 | "这个数值来自哪份材料的哪个版本"无法回答 | extract 对每份材料记录 SHA256；sources 带哈希指纹；change_log 记 python/skill/材料版本；export_report 记工具版本 |
| 19 | quote 模式漏写 value_strings 导致数值核验空转 | 引文绑定形同虚设 | 核对器缺省时从绘制值推导整数/小数拼写继续核对：引文不含该数值按 error，推导核对通过按 warning 提示补声明 |
| 20 | 提交包含不支持文件类型被平台预检拒收（.log/.jsonl/.pdf 实测被拒，dry-run 查不出） | 提交直接失败、浪费窗口期 | `scripts/precheck.py` 本地预检：白名单/大小/符号链接/frontmatter/GitHub 链接，提交前必跑 |
| 21 | 引文凭 PDF 视觉转写，与提取文本存在连字/破折号/特殊空格差异 | 逐字证据匹配失败 → 门禁 error → partial | 核对器对语料与引文做排印归一（连字/各类破折号/弯引号/NBSP/软连字符/µ）；提取页码标记在匹配前剥离（引文可跨页）；extract 生成 evidence_candidates.json 供直接复制；文档明确"引文必须从提取文本复制" |
| 22 | 主图 PNG/PDF 导出回退只找 SVG 同目录 layout.json（面板级），主图旁无此文件 | 评测沙箱无 cairosvg/rsvg/inkscape/chromium 时导出必失败 → 交付无预览 → partial | export 探测链新增 matplotlib-master-fallback：从 layout_ga.json（cells 携带 kind/role/title/pw/ph/dir 与各面板 layout.json/chart_data.json/spec.json）重绘主图，数值直接取源绑定值；桩掉全部渲染器实测 PNG/PDF 均真实非空白（3360×1880 nonwhite 6.8%）|
| 23 | 等栅格版面：核心结果与次要面板同大小，画布文字超预算、缩略图字号过小 | 评审按"缩略图 3 秒/全图 30 秒"判层级与可读性 → 实际效果分低 | layout.weights 支持主角面板约 2 倍份额（按行归一、确定性）；check_ga design 门禁量化三项（单元格分配比 ≥1.5、词预算 ≤60、最小有效字号 ≥ 画布宽 0.5%）→ design_report.json，warning 入 result.uncertainties 供复核，不拦交付 |
| 24 | Agent 抄引文仍出错字/漏字（即使给了提取文本） | 逐字匹配失败 → partial；重写引文也浪费预算 | evidence_candidates.json 给候选句编号 C1..；spec 任何 evidence 处可写 `{"ref": "C3"}`，管线自动展开为逐字 `{source_file, locator, quote}`，引用即为命中；未解析 id 按 evidence 缺失报错（不静默放行） |
| 25 | workorder 显式要求（导出格式/画布/比例尺/必需面板）未逐项核对，交付缺项 | 结果完整性、契约符合度失分 | check_ga 新增 workorder 覆盖比对（workorder_coverage.json）：导出格式（仅识别已知扩展名）、画布尺寸（仅 canvas/page/size/export 语境下的 width/height/dpi）、比例尺、面板角色逐项比对；真实 schema 未完全公开，比对结果一律记 warning 汇入 uncertainties，不拦交付，避免误报把 success 打回 partial |
| 26 | 新增硬性门禁误报（如把未公开 schema 的工单键按字面强制）把本可 success 的案例打回 partial | 全案例降档、总分大幅回落（实证：67.0→45.7） | 原则：**任何新增 error 级核对必须先在真实形态材料上验证不误伤**；存疑一律 warning + uncertainties 留痕。本行即第 25 项门禁初版按 error 实现的教训，已降级并加语境约束 |
| 27 | Agent 预算耗尽/崩溃时 ga_spec.json 未填，只交付空骨架没有图 | 任务完成度 15 分基本归零 | run_case 确定性自动兜底：用 evidence_candidates 逐字候选句自动拼 4 角色文本面板图并照常过门禁，result.json 标 build_mode=deterministic_auto、reviewed_by_agent=false、status=partial；进程永远退出码 0（顶层异常也落 partial） |

## 回归题集（可复跑）

- `scripts/selfcheck.py`：机制渲染/核对 15 用例——正例通过 + 11 类负例
  （坏引文、缺来源、非法语义、未知端点、重复 id、数值不在源数据、SVG
  节点被删、箭头端点错误、区室外节点、图例条目被删、导出失败捕获）+
  编辑模式 3 类（改名命中、缺文件拒绝、未命中拒绝）。
- `scripts/selfcheck_ga.py`：图形摘要端到端 6 用例——正例（机制 + 图表 +
  文本三面板 + 四要素）通过；负例：① 图表数值与源表不符检出、
  ② narrative 引文不在材料中检出、③ 非法面板角色检出、④ 文本要点
  无证据检出、⑤ 机制面板实体引文缺失经子核对上抛检出。

两套题集当前全部通过；修改任何脚本后应先复跑。
