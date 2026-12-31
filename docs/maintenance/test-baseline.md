# test-baseline — 项目测试体系基线

> 只读分析，未修改任何测试代码。
> 代码基线：`ebc3bb6` + 未提交工作区（`M client_server.py`、`?? tests/test_extract_sources.py`、`?? tests/test_research_stream.py`、`?? docs/maintenance/changes/`）。
> 事实分级：【已验证】= 实际执行或读取并附证据；【推测】= 由代码推断未运行；【待确认】= 需人工裁决。

---

## 1. 测试类型分布

【已验证】`.venv/bin/python -m pytest --collect-only -q` → `25 tests collected`。

| 类型 | 数量 | 文件 | 判定依据 |
| --- | --- | --- | --- |
| 单元测试 | **18** | `tests/test_extract_sources.py` | 直接调纯函数 `extract_sources()`，无 IO、无 mock 需求 |
| 契约测试 | **4** | `tests/test_research_stream.py` | 经 HTTP 路由验证响应结构（`report_complete`/`sources`/分界符），下游全 mock |
| 回归/缺陷复现 | **3** | `tests/test_sources_extraction.py` | 锁定 sources 缺陷行为，经路由 |
| 集成测试 | **0** | — | 无真实 MCP、无真实 LLM、无真实检索 |
| E2E 测试 | **0** | — | 端到端只能手工执行（见 §8） |
| 性能测试 | **0** | — | 39 秒基线由手工 `curl` 计时建立，无自动化 |
| 安全测试 | **0** | — | 无依赖扫描、无密钥泄漏检测、无注入类用例 |
| 合计 | **25** | 3 个文件 | — |

【已验证】vendored 目录内另有 3 个测试文件（`browser_use/dom/tests/test_accessibility_playground.py` 等），但**不在 `pytest.ini` 的 `testpaths = tests` 内，未被收集**。

---

## 2. 各模块覆盖情况

| 测试文件 | 覆盖的业务功能 | 关键分支 | 外部依赖 |
| --- | --- | --- | --- |
| `test_extract_sources.py`（18） | sources 抽取与归一化：尾随标点、大小写、尾斜杠、query/fragment、端口、非 http、相邻链接、顺序、幂等 | 空输入 / 非 http / 变体合并 / 100 重复 / 5 种尾字符参数化 | **无**（纯函数） |
| `test_research_stream.py`（4） | `/research` 流式输出契约 | 成功路径、正文 URL 不入 sources、异常分支（`report_complete=false`）、工具输出为空 | mock：`MultiServerMCPClient`、`create_react_agent`、`model` |
| `test_sources_extraction.py`（3） | sources 缺陷复现（尾随标点 / 仅工具输出 / 归一化去重） | 同左 | 同上三点 mock |

**未被任何测试覆盖的业务功能**：报告正文生成质量、`Translator`/`LinkReader`/`search_arxiv`/`web_search`/`search_by_api` 四个以上工具的实际行为、`graph.py`、`streamlit_app.py` 全部交互、异常分类（MCP 不可达 / LLM 401 / LLM 402 / `GraphRecursionError`）。

---

## 3. 框架与隔离方式

| 项 | 现状 | 证据 |
| --- | --- | --- |
| 测试框架 | **pytest 8.3.4** | `pytest.__version__` |
| 断言库 | **内置 `assert`**（无 `pytest-check`、无 `assertpy`） | tests/ 共 40 处 `assert`（17 + 15 + 8） |
| Mock 框架 | **`monkeypatch` fixture**（无 `unittest.mock`、无 `responses`、无 `respx`） | tests/ 仅用 `monkeypatch.setattr` |
| 数据库隔离 | **不适用**——项目无数据库 | 全仓无 ORM/驱动引用 |
| 测试数据清理 | **不需要**：数据为模块级常量；`monkeypatch` 在用例结束自动还原属性 | pytest 语义 |
| 测试配置 | `pytest.ini` 仅 `testpaths = tests`；无 `--cov`、无 `markers` 声明、无 `filterwarnings` | `cat pytest.ini` |

【推测】`@pytest.mark.integration` 虽在 AGENTS.md 中被约定为集成用例标记，但 `pytest.ini` **未声明该 marker**，将来真正使用时会产生 `PytestUnknownMarkWarning`。

---

## 4. 外部依赖与不确定性来源

| 依赖类型 | 是否依赖 | 证据 |
| --- | --- | --- |
| 真实数据库 | **否** | 无 DB 依赖 |
| Redis / 缓存 | **否** | 无引用 |
| MQ / 消息队列 | **否** | 无引用 |
| 第三方接口（Tavily/DeepSeek/arXiv） | **否** | 三个 mock 点 + `grep 'requests\|httpx' tests/` = 0 |
| 网络 | **否** | 同上；`OPENAI_BASE_URL` 被置为 `127.0.0.1:1` 防误发 |
| 固定时间 / 时钟冻结 | **否，但存在潜在非确定性** | 测试内无 `datetime.now`；但 `client_server.py:29` 用 `datetime.now()` 生成 `current_date` 拼进 prompt——测试未断言该值，故当前不影响稳定性 |
| 文件系统 / 环境变量 | 弱依赖：测试在导入前 `os.environ.setdefault` 注入假值 | tests/ 三个文件模块头 |

---

## 5. 质量红旗检查

【已验证】按指标逐项扫描 `tests/`：

| 检查项 | 命中数 | 结论 |
| --- | --- | --- |
| 无断言测试 | **0** | 断言最少的 `test_empty_tool_output_does_not_crash` 仍有 3 处 |
| 只验证"不抛异常" | **0** | 无 `try/except pass` 式用例 |
| 随机数据 | **0** | `grep random` = 0，输入全为常量 |
| `skip` / `xfail` | **0** | 项目自身无用例被跳过 |
| `time.sleep` | **0** | 无等待 |
| 顺序依赖 | **未发现** | 无 session/module 级 fixture、无共享可变全局；`monkeypatch` 逐用例还原 |
| 硬编码 | **存在但合理** | URL、`EXPECTED_SOURCES` 均为固定输入与期望，属确定性设计所需 |
| 重复测试 | **轻度存在** | `test_sources_extraction.py` 的 S-02/S-03 与 `test_research_stream.py` 的 R-01/R-02 覆盖同一行为（正文不入 sources、变体合并），断言角度不同但目标重叠 |
| 不稳定测试 | **未发现** | 无网络、无时间、无随机、无并发；25 次连续结果为 `25 passed` |

**唯一的不稳定隐患**：【推测】`client_server.model` 为模块级单例，多个测试文件各自 patch 它；若将来引入并发执行（`pytest-xdist`）或 session 级 fixture，可能互相干扰。当前串行执行无问题。

---

## 6. 覆盖率报告可信度

| 项 | 现状 |
| --- | --- |
| 是否有覆盖率报告 | **无**。`pytest.ini` 未启用 `--cov`，无 `.coveragerc` |
| 插件是否可用 | 【已验证】`pytest-cov 7.1.0` 已安装 |
| 是否存在忽略文件 | 无覆盖率配置，故无忽略规则；但 `testpaths = tests` 实际把 `browser_use/` 的 3 个测试文件排除在外 |
| 空测试 | **0** |
| 注释掉的测试 | **0** |
| 只覆盖入口的测试 | **不适用**——现有测试深入纯函数与响应体字段，非仅"能返回 200" |

**结论：无覆盖率数据可谈可信与否**。任何"覆盖率未下降"的表述当前都不成立，因为从未生成过基线报告。

---

## 7. CI 中的执行情况

| 项 | 现状 |
| --- | --- |
| CI 平台 | **不存在**（无 `.github/`、`.gitlab-ci.yml`、`Jenkinsfile`、`.pre-commit-config.yaml`） |
| 自动执行的测试 | **0 条**——没有任何流水线会跑测试 |
| 被跳过的测试 | 不以 CI 而论；以收集范围而论，`browser_use/` 内 3 个测试文件永远不会被默认命令执行 |
| 失败是否阻断合并 | **否**——无 CI 即无门禁；合并仅靠人工判断 |

【已验证】`browser_use/agent/message_manager/tests.py:123` 存在 `@pytest.mark.skip('not sure how to fix this')`，但因未被收集，该 skip 实际不生效。

---

## 8. 核心链路保护程度

| 链路 | 自动化保护 | 说明 |
| --- | --- | --- |
| `extract_sources` 归一化 | **强** | 18 条单元用例，含 5 组参数化 |
| `/research` 响应结构与异常分支 | **中** | 4 条契约用例，下游全 mock |
| `/research` 真实检索 → 真实 LLM → 真实报告 | **无** | 只能手工，且从未在修复后回归 |
| MCP 工具服务（`research_server` 8 个工具） | **无** | `get_tools()` 计 8 个的验证是手工脚本 |
| `streamlit_app.py` 交互（生成/来源/下载/多会话） | **无** | 纯手工 |
| 三服务启动与端口健康 | **无** | 手工 `curl` 探活 |
| 性能基线（39 秒） | **无** | 一次性手工计时，未固化为用例 |

---

## 9. 可直接执行的测试命令

```bash
cd /Users/zengzini/agent/agent-mcp-deep-researcher

# 全量单元/契约测试（当前 25 passed，约 0.7 秒）
.venv/bin/python -m pytest -q

# 仅看收集情况，防止"空跑即通过"
.venv/bin/python -m pytest --collect-only -q

# 单文件 / 单用例
.venv/bin/python -m pytest tests/test_extract_sources.py -v
.venv/bin/python -m pytest "tests/test_research_stream.py::test_error_branch_keeps_marker_and_flags_incomplete" -v

# 语法级冒烟（8 个业务脚本）
.venv/bin/python -m compileall -q client_server.py graph.py research_server.py \
  streamlit_app.py search_api.py translate_api.py read_link.py use_browser.py

# 覆盖率（插件已装，但当前无配置、无阈值 —— 属新增能力，需先决策）
.venv/bin/python -m pytest --cov=. --cov-report=term-missing
```

### 本地 / 测试环境 / CI 的差异

| 维度 | 本地（当前） | 测试环境 | CI |
| --- | --- | --- | --- |
| 解释器 | `.venv/bin/python`（3.12.12） | 【推测】容器 Python 3.11（`requirements.txt` 无锁定，与本地不一致） | 不存在 |
| 依赖安装 | 手工 `pip install` | 【待确认】无 `requirements.lock`，无法保证可复现 | 不存在 |
| 执行命令 | 上述 4 条 | 【推测】同左，但解释器路径需改 | 不存在 |
| 是否需要凭据 | **不需要** | 不需要（现有用例全 mock） | 不存在 |
| 覆盖率 | 未启用 | 未启用 | 不存在 |
| 失败影响 | 不阻断 | 无门禁 | **不会阻断合并**（无 CI） |

---

## 10. 结论与待确认

**结论**：测试体系处于"**单点强、整体空**"状态——sources 抽取有 18 条扎实的纯函数用例，`/research` 有 4 条契约用例，合计 25 条全部离线、可稳定复现；但集成、E2E、性能、安全四类为零，CI 与覆盖率门禁完全缺失，核心链路的真实运行只能手工验证。

**待确认**

| # | 问题 |
| --- | --- |
| 1 | 是否引入 CI（哪一平台、哪一阶段、是否阻断合并） |
| 2 | 是否启用 `--cov` 与阈值（插件已装） |
| 3 | 是否为 `pytest.ini` 声明 `integration`/`slow` 等自定义 marker |
| 4 | `browser_use/` 的 3 个测试文件是否要纳入或明确排除（当前是"隐形排除"） |
| 5 | 本文与 `docs/maintenance/<change-id>/` 下历史变更文档、`docs/maintenance/changes/<id>/` 下 `test-context.md` 三者的目录关系是否需进一步统一 |
| 6 | 性能基线（39 秒）是否固化为带时间断言的用例（可能因环境抖动而不稳定） |
