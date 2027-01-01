# tasks — 20270101-src-layout

> 一条任务 = 一个可独立验证的原子动作。每完成一条即停下汇报。
> 状态：`[ ]` 未开始 / `[~]` 进行中 / `[x]` 完成 / `[!]` 阻塞

## 任务清单

| ID | 任务 | 验收标准 | 依赖 | 状态 |
| --- | --- | --- | --- | --- |
| T1 | `git mv` 8 个业务脚本到 `src/` | `ls src/*.py` 计 8；`git status` 显示 rename；`git diff -M --stat` 业务行数为 0 | 无 | `[x]` |
| T2 | 改 4 个 `run_*.sh` 指向 `src/`，research 脚本注入 `PYTHONPATH=<repo>` 并 `cd` 到仓库根 | 3 个脚本各自启动后端口 8000/8080/8501 均 LISTEN | T1 | `[x]` |
| T3 | 改 3 个 `docker/Dockerfile.*` 的 COPY 源为 `src/`（镜像内 `/app` 布局不变） | `grep -n "COPY src/" docker/Dockerfile.*` 命中 3 处；`CMD` 未变 | T1 | `[x]` |
| T4 | 改 `pytest.ini`（`pythonpath = . src`）、`.coveragerc`（`src/graph.py`）、`mypy.ini`（`files = src/client_server.py`） | `pytest -q` 覆盖率报告出现 `src/client_server.py`；`mypy` 输出 Success | T1 | `[x]` |
| T5 | 3 个测试文件移除各自的 `sys.path.insert`（改由 `pythonpath` 单一真值注入） | `pytest -q` → 62 passed / 11 deselected；断言零改动 | T4 | `[x]` |
| T6 | 改 `.github/workflows/pr-gate.yml` 的 compile 冒烟路径为 `src` | 本地复跑同一命令无报错 | T1 | `[x]` |
| T7 | 静态检查三连 | `compileall -q src` 空输出；`ruff check .` 无输出；`mypy` Success | T1-T6 | `[x]` |
| T8 | 本地启动三服务复验 | 8000/8080/8501 三个端口 LISTEN，MCP 工具 8 项名称不变 | T2 | `[x]` |
| T9 | 更新 `AGENTS.md` 事实基线中的路径与相关事实 | 文中不再出现根路径 `client_server.py` 等失效引用 | T7 | `[x]` |
| T10 | 提交：`refactor(src)` + `docs(maintenance)` ×2 | 提交信息含 `[why][how][verify][risk]` 四段；`git status` 干净 | T9 | `[~]` |

## 执行偏差记录

| 计划 | 实际 | 原因 |
| --- | --- | --- |
| T5 原定"6 个测试文件都去掉 sys.path 注入" | 只改了 3 个（`test_extract_sources` / `test_sources_extraction` / `test_research_stream`） | 另外 3 个文件（`test_container_compose` / `test_pip_audit_gate`）用 `REPO_ROOT` 作为**子进程 cwd 与文件路径**，不是导入注入，必须保留 |
| T8 原定直接 `sh run_*.sh` | 先 `docker compose down` 释放端口，且 PATH 前置 `.venv/bin` | 8000/8080/8501 被上一轮容器验证的旧镜像容器占用；本机裸 `python` 的 fastapi/starlette 不兼容（既有问题） |
| T10 原定 2 个提交 | 拆成 3 个 | 分层测试计划（`20270101-test-pyramid` 6 份文档）是独立主题，不与 src 迁移文档混装 |

## 拆分记录

- 原始改动量：约 26 文件 / 有效逻辑行 0（纯路径）。
- 拆分为 3 个提交：
  1. `refactor(src): 业务脚本迁入 src/ 并同步启动、容器与质量配置路径`
     （8 rename + 3 脚本 + 3 Dockerfile + 3 配置 + 3 测试 + 1 CI）。
     说明：本次**必须原子提交**——只改 rename 会让三服务与测试在中间提交上全部失效，
     违背"每个提交可独立回滚且可运行"。文件数虽超 3，但有效逻辑变更行数为 0，风险按 P1 由影响面判定。
  2. `docs(maintenance): 落 src 迁移变更文档并同步 AGENTS.md 路径事实`
  3. `docs(maintenance): 落分层测试体系变更文档（含测试计划）`

## 进度日志

| 时间 | 任务 | 结论 | 证据 |
| --- | --- | --- | --- |
| 2027-01-01 | T1 | 完成 | `git status` 显示 8 条 `R -> src/`，根目录无业务 `.py` |
| 2027-01-01 | T2-T6 | 完成 | 3 脚本 + 3 Dockerfile + 3 配置 + 3 测试 + CI 全部改完 |
| 2027-01-01 | T7 | 完成 | compileall 空输出；ruff `All checks passed`；mypy `Success`；pytest `62 passed` |
| 2027-01-01 | T8 | 完成 | MCP 8000 8 工具；API 8080 `/research`；UI 8501 HTTP 200 |
| 2027-01-01 | T9 | 完成 | AGENTS.md 路径与测试事实已同步 |
