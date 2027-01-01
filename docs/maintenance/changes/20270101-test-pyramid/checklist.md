# checklist — 20270101-test-pyramid

> 每条必须给出结论：`通过` / `失败` / `未验证`（未验证需写原因）。

## 1. 事实与范围

| 检查项 | 结论 | 证据 |
| --- | --- | --- |
| 已读完本次涉及的全部测试文件与被测模块 | 通过 | 6 个旧测试文件 + 7 个业务模块 |
| 结论已按【已验证】/【推测】/【待确认】分级 | 通过 | spec.md §2 |
| 未改任何业务代码逻辑 | 待填 | `git diff --stat` 应只含 tests / 配置 / 文档 |
| 未新增第三方依赖 | 待填 | `requirements-dev.txt` git diff 为空 |
| 未触碰端口 / MCP 工具名 / 分帧协议 / 环境变量名 | 待填 | |
| 未为 `graph.py`（死代码）与 `browser_use/`（vendored）补测试 | 待填 | |

## 2. 文档完整性

| 文档 | 是否存在 | 结论 |
| --- | --- | --- |
| `spec.md` | 是 | 通过 |
| `design.md` | 是 | 通过 |
| `tasks.md` | 是 | 待填（需全部 `[x]`） |
| `test-plan.md`（含 §3 迁移映射、§6 执行记录、§7 未验证） | 是 | 通过 |
| `release.md` | 是 | 通过 |
| `checklist.md` | 是 | 本文件 |

## 3. 测试纪律

| 检查项 | 结论 | 证据 |
| --- | --- | --- |
| 迁移用例断言逐字未改 | 待填 | 抽查 + 收集数守恒 |
| 无删除 / 放宽断言 | 待填 | |
| 无新增 `skip` / `xfail` | 待填 | `grep -rn "pytest.mark.skip\|xfail" tests/` 为空 |
| 未通过降低阈值"变绿"（阈值在用例补齐后才提） | 待填 | 提交顺序证据 |
| 未用 `# pragma: no cover` 掩盖业务分支 | 待填 | `grep -rn "pragma: no cover" src/` 为空 |
| 覆盖率豁免仅落在 `.coveragerc` 且带理由 | 待填 | |

## 4. 验证执行结果

| 命令 | 结果 | 输出摘要 |
| --- | --- | --- |
| `.venv/bin/python -m pytest -q` | 待填 | |
| `pytest -m unit / component / contract / data / security` | 待填 | 各层收集数 |
| `pytest -m performance --no-cov` | 待填 | |
| `pytest --collect-only -q` | 待填 | 总数 ≥73 |
| `python -m coverage json` + `coverage_gate.py` | 待填 | 分模块数值 |
| `pytest -m integration --no-cov` | 待填 / 未验证 | 需真实服务 |
| `pytest -m e2e --no-cov` | 未验证 | 需重建镜像 |
| `ruff check .` / `mypy` | 待填 | |

## 5. 提交

| 检查项 | 结论 | 证据 |
| --- | --- | --- |
| 4 个提交各自单一主题 | 待填 | |
| 提交信息含 `[why][how][verify][risk]` | 待填 | |
| `[verify]` 与实际执行一致 | 待填 | |
| `git status` 无临时文件 / `__pycache__` / `.coverage` 残留 | 待填 | |

## 6. 剩余风险与未验证项

| # | 项 | 类型 | 影响 | 后续动作 |
| --- | --- | --- | --- | --- |
| 1 | E2E 容器层未执行 | 未验证 | 迁移后容器布局仅靠静态断言 | 镜像重建后跑 `-m e2e` |
| 2 | 性能阈值未在 CI 标定 | 未验证 | 慢 runner 上可能误报 | CI 实跑一次后调整上限 |
| 3 | `read_link` 无协议白名单 | 风险（存量） | SSRF 面 | 独立立项修复 |

## 7. 变更文件清单

| 文件 | 变更类型 | 说明 |
| --- | --- | --- |
| `tests/conftest.py` | 新增 | 假环境 + 关闭遥测 + 公共 fixture |
| `tests/test_unit.py` 等 8 个 | 新增 | 一类型一文件 |
| `tests/test_extract_sources.py` 等 6 个 | 删除 | 内容已迁移 |
| `pytest.ini` / `.coveragerc` | 修改 | marker、默认集合、覆盖率口径 |
| `.github/scripts/coverage_gate.py` | 新增 | 分模块覆盖率门禁 |
| `.github/workflows/pr-gate.yml` | 修改 | 门禁步骤与收集数基线 |
| `AGENTS.md` | 修改 | 落位与覆盖率约定 |

## 8. 最终结论

- 结论：待填
- 条件或阻塞项：E2E 与集成扩展项未验证
- 建议后续独立立项：`read_link` 协议白名单；`requirements.txt` 版本锁定
