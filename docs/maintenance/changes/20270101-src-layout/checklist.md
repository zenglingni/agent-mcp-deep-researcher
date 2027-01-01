# checklist — 20270101-src-layout

> 每条必须给出结论：`通过` / `失败` / `未验证`（未验证需写原因）。

## 1. 事实与范围

| 检查项 | 结论 | 证据 |
| --- | --- | --- |
| 已读完本次改动的文件及其直接调用方 | 通过 | 8 个脚本、4 个 run 脚本、3 个 Dockerfile、pytest.ini/.coveragerc/mypy.ini、pr-gate.yml、6 个测试文件 |
| 结论已按【已验证】/【推测】/【待确认】分级 | 通过 | spec.md §2、design.md §6 |
| 未改动 `spec.md` §4.2"范围外"内容 | 通过 | `git diff` 无业务逻辑行变更（8 个脚本全为 rename） |
| 未触碰 `requirements*.txt` 版本 / `.env` / `browser_use/` | 通过 | `git status` 无这些文件 |
| 未修改 HTTP 路径 / 流式分帧 / MCP 工具名 / 环境变量名 | 通过 | 运行时实测工具名与 `/research` 路径不变（test-plan §6） |

## 2. 文档完整性

| 文档 | 是否存在 | 结论 |
| --- | --- | --- |
| `spec.md` | 是 | 通过 |
| `design.md` | 是 | 通过 |
| `tasks.md` | 是 | 通过（T1-T9 已 `[x]`，T10 提交中） |
| `test-plan.md` | 是 | 通过（含执行记录与未验证登记） |
| `release.md` | 是 | 通过 |
| `checklist.md` | 是 | 本文件 |

## 3. 测试纪律

| 检查项 | 结论 | 证据 |
| --- | --- | --- |
| 无断言被删除 / 放宽 / 改为迎合实现 | 通过 | 迁移前后 62 passed / 73 collected 完全一致 |
| 未新增 `skip` / `xfail` / 移出收集范围 | 通过 | `grep -rn "skip\|xfail" tests/` 无命中 |
| 未以"覆盖率未下降"代替执行结论 | 通过 | 三服务启动与工具名均实测 |
| 未降低 `--cov-fail-under`（仍 95） | 通过 | pytest.ini diff：仅新增 `pythonpath` |

## 4. 验证执行结果

| 命令 | 结果 | 输出摘要 |
| --- | --- | --- |
| `.venv/bin/python -m compileall -q src` | 通过 | 无输出 |
| `.venv/bin/python -m ruff check .` | 通过 | `All checks passed!` |
| `.venv/bin/python -m mypy` | 通过 | `Success: no issues found in 1 source file` |
| `.venv/bin/python -m pytest -q` | 通过 | `62 passed, 11 deselected`；`src/client_server.py 100%`；`95% reached` |
| `.venv/bin/python -m pytest --collect-only -q` | 通过 | `62/73 tests collected` |
| `sh run_research_server.sh` | 通过 | 8000 LISTEN，8 个工具名称与迁移前一致 |
| `sh run_client.sh` | 通过 | 8080 LISTEN，`/openapi.json` HTTP 200 且含 `/research` |
| `sh run_app.sh` | 通过 | 8501 LISTEN，`GET /` HTTP 200 |
| `docker compose build` + `-m e2e` | 未验证 | 本轮不重建镜像（用户确认），TC-A7 |

## 5. 提交

| 检查项 | 结论 | 证据 |
| --- | --- | --- |
| 单提交单一主题 | 通过 | 提交 1 纯迁移、提交 2 src 迁移文档+AGENTS、提交 3 分层测试计划文档 |
| 提交信息含 `[why][how][verify][risk]` | 通过 | 见 `git log -3` |
| `[verify]` 与实际执行一致 | 通过 | 逐条取自 test-plan §6 |
| `git status` 无 `.env` / 临时脚本 / `__pycache__` | 通过 | 验证脚本放在 `/tmp`，未入仓 |

## 6. 剩余风险与未验证项

| # | 项 | 类型 | 影响 | 后续动作 |
| --- | --- | --- | --- | --- |
| 1 | 容器镜像未重建 | 未验证 | Dockerfile COPY 路径错误无法自动发现（已静态核对 3 处 `COPY src/...`） | 下次容器变更时一并重建验证 |
| 2 | CI 真实运行未观察 | 未验证 | 本地已复跑同款 4 条命令 | 推送后观察 pr-gate |
| 3 | 本机裸 `python` fastapi/starlette 不兼容 | 风险（存量） | `run_*.sh` 在本机需前置 `.venv/bin` 到 PATH | 属环境问题，登记 AGENTS.md §0 |

## 7. 变更文件清单

| 文件 | 变更类型 | 说明 |
| --- | --- | --- |
| `src/*.py`（8 个） | 移动 | 内容零改动 |
| `run_client.sh` / `run_research_server.sh` / `run_app.sh` | 修改 | 指向 `src/`，research 注入 `PYTHONPATH` |
| `docker/Dockerfile.{client,research,streamlit}` | 修改 | `COPY src/...`，镜像内布局与 CMD 不变 |
| `pytest.ini` / `.coveragerc` / `mypy.ini` | 修改 | `pythonpath` 与豁免、白名单路径 |
| `tests/test_extract_sources.py` / `test_sources_extraction.py` / `test_research_stream.py` | 修改 | 移除冗余 `sys.path.insert` |
| `.github/workflows/pr-gate.yml` | 修改 | compile 冒烟路径 → `src` |
| `AGENTS.md` | 修改 | 路径、目录约定、测试事实同步 |

## 8. 最终结论

- 结论：**有条件通过**（容器构建未验证）
- 条件或阻塞项：TC-A7 需在下次容器改动时一并验证
- 建议后续独立立项：`requirements.txt` 版本锁定；镜像瘦身（docling 拉入 torch+CUDA，3.4GB）
