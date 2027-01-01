# spec — 20270101-test-pyramid

## 1. 变更元信息

| 项 | 值 |
| --- | --- |
| CHANGE-ID | `20270101-test-pyramid` |
| 标题 | 建立 8 层分层测试体系（单元/组件/契约/数据/安全/集成/E2E/性能），一类型一文件 |
| 风险等级 | `P2`（不改运行时行为，但改变质量门禁口径与 CI 阻断强度） |
| 提出人 / 执行人 | 用户 / AI |
| 日期 | 2027-01-01 |
| 关联提交 | 见 tasks.md §拆分记录 |
| 前置变更 | `20270101-src-layout`（源码须先迁入 `src/`） |

## 2. 背景与现状证据

- 【已验证】现有 6 个测试文件平铺 `tests/`：`test_extract_sources.py`(239 行)、`test_sources_extraction.py`(178)、
  `test_research_stream.py`(538)、`test_integration_smoke.py`(116)、`test_container_compose.py`(448)、
  `test_pip_audit_gate.py`(83)，合计 1602 行。
- 【已验证】测试分层只靠 `integration` 一个 marker 区分，其余全部混在默认集合里，无法单独执行某一层。
- 【已验证】基线：`pytest -q` → **62 passed / 11 deselected / 73 collected**（2027-01-01 实测）。
- 【已验证】覆盖率只统计 `client_server.py`：`--cov=client_server --cov-fail-under=95`，其余 5 个业务模块零测试、零统计。
- 【已验证】各模块规模（`coverage report` 实测语句/分支）：

  | 模块 | 语句 | 分支 | 现状 |
  | --- | --- | --- | --- |
  | `client_server.py` | 91 | 20 | 100% |
  | `research_server.py` | 111 | 10 | 0% |
  | `streamlit_app.py` | 131 | 36 | 0% |
  | `read_link.py` | 35 | 10 | 0% |
  | `search_api.py` | 21 | 0 | 0% |
  | `translate_api.py` | 10 | 0 | 0% |
  | `graph.py`（死代码） | 72 | 0 | 豁免 |
  | `use_browser.py`（演示脚本） | 10 | 0 | 待定为豁免 |
  | **计入合计** | **399** | **76** | — |

- 【已验证】7 个业务模块在**假环境变量**下均可离线导入成功（`importlib` 实测 OK），
  `research_server` 导入耗时约 **9s**（docling 依赖重）。
- 【已验证】`streamlit 1.62.0` 自带 `streamlit.testing.v1.AppTest`；`mcp 1.30.0` 的 `FastMCP` 有 `list_tools` 可离线内省工具表。
- 【已验证】`browser_use` 会打点遥测，`ANONYMIZED_TELEMETRY=False` 可关闭（`browser_use/telemetry/service.py:47`）。
- 【已验证】可用测试依赖（`.venv` 已装，无需新增）：pytest 8.3.4、pytest-cov 7.1.0、pytest-asyncio 1.5.0、
  httpx 0.29.0、playwright 1.62.0、Faker 40.37.0、pytest-rerunfailures。

## 3. 目标

1. `tests/` 下按 8 个层次各一个文件：`test_unit.py`、`test_component.py`、`test_contract.py`、`test_data.py`、
   `test_security.py`、`test_integration.py`、`test_e2e.py`、`test_performance.py`；每个文件顶部用模块级
   `pytestmark` 声明本层 marker，`--strict-markers` 下不允许无 marker 的用例进入收集。
2. 既有 73 条用例**零丢失、零弱化**地迁入对应层（迁移映射表见 test-plan.md §3），断言文本不变。
3. 覆盖率统计范围扩到 `--cov=src`，验收口径：**整体行覆盖 ≥80%**；
   核心模块 `client_server.py` 行 ≥95%/分支 ≥90%，`research_server.py` 行 ≥90%/分支 ≥85%。
4. 每个层次可被独立执行：`pytest -m <layer>`；默认集合只跑 单元+组件+契约+数据+安全（离线、无网络、无容器）。
5. 集成 / E2E / 性能三层默认 deselect，需显式 `-m` 执行，且前置不满足时 **fail 而非 skip**。
6. CI 增补覆盖率分层门禁与新的收集数基线，不允许出现"门禁看起来存在、实际是空"。

## 4. 范围

### 4.1 范围内

| 文件 | 改动性质 |
| --- | --- |
| `tests/conftest.py` | 新增：假环境变量、关闭遥测、共享 fixture、冻结时间 |
| `tests/test_{unit,component,contract,data,security,integration,e2e,performance}.py` | 新增 8 个分层文件（内容 = 迁移 + 新增） |
| `tests/test_{extract_sources,sources_extraction,research_stream,integration_smoke,container_compose,pip_audit_gate}.py` | 删除（内容已按映射迁入上表，逐条核对不丢用例） |
| `pytest.ini` | marker 注册、默认组合、`--cov=src`、阈值 |
| `.coveragerc` | omit 增加 `src/use_browser.py`；路径改 `src/*` |
| `.github/scripts/coverage_gate.py` | 新增：按模块阈值校验 `coverage.json` |
| `.github/workflows/pr-gate.yml` | 增补覆盖率分层门禁步骤、收集数基线更新 |
| `AGENTS.md` | §4 测试落位与覆盖率门禁口径改写（独立 docs 提交） |

### 4.2 范围外（本次明确不做）

- 不改任何业务代码逻辑（用户已选择"不重构，测试侧规避"）；若发现必须重构才能测，登记为待确认而不是直接改。
- 不新增任何第三方依赖（只用 `.venv` 已装的 pytest / pytest-cov / httpx / streamlit / Faker）。
- 不为 `graph.py`（死代码）补测试，继续豁免。
- 不为 `browser_use/` 写测试（vendored）。
- 不把需要真实网络的用例放进默认门禁；不在 PR 流水线跑 E2E（镜像重建 20~25 分钟且磁盘压力大）。
- 不改端口、MCP 工具名、分帧协议、环境变量名。
- 不追求"覆盖率数字最大化"；不为凑覆盖率删除/放宽任何已有断言。

## 5. 可观察验收条件

| # | 验收条件（可观察） | 判定方式 | 对应用例 ID |
| --- | --- | --- | --- |
| AC-1 | 8 个分层文件存在，且每层可独立执行 | `ls tests/test_*.py` 计 8；`pytest -m unit/component/contract/data/security` 各自收集数 >0 | TC-B1 |
| AC-2 | 既有 73 条用例零丢失 | `pytest --collect-only -q` 总数 ≥ 迁移前 73 | TC-B2 |
| AC-3 | 默认集合全绿 | `pytest -q` → 0 failed、0 skipped（技术性 skip 也禁止） | TC-B3 |
| AC-4 | 整体行覆盖 ≥80% | `coverage report` TOTAL ≥ 80%；CI `coverage_gate.py` 通过 | TC-B4 |
| AC-5 | 核心模块达标 | `src/client_server.py` 行≥95/分支≥90；`src/research_server.py` 行≥90/分支≥85 | TC-B4 |
| AC-6 | 三层离线之外的用例默认不跑 | `pytest -q` 输出含 deselected，且 `-m integration|e2e|performance` 收集数 >0 | TC-B1 |
| AC-7 | 无断言弱化 | 迁移前后用例名与断言逐条 diff，只有文件位置变化 | TC-B5 |
| AC-8 | 静态检查不被破坏 | `ruff check .`、`mypy` 仍通过（新增测试文件不进入 mypy 白名单） | TC-B6 |

## 6. 非功能约束

- [x] 默认集合纯离线：不发真实网络请求、不读 `.env` 真值、不依赖 MCP 8000 / LLM 端点
- [x] 不新增第三方依赖
- [x] 外部契约不变（HTTP 路径、分帧、MCP 工具名、环境变量名）
- [x] 测试执行时间：默认集合同比不显著变差（`research_server` 导入 9s，需控制在整轮 ≤120s）
- [x] 日志不含密钥：测试捕获的 stdout 断言不含 `OPENAI_API_KEY` 真实值

## 7. 待确认问题

| # | 问题 | 阻塞了什么 | 需谁确认 |
| --- | --- | --- | --- |
| Q-1 | `tests/test_<被测对象>.py` 命名约定是否改为"一层一文件" | AGENTS.md §4 需同步改写 | 用户（需求原文要求"每个测试项对应一个文件"，视为已确认） |
| Q-2 | `read_link` 对 `file://` / 内网地址无协议白名单，存在 SSRF 面 | 安全层只能"记录现状"，改代码属新缺陷立项 | 用户（已在 test-plan §7 登记为未修复风险） |
| Q-3 | E2E（容器）是否纳入 CI | AC-7 / E2E 层执行位置 | 用户（本轮：仅本地，CI 手动触发） |
