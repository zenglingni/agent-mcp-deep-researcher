# tasks — 20270101-fix-ui-stream-marker

## 任务清单

| ID | 任务 | 验收标准 | 依赖 | 状态 |
| --- | --- | --- | --- | --- |
| T1 | 落 spec / design | 现状证据能指到行号，范围外非空 | 无 | `[x]` |
| T2 | 补红用例 C-19（真实分帧含标记） | 失败信息显示正文末尾带 `ENDOFTEXTSTREAM` | T1 | `[x]` |
| T3 | 实现：`STREAM_MARKER` 常量 + 循环跳过 | C-19 转绿，组件层 42 passed | T2 | `[x]` |
| T4 | 静态检查与全量回归 | `compileall` 无输出、`177 passed`、gate exit=0、ruff 通过 | T3 | `[x]` |
| T5 | 真实渲染目视复验 | 报告页 `REPORT_TAB_HAS_MARKER: False` | T4 | `[x]` |
| T6 | 回填 test-plan / release / checklist | 逐条给出 通过/失败/未验证 | T5 | `[x]` |
| T7 | 拆分为 3 个提交 | `test(ui)` / `fix(ui)` / `docs(maintenance)` | T6 | `[x]` |

## 拆分记录

- 原始改动量：`3 文件 / 约 25 行有效变更`（不含文档）
- 拆分为：`test(ui)` 红用例、`fix(ui)` 两行修复、`docs(maintenance)` 文档

## 进度日志

| 时间 | 任务 | 结论 | 证据 |
| --- | --- | --- | --- |
| 2027-01-01 | T1 | 完成 | 本目录 spec / design |
| 2027-01-01 | T2 | 完成（红） | `1 failed`，失败信息含 `ENDOFTEXTSTREAM` |
| 2027-01-01 | T3、T4 | 完成 | `42 passed`（组件）、`177 passed`（全量）、96.50%、gate exit=0、ruff OK |
| 2027-01-01 | T5 | 完成 | `REPORT_TAB_HAS_MARKER: False`，来源 3 条正常 |
