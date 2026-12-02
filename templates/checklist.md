# 交稿自查清单（图形摘要）

交付前逐项核对；任一项为"否"时回到对应阶段修复。

## 内容与证据
- [ ] narrative 四要素齐全；每条 statement 有逐字证据；缺材料的要素标了
      `not_in_material` + reason 并写入 uncertainties。
- [ ] 每个面板的 role 合法且与内容相符；panels[] 顺序即"问题→方法→
      结果→结论"阅读顺序。
- [ ] 机制/流程面板每个实体、每条边有逐字证据；无方向证据的关系未猜
      方向（binding/putative + uncertainties）。
- [ ] 图表面板每个系列绑定了来源（table 或 quote）；轴标签、单位齐全；
      多系列全部命名。
- [ ] 文本面板每条要点非空且有逐字证据。
- [ ] 图上没有任何材料之外的实体、关系、数值或论断。
- [ ] 辅助信息按任务要求覆盖：图例（自动生成）、单位（轴标签）、
      比例尺（如要求，scale_bar 带证据）。
- [ ] 无面板缩放 <0.55 的 layout warning；如有已按文档处置。

## 机器核对
- [ ] `check_ga.py` 退出码为 0（status: pass）；报告已随附。
- [ ] 残留的 warning 已逐条审阅，无法消除的写入 `human_confirm` 或
      `uncertainties`。
- [ ] 编辑模式：`change_records.json` 全部命中、结构保持，已随附。
- [ ] 重复运行一致性：同一 ga_spec 重跑 build_ga + check_ga，stats
      指纹一致（面板数/实体数/边数/图表数值数）。

## 导出与交付
- [ ] `figure.svg` 为分层可编辑源文件（真实 `<text>`、语义 id）。
- [ ] `figure.png`/`figure.pdf` 由探测链真实导出；export_report 记录
      工具、DPI、像素检查（非空白）。
- [ ] `content_map.json` 覆盖四要素、实体/边、图表系列、文本要点。
- [ ] `result.json` 含 `case_id`、诚实 `status`、全部 output_contract
      字段（顶层与 result 对象均有）、`evidence`、`sources`、
      `uncertainties`、`human_confirm`、`change_log`。
- [ ] 所有 `--include` 产物已复制到 `/app/output/` 且非空。
