# 最小调用示例（示意，非正式案例结果）

本示例说明接口与完整流程；输入为合成材料，输出为**示意输出**，不冒充
正式案例结果。

## 输入

`/input/` 下：

- `case.json`：`{"case_id": "demo-ga", "output_contract":
  {"editable_source": "...", "export_artifact": "...", "content_map": "...",
  "compliance_checks": "...", "exceptions": "..."}}`
- `task.md`：`# Draw a single-page graphical abstract from the materials.`
- `notes.md`（合成研究描述）：

  ```
  Tumor cells secrete CXCL12, which activates CXCR4 on T cells.
  Activated CXCR4 induces PI3K signaling in the cytoplasm.
  Drug A reduced cell viability from 100% to 42% after 48 hours.
  These results suggest CXCR4 blockade as a therapeutic strategy.
  ```

- `expr.csv`（合成源数据）：

  ```
  group,viability
  Control,100
  DrugA,42
  ```

## 调用

```bash
SK=/path/to/weekly-skill
python $SK/scripts/extract_case.py --case /input/case.json --input /input \
    --outdir /app/work/parsed --output /app/output \
    --answers /app/work/answers.json --spec /app/work/ga_spec.json
# Agent 按骨架填写 ga_spec.json：narrative 四要素（逐字证据）+ 三个面板
#   p1 mechanism（CXCL12 -|激活|> CXCR4 -|激活|> PI3K，三区室）
#   p2 chart（bar：Control 100 / DrugA 42，绑定 expr.csv 的
#      group/viability 列，unit "%"）
#   p3 text（结论要点一条，逐字证据）
# 一键交付（推荐；等价于下方分步命令的串联）：
python $SK/scripts/run_case.py --case /input/case.json --input /input \
    --work /app/work --output /app/output --spec /app/work/ga_spec.json

# 分步路径（调试时单独重跑某一步）：
python $SK/scripts/build_ga.py --spec /app/work/ga_spec.json \
    --outdir /app/work/figure
python $SK/scripts/export_figure.py --svg /app/work/figure/figure.svg \
    --outdir /app/work/figure --formats png,pdf
python $SK/scripts/check_ga.py --spec /app/work/ga_spec.json \
    --svg /app/work/figure/figure.svg --layout /app/work/figure/layout_ga.json \
    --parsed /app/work/parsed --export-report /app/work/figure/export_report.json \
    --outdir /app/work/check
python $SK/scripts/build_content_map.py --spec /app/work/ga_spec.json \
    --figure-dir /app/work/figure --out /app/work/content_map.json \
    --export-report /app/work/figure/export_report.json \
    --check-report /app/work/check/check_ga.json \
    --change-records-out /app/work/figure/change_records.json
python $SK/scripts/build_result.py --case /input/case.json \
    --answers /app/work/answers.json --outdir /app/output \
    --include /app/work/figure/figure.svg --include /app/work/figure/figure.png \
    --include /app/work/figure/figure.pdf --include /app/work/ga_spec.json \
    --include /app/work/content_map.json --include /app/work/check/check_ga.json \
    --include /app/work/figure/export_report.json \
    --include /app/work/figure/change_records.json
```

## 示意输出（示例）

- `figure.svg`：1200×760 单页，标题 + 三个面板（METHOD 机制面板带区室/
  语义箭头/自动图例；RESULT 柱状图带轴/单位/数值标签；CONCLUSION 要点
  面板），角色色签 + 阅读顺序连接符。
- `check_ga.json`：`{"status": "pass", "errors": [], ...}`——四要素证据
  逐字命中、图表数值 100/42 对 expr.csv 逐项重算一致、面板级子核对通过。
- `result.json`：`case_id=demo-ga`、`status=success`、五个契约字段位于
  顶层与 result 对象、附 `evidence`/`sources`/`uncertainties=[]` 等。

若把图表数值改成 `[100, 43]`，核对会以 error 拒绝（`plotted value 43 !=
source cell 42`）——这是"数值必须溯源"的硬性门禁演示。
