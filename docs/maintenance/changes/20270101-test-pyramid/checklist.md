# checklist — 20270101-test-pyramid

> 每条结论：`通过` / `失败` / `未验证`（未验证需写原因）。

## 1. 事实与范围

| 检查项 | 结论 | 证据 |
| --- | --- | --- |
| 已读完本次涉及的全部测试文件与被测模块 | 通过 | 6 个旧测试文件 + 7 个业务模块 |
| 结论已按【已验证】/【推测】/【待确认】分级 | 通过 | spec.md §2 |
| **未改任何业务代码逻辑** | 通过 | `git status` 中 `src/` 无改动（本变更只动 tests/ 与配置/文档） |
| 未新增第三方依赖 | 通过 | `requirements-dev.txt` diff 为空 |
| 未触碰端口 / MCP 工具名 / 分帧协议 / 环境变量名 | 通过 | 仅在对应用例中做断言 |
| 未为 `graph.py`（死代码）与 `browser_use/`（vendored）补测试 | 通过 | `.coveragerc` omit；无相关用例 |

## 2. 文档完整性

| 文档 | 结论 |
| --- | --- |
| `spec.md` | 通过 |
| `design.md` | 通过 |
| `tasks.md` | 通过（T1-T17 全部 `[x]`，3 处执行偏差已记录） |
| `test-plan.md`（含 §3 迁移映射、§6 执行记录、§6.1 覆盖率实测、§7 未验证、§8 缺陷） | 通过 |
| `release.md` | 通过 |
| `checklist.md` | 本文件 |

## 3. 测试纪律

| 检查项 | 结论 | 证据 |
| --- | --- | --- |
| 迁移用例断言逐字未改 | 通过 | 迁移阶段先复跑到与基线完全一致的 `62 passed / 73 collected`，之后才新增 |
| 无删除 / 放宽断言 | 通过 | 新增用例中两条"现状锁定"用例在 docstring 中显式声明属锁定而非认可（D-07 / S-05） |
| 无新增 `skip` / `xfail` | 通过 | `grep -rn "pytest.mark.skip\|xfail" tests/` 无命中 |
| 未通过降低阈值"变绿" | 通过 | 阈值在用例补齐后才从 95% 提到"整体 80% + 核心模块分模块阈值"；核心模块实际 100% |
| 未用 `# pragma: no cover` 掩盖业务分支 | 通过 | `grep -rn "pragma: no cover" src/` 无命中；`.coveragerc` 只保留文件级豁免并附理由 |
| 覆盖率豁免仅落在 `.coveragerc` 且带理由 | 通过 | `browser_use/`、`src/graph.py`、`src/use_browser.py`、`tests/`、`.venv/` |

## 4. 验证执行结果

| 命令 | 结果 | 输出摘要 |
| --- | --- | --- |
| `.venv/bin/python -m pytest -q` | 通过 | `155 passed, 17 deselected in 29.15s`；`TOTAL 96%`；`Required coverage of 80% reached` |
| `pytest -m unit --no-cov` | 通过 | 46 passed |
| `pytest -m component --no-cov` | 通过 | 39 passed |
| `pytest -m contract --no-cov` | 通过 | 16 passed |
| `pytest -m data --no-cov` | 通过 | 37 passed |
| `pytest -m security --no-cov` | 通过 | 17 passed |
| `pytest -m performance --no-cov -s` | 通过 | 6 passed；首字节 2.5ms，1000 分块 missing=0 |
| `pytest --collect-only -q` | 通过 | `155/172 tests collected` |
| `coverage json` + `coverage_gate.py` | 通过 | core 两模块 100%/100%，exit 0 |
| `compileall -q src` / `ruff check .` / `mypy` | 通过 | 无输出 / All checks passed / Success |
| `pytest -m integration --no-cov` | 未验证 | 需真实服务与凭据（本轮未启动） |
| `pytest -m e2e --no-cov` | 未验证 | 需重建 3 个镜像 |

## 5. 提交

| 检查项 | 结论 |
| --- | --- |
| 3 个提交各自单一主题（测试体系 / 门禁配置 / 文档） | 通过 |
| 提交信息含 `[why][how][verify][risk]` | 通过 |
| `[verify]` 与实际执行一致 | 通过（数据取自 test-plan §6） |
| `git status` 无临时文件 / `__pycache__` / `.coverage` 残留 | 通过（临时验证脚本在 `/tmp`） |

## 6. 剩余风险与未验证项

| # | 项 | 类型 | 影响 | 后续动作 |
| --- | --- | --- | --- | --- |
| 1 | E2E 容器层 9 条未执行 | 未验证 | 迁移后容器布局仅靠静态断言 | 镜像重建后跑 `-m e2e` |
| 2 | 集成层 2 条未执行 | 未验证 | 真实链路回归依赖人工 | 启动三服务后跑 `-m integration` |
| 3 | 性能阈值未在 CI 标定 | 未验证 | 余量约 80 倍，误报风险低 | CI 实跑后确认 |
| 4 | `read_link` 两处缺陷（丢正文 / 无协议白名单） | 风险（存量） | 取页工具质量与安全面 | 独立立项修复，先改用例为红 |
| 5 | 错误信息未脱敏 | 风险（存量） | 上游报错可能透出敏感片段 | 同上 |

## 7. 变更文件清单

| 文件 | 变更类型 | 说明 |
| --- | --- | --- |
| `tests/conftest.py` | 新增 | 假环境 + 关遥测 + 公共 fixture + 网络护栏 |
| `tests/_fakes.py` | 新增 | 分层共用替身与 POST 助手 |
| `tests/test_unit.py` | 改名+扩充 | 由 `test_extract_sources.py` 改名，46 条 |
| `tests/test_component.py` | 新增 | 39 条（含 research_server 8 工具、streamlit AppTest） |
| `tests/test_contract.py` | 新增 | 16 条 |
| `tests/test_data.py` | 改名+扩充 | 由 `test_sources_extraction.py` 改名，37 条 |
| `tests/test_security.py` | 改名+扩充 | 由 `test_pip_audit_gate.py` 改名，17 条 |
| `tests/test_integration.py` | 改名 | 由 `test_integration_smoke.py`，2 条 |
| `tests/test_e2e.py` | 改名+marker | 由 `test_container_compose.py`，9 条 |
| `tests/test_performance.py` | 新增 | 6 条 |
| `tests/test_research_stream.py` | 删除 | 26 条已拆分迁入 unit/component/contract |
| `pytest.ini` | 修改 | 8 个 marker、默认组合、`--cov=src --cov-fail-under=80` |
| `.coveragerc` | 修改 | 豁免 `src/use_browser.py`，补充豁免理由 |
| `.github/scripts/coverage_gate.py` | 新增 | 分模块行/分支阈值校验 |
| `.github/workflows/pr-gate.yml` | 修改 | 覆盖率分层门禁步骤 + 收集数基线 172 |
| `AGENTS.md` | 修改 | §0 测试事实、§4 分层落位与覆盖率口径、§8 新增 3 条缺陷 |

## 8. 最终结论

- 结论：**通过（有条件）**——离线 5 层全绿且覆盖率显著高于目标；集成/E2E 两层未执行。
- 条件：E2E 需在镜像重建后补跑；集成需在服务启动后补跑。
- 建议后续独立立项：`read_link` 缺陷修复（丢正文 + 协议白名单）、错误信息脱敏、`requirements.txt` 版本锁定。
