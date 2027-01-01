# tasks — 20270101-ui-error-dedup

## 任务清单

| ID | 任务 | 验收标准 | 依赖 | 状态 |
| --- | --- | --- | --- | --- |
| T1 | 定位三处重复渲染与四处原文透出 | 每条都在 spec §2 指到行号 | 无 | `[x]` |
| T2 | 修正既有断言 C-12 / C-14（声明旧行为→新行为） | 两条用例改为"单条固定文案 + 原文不上屏"，仍保留"错误必须透出"的意图 | T1 | `[x]` |
| T3 | 新增 C-55 / C-56（服务端 error 字段、读取中断） | 覆盖"固定文案 + 原文进会话 / 不上屏" | T2 | `[x]` |
| T4 | 实施：`query_research_api` 返回 `(响应, 错误键)`；调用方单点渲染 | 页面只出现 1 条 `st.error` | T3 | `[x]` |
| T5 | 文案去参数化（`error_*` / `body_*` 去掉 `{error}`） | 页面文本不含 `ConnectionError`/`host=`/`port=` | T4 | `[x]` |
| T6 | 上游 `error` 原文只进 `last_server_error`，日志只记类型 | C-12 / C-55 通过 | T4 | `[x]` |
| T7 | 静态与全量门禁 | `compileall` 无输出；`pytest -q` 214 passed；覆盖率 98.31%；gate exit=0；ruff 通过 | T6 | `[x]` |
| T8 | 提交 | `test(ui)`/`fix(ui)`/`docs(maintenance)` 分开提交 | T7 | `[ ]` |

## 拆分记录

- 原始改动量：`src/streamlit_app.py` 约 61 行、`tests/test_component.py` 约 83 行
- 拆分为：`test(ui)`（C-12/C-14 修正 + C-55/C-56）、`fix(ui)`（展示层改造）、`docs(maintenance)`（本套文档）
- 说明：测试先行提交会短暂为红（C-12/C-14 断言新行为，实现未改），符合"先红后绿"纪律。

## 进度日志

| 时间 | 任务 | 结论 | 证据 |
| --- | --- | --- | --- |
| 2027-01-01 | T1 | 完成 | 三处渲染：`query_research_api` / 调用方 else / 正文 body_unreachable |
| 2027-01-01 | T2~T6 | 完成 | `pytest -q tests/test_component.py --no-cov` → 76 passed |
| 2027-01-01 | T7 | 完成 | 214 passed / 18 deselected；覆盖率 98.31%；gate exit=0；ruff All checks passed |
| 2027-01-01 | T8 | 待用户批准 | 未提交 |
