# test-plan — 20270101-code-comments

> 原则：失败即失败。禁止删除断言、放宽断言、`skip`/`xfail`、移出收集范围、改预期值迎合实现。
> 未实际执行的用例必须登记为"未验证"，不得默认通过。

## 1. 环境前置

| 项 | 要求 | 当前状态 |
| --- | --- | --- |
| Python | `.venv/bin/python`（本机 3.12.12） | 【已验证】 |
| 依赖 | 仓库 `.venv` 已装齐（含 pytest 8.x、pytest-cov） | 【已验证】 |
| 环境变量 | 由 `tests/conftest.py` 注入假值，**不读 `.env`** | 【已验证】 |
| 外网 | 默认集合完全不联网（`_guard_real_network` 拦截 `socket.connect`） | 【已验证】 |
| 测试框架 | pytest（`pytest.ini` 的 8 个 marker + `--cov=src --cov-fail-under=80`） | 【已验证】 |

## 2. 用例矩阵

> 本次是**纯注释变更**，没有新增业务行为，因此不新增用例；验证目标是「注释前后行为逐字一致」。

| ID | 类型 | 场景 | 前置 | 命令 | 预期 | 结果 |
| --- | --- | --- | --- | --- | --- | --- |
| TC-1 | 静态 | `src/` 模块与函数 docstring 齐全 | 无 | `ast` 遍历 `src/*.py`（见 §6 脚本） | 缺失数 0，且模块 docstring 含中文 | 通过 |
| TC-2 | 静态 | 4 个测试文件的测试函数 docstring 齐全 | 无 | `ast` 遍历 `tests/test_*.py` | 8 个文件缺失数均为 0 | 通过 |
| TC-3 | 回归 | 全量默认集合与基线一致 | 无 | `.venv/bin/python -m pytest -q` | 214 passed / 18 deselected，覆盖率 98.31% | 通过 |
| TC-4 | 静态 | 语法与风格 | 无 | `.venv/bin/python -m compileall -q src` + `.venv/bin/python -m ruff check src tests` | 均无输出 / `All checks passed!` | 通过 |
| TC-5 | 门禁 | 分层覆盖率阈值 | 先生成 `coverage json` | `.venv/bin/python .github/scripts/coverage_gate.py artifacts/coverage.json` | exit=0，两个核心模块 [OK] | 通过 |
| TC-6 | 回归 | 差异只含注释，无代码语义变化 | 无 | `git diff --numstat` + `git diff -U0` 逐块目视 | 除 `graph.py` 的 3 行 TypedDict 行尾注释外，无任何代码行变化 | 通过 |
| TC-7 | 集成 | 真实链路（`pytest -m integration`） | 需 8000/8089 服务与真实凭据 | `.venv/bin/python -m pytest -q -m integration --no-cov` | —— | **未验证**（见 §4） |
| TC-8 | E2E | 容器编排（`pytest -m e2e`） | 需 `docker compose build` | `.venv/bin/python -m pytest -q -m e2e --no-cov` | —— | **未验证**（见 §4） |
| TC-9 | 性能 | SLA 计时（`pytest -m performance`） | 需真实链路 | `.venv/bin/python -m pytest -q -m performance --no-cov -s` | —— | **未验证**（见 §4） |

## 3. 缺陷复现用例

本次无缺陷修复，不适用。

> 说明：本变更不改任何业务行为，故不存在「红 → 绿」证据需求。反向约束由 TC-3 / TC-6 承担：
> 若注释过程中误改代码，214 条用例的断言会立刻暴露，`git diff` 也会显示非注释行。

## 4. 未验证登记

| 项 | 未验证原因 | 解除条件 | 风险影响 |
| --- | --- | --- | --- |
| TC-7 集成 | 本次未启动 8000/8089 服务，也未连真实 LLM/Tavily | 按 `AGENTS.md §4` 先确认服务重启时间晚于目标提交，再跑 `-m integration` | 低：无行为变化，集成结论与改动前相同 |
| TC-8 E2E | `docker-compose.yml` 引用的 `browser_server.py`/`report_server.py` 不存在，镜像无法按现状构建（AGENTS.md §8-2），且镜像重建耗时 20~25 分钟 | 修复 compose 编排后单独立项验证 | 低：同上 |
| TC-9 性能 | 需要真实链路与计时环境 | 跑 `-m performance` | 低：同上 |

## 5. 覆盖率

- 基线（改动前）：TOTAL 98.31%，`src/client_server.py` 100%/100%，`src/research_server.py` 100%/100%。
- 改动后：TOTAL 98.31%，两个核心模块 100%/100% —— **与基线逐字一致**。
- 结论口径：覆盖率不下降仅作为「未破坏行为」的辅助证据；本次不涉及新增业务分支，故不以覆盖率提升作为验收条件。

## 6. 执行记录

| 时间 | 命令 | 结果 | 输出摘要 |
| --- | --- | --- | --- |
| 2027-01-01 | `.venv/bin/python -m pytest -q`（改动前基线） | 通过 | `214 passed, 18 deselected in 90.58s`；`Total coverage: 98.31%` |
| 2027-01-01 | `.venv/bin/python -m compileall -q src` | 通过 | 无输出 |
| 2027-01-01 | `.venv/bin/python -m ruff check src tests` | 通过 | `All checks passed!` |
| 2027-01-01 | `.venv/bin/python -m pytest -q`（改动后） | 通过 | `214 passed, 18 deselected in 89.88s`；`Total coverage: 98.31%` |
| 2027-01-01 | `.venv/bin/python .github/scripts/coverage_gate.py artifacts/coverage.json` | 通过 | `[OK] src/client_server.py: 行 100.0% (≥95%)，分支 100.0% (≥90%)` / `[OK] src/research_server.py: 行 100.0% (≥90%)，分支 100.0% (≥85%)`；exit=0 |
| 2027-01-01 | 测试函数 docstring 统计（`ast`） | 通过 | 8 个测试文件缺失数全部为 0（改动前共缺 41 个） |
| 2027-01-01 | `git diff --numstat tests/` | 通过 | 4 个测试文件均为 `+N / -0`（只增不删） |

## 7. 已知不通过项

| ID | 状态 | 原因 | 是否本次引入 |
| --- | --- | --- | --- |
| —— | 无 | 214 条默认用例全绿 | —— |
