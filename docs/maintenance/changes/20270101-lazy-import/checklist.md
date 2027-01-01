# checklist — 20270101-lazy-import

> 每条必须给出结论：`通过` / `失败` / `未验证`（未验证需写原因，不得留空、不得默认通过）。

## 1. 事实与范围

| 检查项 | 结论 | 证据 |
| --- | --- | --- |
| 已读完本次改动的文件及其直接调用方 | 通过 | 读完 `src/research_server.py` 全文；`tests/test_component.py`（C 段全部注入点）、`tests/conftest.py`、`tests/test_unit.py`、`tests/test_performance.py`；`grep` 确认全仓无 `from research_server import Agent` 写法 |
| 结论已按【已验证】/【推测】/【待确认】分级 | 通过 | `spec.md` §2/§7、`perf-report.md` §5/§6 |
| 未改动 `spec.md` §4.2"范围外"中列出的内容 | 通过 | `git status` 仅 4 个文件被改（1 业务 + 3 测试）；`requirements.txt`、CI、容器、`browser_use/`、`graph.py` 均未出现在 diff |
| 未触碰 `requirements.txt` 版本 / CI / 部署配置 / `.env` | 通过 | `git diff --stat` 无这些文件 |
| 未改动 `browser_use/` 内嵌代码 | 通过 | 同上 |
| 未修改 HTTP 路径 / 流式分帧 / MCP 工具名 / 环境变量名 | 通过 | `research_server.py` 的 diff 只涉及导入结构与 3 处调用点；`@mcp.tool(name=...)` 全部未动 |

## 2. 文档完整性

| 文档 | 是否存在 | 结论 |
| --- | --- | --- |
| `spec.md` | 是 | 通过 |
| `design.md` | 是 | 通过（含主/备方案与取舍理由） |
| `tasks.md` | 是 | 通过（全部 `[x]`） |
| `test-plan.md` | 是 | 通过（含红→绿证据、未验证登记、执行记录） |
| `release.md` | 是 | 通过（含部署步骤、健康检查、回滚） |
| `checklist.md` | 是 | 通过（本文件） |
| `perf-report.md` | 是 | 通过（额外产物，用户明确要求"详细性能测试对比报告"） |

## 3. 测试纪律

| 检查项 | 结论 | 证据 |
| --- | --- | --- |
| 改动先有能失败的用例，后有实现 | 通过 | `test-plan.md` §3：C-17 红 8.73 s → 绿 3.11 s；P-06 红 7.38 s → 绿 1.96 s；惰性机制 5 failed → 6 passed |
| 无断言被删除 / 放宽 / 改为迎合实现 | 通过 | 既有 4 个测试文件共 162 条用例**无一条被删改**，只做新增；`git diff` 新增行远多于删除行（246 / 5），删除的 5 行全在 `research_server.py`（2 条顶层 import + 3 处调用点） |
| 无新增 `skip` / `xfail` / 移出收集范围 | 通过 | `grep -c "skip\|xfail"` 无新增；收集数 172 → 180（只增不减） |
| 未以"覆盖率未下降"代替执行结论 | 通过 | 结论以 TC-1~TC-13 的实际执行结果为准，覆盖率仅作辅助 |
| 用例自身缺陷已如实披露 | 通过 | `test-plan.md` §3.1 记录 U-06a 的 `raising=False` 修正，并说明"只改 Arrange、断言未动" |
| 本次执行命令均已记录，未执行项标"未验证" | 通过 | `test-plan.md` §6 执行记录 13 条；§4 未验证 5 项 |

## 4. 验证执行结果

| 命令 | 结果 | 输出摘要 |
| --- | --- | --- |
| `.venv/bin/python -m compileall -q src` | 通过 | 无输出 |
| `.venv/bin/python -m pytest -q` | 通过 | `162 passed, 18 deselected in 30.71s`，TOTAL 96.15% |
| `coverage json` + `.github/scripts/coverage_gate.py` | 通过 | `[OK] client_server 100.0%/100.0%`、`[OK] research_server 100.0%/100.0%` |
| `~/.local/bin/ruff check .` | 通过 | `All checks passed!` |
| `.venv/bin/python -m pytest -q -m performance --no-cov -s -k cold_import` | 通过 | 冷导入 3 次 `[2.0, 2.0, 1.96] s`，最小 1.96 s |
| `.venv/bin/python -m pytest -q -k "not lazy and not getattr and not heavy_dependencies"` | 通过 | `155 passed, 25 deselected in 28.40s`（同口径对比，证明套件耗时未退化） |
| `.venv/bin/python -m pytest -q -m integration --no-cov` | **未验证** | 需真实 MCP(:8000) + 凭据；用户选择仅离线验证 |
| `.venv/bin/python -m pytest -q -m e2e --no-cov` | **未验证** | 需先构建镜像 |
| `python -m mypy` | **未验证** | 本地 `.venv` 无 mypy；白名单仅 `src/client_server.py`，本次未改动该文件 |
| 端到端手工验证（三服务 + `/research`） | **未验证** | 需凭据与环境；已登记 `test-plan.md` §4 |
| 惰性解析真实依赖手动脚本（TC-13） | 通过 | `.Agent` 0.18 s；二次 0.001 ms；`.DocumentConverter` 4.76 s；导入后两者均不在 `sys.modules` |

## 5. 提交

| 检查项 | 结论 | 证据 |
| --- | --- | --- |
| 单提交单一主题，未混装格式化/重构/依赖 | 通过 | 拆为 3 个提交：`test(tests)` / `fix(server)` / `docs(maintenance)` |
| 提交信息含 `[why][how][verify][risk]` 四段 | 通过 | 见 3 条提交信息 |
| `[verify]` 段与实际执行结果一致 | 通过 | 逐字取自 `test-plan.md` §6 |
| `git status` 无 `.env`、临时脚本、`__pycache__`、调试 `print` 残留 | 通过（有 1 项提示） | 无 `.env`、无临时脚本、`__pycache__` 已被 `.gitignore` 覆盖；**但 `artifacts/coverage.json` 为本次门禁命令产物且未被 `.gitignore` 覆盖**，未纳入提交，见 §6-1 |
| 风险等级已按影响面判定并写入 | 通过 | **P1**：改动位于 `research_server` 进程启动路径，影响 8 个 MCP 工具的整体可达性；非按行数判定 |

## 6. 剩余风险与未验证项

| # | 项 | 类型 | 影响 | 后续动作 |
| --- | --- | --- | --- | --- |
| 1 | `artifacts/` 未被 `.gitignore` 覆盖 | 风险 | 每次跑覆盖率门禁都会留下未跟踪文件，易被误提交 | 独立立项加一行 `.gitignore`（`chore` 提交），不与本次混装 |
| 2 | 真实 `/research` 端到端未验证 | 未验证 | 不能排除"惰性导入在真实链路首次调用时报错" | 提供凭据后跑 `pytest -m integration` |
| 3 | 端口 LISTEN 耗时未测 | 未验证 | 只证明模块导入变快，未直接证明端口就绪变快（二者强相关但不等价） | 起服务后 `time` + `lsof` |
| 4 | 容器内冷启动未验证 | 未验证 | 容器无 OS 页缓存，收益可能变化 | 授权后 `docker compose build` 再测 |
| 5 | 测试套件耗时未改善 | 风险（低） | 既有用例 patch 真实属性仍会触发导入；套件维持 ~28.4 s | 若需进一步提速，改注入点为工厂函数（独立立项，`spec.md` §7 Q-2） |
| 6 | 首次 PDF OCR 多付 4.76 s | 风险（低） | 该工具首次调用变慢 | 已在 `release.md` §5 列为观察指标；如不可接受，可改为启动后台预热 |
| 7 | `mypy` 未本地执行 | 未验证 | 新增函数无类型注解 | 依赖 CI 的 `python -m mypy`（白名单不含本文件，预期不阻塞） |
| 8 | 3 条既有技术债仍未修 | 风险（既有） | `read_link` 的 `<meta>` 正文丢失 / 无协议白名单 / `/research` 异常原样透传 | 本次明确列为范围外，继续登记 AGENTS.md §8 |

## 7. 变更文件清单

| 文件 | 变更类型 | 说明 |
| --- | --- | --- |
| `src/research_server.py` | 修改（+63 / −5） | 删除 2 条顶层重依赖 import；新增 `importlib`、`_LAZY_IMPORTS`、`_lazy_attr()`、`__getattr__()`；3 处调用点改为 `_lazy_attr(...)()` |
| `tests/test_component.py` | 修改（+68） | 新增 C-17：子进程断言导入后不含 docling / browser_use；新增 `subprocess`/`sys` 导入 |
| `tests/test_unit.py` | 修改（+88） | 新增 U-06a~U-06f 共 6 条惰性解析单元用例 |
| `tests/test_performance.py` | 修改（+32） | 新增 P-06：冷导入 3 次取最小值 < 5 s |
| `docs/maintenance/changes/20270101-lazy-import/spec.md` | 新增 | 规格 |
| `docs/maintenance/changes/20270101-lazy-import/design.md` | 新增 | 设计（含备选方案取舍） |
| `docs/maintenance/changes/20270101-lazy-import/tasks.md` | 新增 | 任务拆解 |
| `docs/maintenance/changes/20270101-lazy-import/test-plan.md` | 新增 | 测试计划与执行记录 |
| `docs/maintenance/changes/20270101-lazy-import/release.md` | 新增 | 发布与回滚 |
| `docs/maintenance/changes/20270101-lazy-import/checklist.md` | 新增 | 本文件 |
| `docs/maintenance/changes/20270101-lazy-import/perf-report.md` | 新增 | 性能对比报告 |

## 8. 最终结论

- 结论：**有条件通过**
  - 代码质量与离线验证全部通过：162 条默认用例全绿、覆盖率 96.15%、`research_server` 100%/100%、门禁与 lint 通过。
  - 主指标达成：冷导入 **8.57 s → 1.88 s（−78.1%）**，docling / browser_use 在导入后均不在 `sys.modules`。
- 条件或阻塞项：
  1. 发布前须由人确认 `.env` 完整并重启 `research_server`（见 `release.md` §3/§4）。
  2. 真实 `/research` 端到端、端口就绪、容器内冷启动**均未验证**，不得对外声称端到端性能提升。
- 建议后续独立立项的技术债：
  1. `artifacts/` 加入 `.gitignore`（chore）
  2. 测试注入点改为工厂函数，使测试进程不再加载 docling / browser_use（可再省 ~8 s 套件耗时）
  3. `first_lines()` 的 tiktoken 联网问题（本次 `spec.md` 范围外，实测当前离线直接 ConnectTimeout）
  4. `print` → `logging`（26 处，含完整 prompt 泄露风险）
  5. `read_link` 协议白名单与 `<meta>` 正文丢失
