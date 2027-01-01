# tasks — 20270101-ui-dark-mode-contrast

> 本变更已完成，全清单 `[x]`。CSS 变更无法用 AppTest 断言，故验证以计算样式探测 + 全量门禁为主。

## 任务清单

| ID | 任务 | 验收标准 | 依赖 | 状态 |
| --- | --- | --- | --- | --- |
| T1 | 复现：Playwright `color_scheme=dark` 打开页面 | 与用户截图一致：选项文字白、当前值贴轨道 | 无 | `[x]` |
| T2 | 定位根因：抓计算样式 | 取得 `radio p` / 刻度 / 当前值的计算色与 `top` | T1 | `[x]` |
| T3 | 实施：`_CSS` 增 3 条颜色规则 + 1 条位置规则 | 仅 `streamlit_app.py`，8 行以内 | T2 | `[x]` |
| T4 | 深色复验（含报告列表） | 三项 radio 文字为 `rgb(15,23,42)`；`value.top=-32px` | T3 | `[x]` |
| T5 | 浅色对照 | 浅色下计算样式与修复前一致 | T3 | `[x]` |
| T6 | 静态与全量门禁 | `compileall` 无输出；`pytest -q` 212 passed；覆盖率 97.82%；gate exit=0；ruff 通过 | T3 | `[x]` |
| T7 | 文档与提交 | 本目录 6 份文档；`fix(ui)` + `docs(maintenance)` 两个提交 | T6 | `[x]` |

## 拆分记录

- 原始改动量：`src/streamlit_app.py` 8 行（+8 / −0，其中 4 行为注释与规则说明）
- 拆分为：`fix(ui)`（样式修复）、`docs(maintenance)`（本套文档）
- 说明：未拆出测试提交——AppTest 无法断言计算样式，强行加"恒真"断言属反作弊条款禁止项。

## 进度日志

| 时间 | 任务 | 结论 | 证据 |
| --- | --- | --- | --- |
| 2027-01-01 | T1 | 完成 | `/tmp/sidebar_dark.png` 与用户截图一致 |
| 2027-01-01 | T2 | 完成 | 深色 `radio p` = `rgb(250,250,250)`；浅色 = `rgb(49,51,63)`；`value.top=-22.4px`、`color=rgb(255,75,75)` |
| 2027-01-01 | T3 | 完成 | `streamlit_app.py` +8 行 |
| 2027-01-01 | T4 | 完成 | 深色 + 报告列表：3 项 radio 均 `rgb(15,23,42)`；`value.y=263` vs `slider.y=243`；`/tmp/dark_sidebar_after.png` |
| 2027-01-01 | T5 | 完成 | 浅色：文字 `rgb(15,23,42)`、圆点 `rgb(47,91,255)`/`rgb(199,210,232)`，与修复前一致 |
| 2027-01-01 | T6 | 完成 | `pytest -q` → 212 passed / 18 deselected；97.82%；gate exit=0；ruff All checks passed |
