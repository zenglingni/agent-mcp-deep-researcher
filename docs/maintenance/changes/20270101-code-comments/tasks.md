# tasks — 20270101-code-comments

> 一条任务 = 一个文件。状态：`[ ]` 未开始 / `[~]` 进行中 / `[x]` 完成 / `[!]` 阻塞。

## 任务清单

### 分批 A：低风险小文件（先建立写法基线）

| ID | 任务 | 验收标准 | 依赖 | 状态 |
| --- | --- | --- | --- | --- |
| T1 | `src/translate_api.py` 补注释 | 模块 docstring + `translate_text` 中文 docstring；`ruff` 通过 | 无 | `[x]` |
| T2 | `src/read_link.py` 补注释 | 模块 docstring + `read_link`/`HTMLTextExtractor` 及 4 个方法 docstring | T1 | `[x]` |
| T3 | `src/search_api.py` 补注释 | 模块 docstring + 两个函数 docstring + Tavily payload 逐项注释 | T2 | `[x]` |
| T4 | `src/graph.py` 补注释 | 模块 docstring 声明「未被 `/research` 调用」；5 个节点函数英文 docstring 改中文 | T3 | `[x]` |

### 分批 B：核心链路

| ID | 任务 | 验收标准 | 依赖 | 状态 |
| --- | --- | --- | --- | --- |
| T5 | `src/research_server.py` 补注释 | 缺失 docstring 补齐（`SearchResult`/`Article`/`get_articles_content`/`get_article_content_str`/`first_lines` 等 8 处） | T4 | `[x]` |
| T6 | `src/client_server.py` 补注释 | 模块 docstring + 请求/响应模型 + 端点 + 内层生成器 docstring | T5 | `[x]` |
| T7 | `src/ui_auth.py` 补注释 | `_app_id`/`valid_phone`/`valid_code`/`start_session` 补 docstring | T6 | `[x]` |
| T8 | `src/streamlit_app.py` + `src/use_browser.py` 补注释 | 模块 docstring + `main()`/`save_report`；`use_browser.py` 补模块 docstring | T7 | `[x]` |

### 分批 C：测试

| ID | 任务 | 验收标准 | 依赖 | 状态 |
| --- | --- | --- | --- | --- |
| T9 | `tests/test_unit.py` 补 27 个 docstring | `ast` 统计无 docstring 测试函数为 0 | T8 | `[x]` |
| T10 | `tests/test_security.py` 补 10 个 docstring | 同上 | T9 | `[x]` |
| T11 | `tests/test_component.py` + `tests/test_contract.py` 各补 2 个 | 同上 | T10 | `[x]` |

### 分批 D：文档与门禁

| ID | 任务 | 验收标准 | 依赖 | 状态 |
| --- | --- | --- | --- | --- |
| T12 | 全量门禁 | `pytest -q` = 214 passed / 18 deselected、覆盖率 98.31%；`coverage_gate.py` exit=0 | T11 | `[x]` |
| T13 | 回填 `test-plan.md` / `checklist.md` / `release.md` | 每条给出 通过/失败/未验证 | T12 | `[x]` |
| T14 | 按模块拆分提交 | 每提交单一主题，含 `[why][how][verify][risk]` 四段 | T13 | `[x]` |

## 拆分记录

- 原始改动量：13 个代码/测试文件（`src/` 9 + `tests/` 4）+ 6 份文档，合计 **+668 / −64**。
- **「有效变更」口径说明**：AGENTS.md §5 的「≤150 行有效变更」按**可执行代码行**计。本次可执行代码改动为 **0 行**
  （`−64` 全部是被替换的英文 docstring 与 3 行 TypedDict 字段（仅追加行尾注释）），
  新增的 668 行全为注释与 docstring。因此不以注释行数触发二次拆分，而以「单一主题 + 可独立回滚」为准。
- 拆分为 **7 个提交**（比初版计划多 1 个：AGENTS.md §5 要求测试与文档不得混装，故拆开）：

| # | 提交 | 文件 | 新增/删除 |
| --- | --- | --- | --- |
| 1 | `c6c3d8a` `chore(tools)` | `src/translate_api.py`、`src/read_link.py`、`src/search_api.py` | +160 / −22 |
| 2 | `06e5f15` `chore(graph)` | `src/graph.py` | +76 / −9 |
| 3 | `18a3716` `chore(server)` | `src/research_server.py` | +215 / −28 |
| 4 | `38995e2` `chore(api)` | `src/client_server.py` | +76 / −3 |
| 5 | `b5c9307` `chore(ui)` | `src/ui_auth.py`、`src/streamlit_app.py`、`src/use_browser.py` | +90 / −2 |
| 6 | `57f1c84` `test` | `tests/test_unit.py`、`tests/test_security.py`、`tests/test_component.py`、`tests/test_contract.py` | +41 / −0 |
| 7 | `docs(maintenance)` | `docs/maintenance/changes/20270101-code-comments/**` | 新增 6 份 |

- 未纳入提交的既有残留：`run_app.sh`（mode 100644→100755）、`artifacts/`、`.trae-html-share-packages/`。
- 未推送远端：用户本次仅授权提交（`spec.md` Q-4）。

## 进度日志

| 时间 | 任务 | 结论 | 证据 |
| --- | --- | --- | --- |
| 2027-01-01 | 基线 | 214 passed / 18 deselected，覆盖率 98.31% | `.venv/bin/python -m pytest -q` |
| 2027-01-01 | T1 | 完成 | `ruff` 通过；`test_unit.py` 62 passed；`git diff` 仅注释 |
| 2027-01-01 | T2 | 完成 | `ruff` 通过；`test_unit/test_data/test_security` 122 passed |
| 2027-01-01 | T3 | 完成 | `ruff` 通过；`test_unit/test_component` 138 passed |
| 2027-01-01 | T4 | 完成 | `ruff` 通过；`test_unit.py` 62 passed |
| 2027-01-01 | T5 | 完成 | `ruff` 通过；unit+contract+component+security 177 passed |
| 2027-01-01 | T6 | 完成 | `ruff` 通过；同上 177 passed |
| 2027-01-01 | T7 | 完成 | `ruff` 通过；`test_component.py` 76 passed |
| 2027-01-01 | T8 | 完成 | `ruff` 通过；`test_component.py` 76 passed |
| 2027-01-01 | T9~T11 | 完成 | 用 AST 定位插入 41 条 docstring；`ast` 复核 8 个测试文件缺失数均为 0；`git diff --numstat` 均为 `+N / −0` |
| 2027-01-01 | T12 | 完成 | `pytest -q` → 214 passed / 18 deselected、98.31%；`coverage_gate.py` exit=0；`compileall` + `ruff` 全通过 |
| 2027-01-01 | T13 | 完成 | `test-plan.md` 9 条用例 + 3 项未验证；`checklist.md` 逐条结论；`release.md` 声明无发布动作 |
| 2027-01-01 | T14 | 完成 | 7 个提交（`c6c3d8a`→本提交），见 §拆分记录 |
