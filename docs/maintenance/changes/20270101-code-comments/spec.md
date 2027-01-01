# spec — 20270101-code-comments

## 1. 变更元信息

| 项 | 值 |
| --- | --- |
| CHANGE-ID | `20270101-code-comments`（目录名与之一致） |
| 标题 | 为 `src/` 与 `tests/` 全量补齐中文注释 |
| 风险等级 | `P3`（纯注释与文档，零逻辑变更；按 AGENTS.md §7 由影响面定级） |
| 提出人 / 执行人 | 用户 / AI |
| 日期 | 2027-01-01 |
| 关联提交 | 见 `tasks.md` §拆分记录（按模块拆分 6 个提交） |

## 2. 背景与现状证据

- 【已验证】注释覆盖不均：同一个仓库里存在三种状态——
  - `src/use_browser.py`（64 行）逐段中文注释，粒度到「每行为什么这么写」；
  - `src/ui_auth.py`（333 行）、`src/streamlit_app.py`（757 行）、`src/client_server.py`（288 行）关键分支有中文注释，但**模块级 docstring 与部分公共函数缺失**；
  - `src/read_link.py`（51 行）、`src/search_api.py`（83 行）、`src/translate_api.py`（44 行）、`src/graph.py`（218 行）几乎只有英文单行 docstring，`graph.py` 的五个节点函数全部是 `"""Understand the research task..."""` 这类**复述函数名**的英文注释。
- 【已验证】证据（命令 + 输出摘要）：
  - `wc -l src/*.py` → 9 个业务文件共 2 210 行，其中 `graph.py` 218 行、`research_server.py` 372 行、`streamlit_app.py` 757 行；
  - 测试侧：`ast` 统计测试函数 docstring 缺口 —— `test_unit.py` 58 个测试函数中 27 个无 docstring、`test_security.py` 23 个中 10 个无、`test_component.py` 76 个中 2 个无、`test_contract.py` 16 个中 2 个无，其余 4 个测试文件已全覆盖。
- 【已验证】现状调用链：`streamlit_app.py` → `POST /research`(`client_server.py`) → MCP 工具(`research_server.py`) → `search_api`/`read_link`/`translate_api`/`arxiv`/`docling`。注释缺失集中在**这条链路上被 LLM 间接调用的工具函数**，即最需要上下文解释的位置。
- 【推测】成因：仓库由多人/多轮迭代拼接而成（`git log` 仅 1 个 `first commit` 后追加修复），注释风格随提交者变化，从未统一。

## 3. 目标

1. `src/` 下 8 个业务文件（`use_browser.py` 除外，已达标）**每个文件顶部有中文模块级 docstring**，说明职责边界与阅读顺序。
2. 每个**函数/方法/类**有中文 docstring，至少覆盖「职责 / 参数 / 返回 / 异常」中适用的项；`src/graph.py` 中 5 个复述函数名的英文 docstring 全部替换为说明「输入输出与副作用」的中文描述。
3. 关键分支、魔法值、脆弱点（协议分界符、绕过 Streamlit 主题的选择器、`recursion_limit` 取值、URL 裁剪字符集等）**有行内注释说明「为什么」**。
4. `tests/` 下缺失 docstring 的 **41 个测试函数**补齐一句话中文说明，写清「锁定的是哪条业务行为/哪个缺陷回归」，不写「测试 X 函数」这类复述。
5. 文档同步：本变更目录下 6 份文档齐备，且 `test-plan.md` 记录真实执行结果。
6. 全量门禁保持绿：`pytest -q` 仍为 214 passed / 18 deselected、覆盖率不低于 98%。

## 4. 范围

### 4.1 范围内

| 文件 | 改动性质 |
| --- | --- |
| `src/graph.py` | 模块 docstring + 5 个节点函数英文 docstring 改中文 + 行内注释 |
| `src/read_link.py` | 模块 docstring + `read_link`/`HTMLTextExtractor` 及方法 docstring + 行内注释 |
| `src/search_api.py` | 模块 docstring + 两个检索函数 docstring + 参数表逐项注释 |
| `src/translate_api.py` | 模块 docstring + `translate_text` docstring 中文化 |
| `src/research_server.py` | 补 `SearchResult`/`Article`/`get_articles_content`/`get_article_content_str`/`first_lines` 等缺失 docstring |
| `src/client_server.py` | 模块 docstring + `ResearchRequest`/`ResearchResponse`/`research` 端点说明 |
| `src/streamlit_app.py` | 模块 docstring + `main()`/`save_report` docstring |
| `src/ui_auth.py` | 补 `_app_id`/`valid_phone`/`valid_code`/`start_session` 缺失 docstring |
| `tests/test_unit.py` | 27 个测试函数补中文 docstring |
| `tests/test_security.py` | 10 个测试函数补中文 docstring |
| `tests/test_component.py` | 2 个测试函数补中文 docstring |
| `tests/test_contract.py` | 2 个测试函数补中文 docstring |
| `docs/maintenance/changes/20270101-code-comments/**` | 6 份变更文档 |

### 4.2 范围外（本次明确不做）

- **不改任何逻辑、签名、默认值、断言、文案、日志级别**：本次是 `chore` 级注释补齐，任何一行可执行代码的语义变化都算越界。
- 不动 `browser_use/`（vendored 第三方，AGENTS.md §2.2 禁改），其中既有的英文/无注释一律保留。
- 不动 `.env`、`requirements.txt`、`pytest.ini`、`.coveragerc`、`.github/`、`docker-compose.yml`。
- 不为 `graph.py` 补业务实现（其 `collect_data` 的 `"Simulated data collection"` 占位属 AGENTS.md §8-4 独立技术债，只加注释说明现状，不修）。
- 不新增依赖、不引入注释规范工具（如 `pydocstyle`/`interrogate`），避免改动 CI。
- 不重排代码、不统一引号/空行风格（格式化必须独立提交，本次不做）。

## 5. 可观察验收条件

| # | 验收条件（可观察） | 判定方式 | 对应用例 ID |
| --- | --- | --- | --- |
| AC-1 | `src/` 8 个待改文件均有中文模块 docstring | `ast.get_docstring(module)` 非空且含中文 | TC-1 |
| AC-2 | `src/` 全部顶层函数/类/方法均有 docstring | `ast` 遍历断言缺失数为 0 | TC-1 |
| AC-3 | 4 个测试文件的 41 个测试函数补齐 docstring | `ast` 遍历断言缺失数为 0 | TC-2 |
| AC-4 | 无任何可执行语句变化 | `git diff -U0` 中除注释/docstring 外无代码行变化；`pytest -q` 结果与基线逐字一致（214 passed / 18 deselected） | TC-3 |
| AC-5 | 语法与静态检查通过 | `.venv/bin/python -m compileall -q src` 输出为空；`ruff check <改动文件>` 通过 | TC-4 |
| AC-6 | 覆盖率不下降 | `pytest -q` 末行覆盖率 ≥ 98% | TC-3 |
| AC-7 | 文档齐备 | `docs/maintenance/changes/20270101-code-comments/` 下 6 份文件均存在且 checklist 逐条有结论 | TC-5 |

## 6. 非功能约束

- [x] 外部契约不变（HTTP 路径、请求/响应分帧、MCP 工具名、环境变量名）
- [x] 不新增第三方依赖
- [x] 配置向后兼容（旧 `.env` 仍可启动）
- [x] 不引入数据库操作
- [x] 日志不含密钥 / 完整 prompt
- [x] 注释与代码事实一致：每条注释都能被对应代码行印证，禁止编造未实现的意图

## 7. 待确认问题

| # | 问题 | 阻塞了什么 | 需谁确认 |
| --- | --- | --- | --- |
| Q-1 | 已裁决：范围=`src/`+`tests/`，`browser_use/` 除外 | — | 用户（2027-01-01 已确认） |
| Q-2 | 已裁决：粒度为「函数级 docstring + 关键分支/魔法值行内注释」，不逐行 | — | 用户（2027-01-01 已确认） |
| Q-3 | 已裁决：按模块拆多个提交，每提交 ≤150 行有效变更 | — | 用户（2027-01-01 已确认） |
| Q-4 | 是否推送远端 | 提交后动作 | 【待确认】用户未授权 push，本次不推 |
