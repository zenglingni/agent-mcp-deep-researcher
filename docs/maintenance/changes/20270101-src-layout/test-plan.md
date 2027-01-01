# test-plan — 20270101-src-layout

> 原则：失败即失败。禁止删除断言、放宽断言、`skip`/`xfail`、移出收集范围、改预期值迎合实现。
> 未实际执行的用例必须登记为"未验证"。

## 1. 环境前置

| 项 | 要求 | 当前状态 |
| --- | --- | --- |
| Python | 本机 `.venv` 3.12.12；容器 3.11 | 【已验证】 |
| 依赖 | `.venv` 已装齐（pytest 8.3.4 / pytest-cov 7.1.0 / httpx 0.29.0 / ruff / mypy） | 【已验证】 |
| 环境变量 | 离线用例用假值（`OPENAI_API_KEY` 等），不读 `.env` | 【已验证】 |
| 外网 | 离线用例不需要 | 【已验证】 |
| 容器 | 本轮不重建镜像 | 【已验证】不执行 |

## 2. 用例矩阵

| ID | 类型 | 场景 | 前置 | 步骤 / 命令 | 预期 | 结果 |
| --- | --- | --- | --- | --- | --- | --- |
| TC-A1 | 静态 | 目录结构 + 零逻辑改动 | 迁移完成 | `ls *.py; ls src/*.py; git diff -M --stat HEAD~1` | 根无业务 py；src 8 个；全部 rename | **通过** |
| TC-A2 | 静态 | 语法/导入冒烟 | 迁移完成 | `.venv/bin/python -m compileall -q src` | 无输出（exit 0） | **通过** |
| TC-A3 | 回归 | 全量离线用例 | 迁移完成 | `.venv/bin/python -m pytest -q` | `62 passed, 11 deselected`；`src/client_server.py` 100%；`95% reached` | **通过** |
| TC-A3b | 回归 | 收集数不变 | 迁移完成 | `.venv/bin/python -m pytest --collect-only -q \| tail -2` | `73` 条被收集 | **通过** |
| TC-A4 | 静态 | lint + 类型 | 迁移完成 | `ruff check .`；`mypy` | 均无错误 | **通过** |
| TC-A5 | 手工 | 三服务启动 | 迁移完成、`.env` 存在 | 分别 `sh run_research_server.sh` / `run_client.sh` / `run_app.sh`，`lsof -i tcp:<port>` | 8000/8080/8501 均 LISTEN | **通过** |
| TC-A6 | 手工 | MCP 工具数与名称 | TC-A5 的 8000 存活 | 客户端 `get_tools()` | 8 个工具，名称不变 | **通过**（8 个，名称逐一比对一致） |
| TC-A7 | 容器 | 镜像可构建且布局正确 | Docker 可用 | `docker compose build` + `-m e2e` | 3 镜像构建成功，`/app/*.py` 存在 | **未验证（本轮不重建）** |
| TC-A8 | 回归 | CI 同款命令 | 迁移完成 | 复跑 `pr-gate.yml` 的 compile / lint / mypy / pytest / collect-guard | 全绿 | 本地 4 项通过；GitHub Actions 实跑未验证 |

> 类型取值范围：`静态` / `回归` / `手工` / `容器` / `单测` / `集成`。

## 3. 缺陷复现用例

本变更为结构性迁移，无缺陷修复，故无"红→绿"用例。
对应要求：**迁移前后逐项一致的回归证据**（TC-A3 / TC-A3b）替代红绿证据。

## 4. 未验证登记

| 项 | 未验证原因 | 解除条件 | 风险影响 |
| --- | --- | --- | --- |
| TC-A7 容器构建与运行 | 镜像重建需 20~25 分钟且磁盘压力大（见 20261231 记录），本轮用户已确认跳过 | 执行 `docker compose build` 成功 | 镜像内 COPY 路径错误无法被自动化发现；已用 `grep` 人工核对 COPY 行 |
| TC-A8 CI 真实执行 | 需推送触发 GitHub Actions | 推送后观察 run 结果 | 本地已复跑同款命令，风险低 |

## 5. 覆盖率

- 基线（迁移前实测）：`client_server.py` 语句 91/91、分支 20/20，覆盖率 100%，`--cov-fail-under=95` 通过。
- 本变更验收口径：覆盖率**不得下降**，且报告路径显示为 `src/client_server.py`。
- 不新增覆盖率阈值；扩面到 `src` 全量属 `20270101-test-pyramid`。

## 6. 执行记录

| 时间 | 命令 | 结果 | 输出摘要 |
| --- | --- | --- | --- |
| 2027-01-01 | `.venv/bin/python -m pytest -q`（迁移前基线） | 通过 | `62 passed, 11 deselected`；`client_server.py 100%` |
| 2027-01-01 | `.venv/bin/python -m pytest --collect-only -q`（迁移前基线） | 通过 | `62/73 tests collected (11 deselected)` |
| 2027-01-01 | `git mv` 8 个脚本 → `src/` | 通过 | `git status` 显示 8 条 `R xxx.py -> src/xxx.py`；根目录 `ls *.py` 为空 |
| 2027-01-01 | `.venv/bin/python -m compileall -q src` | 通过 | 无输出（exit 0） |
| 2027-01-01 | `.venv/bin/python -m ruff check .` | 通过 | `All checks passed!`（迁移初版有 3 处 `F401 pathlib.Path` 冗余导入，已随 sys.path 注入移除一并清理） |
| 2027-01-01 | `.venv/bin/python -m mypy` | 通过 | `Success: no issues found in 1 source file`（白名单已指向 `src/client_server.py`） |
| 2027-01-01 | `.venv/bin/python -m pytest -q` | 通过 | `62 passed, 11 deselected`；覆盖率报告为 **`src/client_server.py 100%`**，`Required test coverage of 95% reached` |
| 2027-01-01 | `.venv/bin/python -m pytest --collect-only -q` | 通过 | `62/73 tests collected (11 deselected)`，与迁移前一致 |
| 2027-01-01 | `sh run_research_server.sh`（PATH 前置 `.venv/bin`） | 通过 | 8000 LISTEN；MCP 工具 **8 个**且名称不变：`LinkReader, Translator, browse_url, extract_article_content, get_article_preview, search_arxiv, search_by_api, web_search` |
| 2027-01-01 | `sh run_client.sh` | 通过 | 8080 LISTEN；`GET /openapi.json` → HTTP 200，`title=Deep Research Report API`，`paths=['/research']` |
| 2027-01-01 | `sh run_app.sh` | 通过 | 8501 LISTEN；`GET /` → HTTP 200 |
| 2027-01-01 | `docker compose down`（释放被旧容器占用的 8000/8080/8501） | 通过 | 3 个容器与 network 已移除，端口释放 |

> 启动验证的补充说明：本机裸 `python`（miniforge）的 fastapi/starlette 版本不兼容
> （`ImportError: cannot import name 'body_limit' from 'starlette.middleware'`），属**迁移前既有环境问题**。
> 为使被验证变量只剩"脚本路径改动"，验证时仅在 PATH 前置 `.venv/bin`，脚本内容仍调用 `python`，未改解释器。
> 该环境问题已在 AGENTS.md §0 登记。

## 7. 已知不通过项

| ID | 状态 | 原因 | 是否本次引入 |
| --- | --- | --- | --- |
| TC-A7 | 未验证 | 本轮不重建镜像（用户确认） | 否 |
