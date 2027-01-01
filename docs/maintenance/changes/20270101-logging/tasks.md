# tasks — 20270101-logging

| ID | 任务 | 验收标准 | 依赖 | 状态 |
| --- | --- | --- | --- | --- |
| T1 | 盘点 print 落点与测试影响面 | 得到 20 处清单；确认无既有用例断言业务 print | 无 | `[x]` |
| T2 | 补红用例 S-08a~S-08e（安全层） | 改造前 5 条全部失败 | T1 | `[x]` |
| T3 | 补静态护栏 S-08f（6 个模块不得有 print/pprint） | 对 HEAD 版本验证命中 20 处（即可为红） | T1 | `[x]` |
| T4 | 实施 `research_server.py` + `client_server.py` | 两文件 print 归零，日志级别符合契约 | T2,T3 | `[x]` |
| T5 | 实施 `search_api.py` + `read_link.py` + `translate_api.py` | 三文件 print/pprint 归零 | T4 | `[x]` |
| T6 | 实施 `streamlit_app.py` | print 归零，`st.error` 行为不变 | T5 | `[x]` |
| T7 | 静态检查 | `compileall` 无输出；`ruff check .` 通过 | T6 | `[x]` |
| T8 | 全量回归 + 覆盖率门禁 | `pytest -q` → 171 passed / ≥96%；门禁 `[OK]` | T6 | `[x]` |
| T9 | 残留核对 | 排除 `graph.py`/`use_browser.py` 后无 print/pprint | T8 | `[x]` |
| T10 | 文档与提交 | 6 份文档齐备；按主题拆 6 个提交 | T8,T9 | `[x]` |

## 拆分记录

- 业务改动跨 6 个文件，超过 AGENTS.md §5 的"≤3 文件"建议，按主题拆为：
  1. `fix(server)`：`research_server.py` + `client_server.py`
  2. `fix(tools)`：`search_api.py` + `read_link.py` + `translate_api.py`
  3. `fix(ui)`：`streamlit_app.py`
- 外加 `test(tests)`（红）、`docs(maintenance)`。

## 进度日志

| 时间 | 任务 | 结论 | 证据 |
| --- | --- | --- | --- |
| 2027-01-01 | T1 | 完成 | 20 处：research_server 9 / client_server 6 / search_api 3 / read_link 1 / translate_api 1 / streamlit 1 |
| 2027-01-01 | T2 | 完成（红） | `5 failed, 17 passed in 1.95s` |
| 2027-01-01 | T3 | 完成 | 对 HEAD 版本扫描命中 20 处 |
| 2027-01-01 | T4 | 完成 | compileall OK |
| 2027-01-01 | T5 | 完成 | 同上 |
| 2027-01-01 | T6 | 完成 | 同上 |
| 2027-01-01 | T7 | 完成 | `All checks passed!` |
| 2027-01-01 | T8 | 完成 | `171 passed, 18 deselected in 31.88s`，TOTAL 96.32% |
| 2027-01-01 | T9 | 完成 | `生产链路已无 print/pprint` |
| 2027-01-01 | T10 | 完成 | 见 §提交记录 |

## 提交记录

| 提交 | 类型 | 内容 |
| --- | --- | --- |
| `<test commit>` | `test(tests)` | S-08a~S-08f（改造前为红） |
| `<server commit>` | `fix(server)` | research_server + client_server |
| `<tools commit>` | `fix(tools)` | search_api + read_link + translate_api |
| `<ui commit>` | `fix(ui)` | streamlit_app |
| `<docs commit>` | `docs(maintenance)` | 本变更 6 份文档 |
