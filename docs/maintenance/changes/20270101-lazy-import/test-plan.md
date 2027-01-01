# test-plan — 20270101-lazy-import

> 原则：失败即失败。禁止删除断言、放宽断言、`skip`/`xfail`、移出收集范围、改预期值迎合实现。
> 未实际执行的用例必须登记为"未验证"，不得默认通过。

## 1. 环境前置

| 项 | 要求 | 当前状态 |
| --- | --- | --- |
| Python | 必须 `.venv/bin/python`（3.12.12）；系统 `python3` 无项目依赖 | 【已验证】 |
| 依赖 | 已装在 `.venv`；本次**未新增**任何依赖（只用标准库 `importlib`） | 【已验证】 |
| 环境变量 | 由 `tests/conftest.py` 统一注入假值（`OPENAI_API_KEY` 等 7 个） | 【已验证】 |
| 外网 | 默认集合**完全离线**，`test_component.py` 的 C-17 用子进程但同样不联网 | 【已验证】 |
| 测试框架 | pytest（含 pytest-cov），`pytest.ini` 提供 `pythonpath = . src` | 【已验证】 |
| 用户选择 | 本轮只做**离线验证**；集成 / E2E / 容器 / 真实 `/research` 不执行 | 【已验证】用户确认 |

## 2. 用例矩阵

| ID | 类型 | 场景 | 前置 | 命令 | 预期 | 结果 |
| --- | --- | --- | --- | --- | --- | --- |
| TC-1 | 组件 | 导入 `research_server` 不得拉入 docling / browser_use；惰性表恰好两项；存在模块级 `__getattr__` | 无 | `pytest -q tests/test_component.py::test_import_should_not_pull_heavy_dependencies --no-cov` | `docling_loaded=False`、`browser_use_loaded=False` | **通过**（3.11 s） |
| TC-2 | 单元 | `research_server.<登记名>` 属性访问仍返回真实对象 | 无 | `pytest -q tests/test_unit.py -k module_getattr --no-cov` | 返回 `fractions.Fraction` | **通过** |
| TC-3 | 单元 | 未登记属性必须抛 `AttributeError` 且消息含属性名 | 无 | 同上 | `AttributeError` match 属性名 | **通过** |
| TC-4 | 性能 | 冷导入 3 次取最小值 < 5 s | 无 | `pytest -q -m performance --no-cov -s -k cold_import` | 实测 ≤2.5 s | **通过**（1.96 s） |
| TC-5 | 单元 | `_lazy_attr` 命中共缓存分支时不触发任何 import | 无 | `pytest -q tests/test_unit.py -k lazy --no-cov` | 返回同一对象，import 被拦截 | **通过** |
| TC-6 | 单元 | `_lazy_attr` 首次按映射导入并写回模块全局；第二次零导入 | 无 | 同上 | 写回缓存，第二次不再 import | **通过** |
| TC-7 | 单元 | `_lazy_attr` 未登记名抛 `AttributeError` | 无 | 同上 | `AttributeError` | **通过** |
| TC-8 | 单元 | 惰性表内容必须恰好是 `Agent` + `DocumentConverter` | 无 | 同上 | 字典相等 | **通过** |
| TC-9 | 回归 | `web_search` / `browse_url` / PDF OCR 的全部既有行为不变 | 无 | `pytest -q -m component --no-cov` | 全绿 | **通过** |
| TC-10 | 回归 | 默认集合全绿 + 覆盖率 ≥80% + 分模块门禁 | 无 | `pytest -q`；`coverage_gate.py` | 全绿、≥96%、门禁 0 退出 | **通过** |
| TC-11 | 静态 | 语法与字节码编译 | 无 | `.venv/bin/python -m compileall -q src` | 无输出 | **通过** |
| TC-12 | 静态 | Lint（CI 口径 F + E9，`ruff.toml` 生效于 `.`） | 无 | `~/.local/bin/ruff check .` | `All checks passed!` | **通过** |
| TC-13 | 静态 | 惰性解析在**真实重依赖**上的行为（非替身） | 需真实装包 | 见 §6 手动脚本 | `.Agent` 0.18 s、`.DocumentConverter` 4.76 s、二次访问 0.001 ms | **通过**（手动执行） |
| TC-14 | 集成 | 真实 `/research` 端到端 + sources 质量 | 需凭据 + 三服务 | `pytest -q -m integration --no-cov` | — | **未验证** |
| TC-15 | 端到端 | 容器编排 | 需构建镜像 | `pytest -q -m e2e --no-cov` | — | **未验证** |
| TC-16 | 手工 | `lsof -i tcp:8000` 见到 LISTEN 的耗时 | 需起服务 | `sh run_research_server.sh` | — | **未验证** |
| TC-17 | 静态 | mypy 类型检查（白名单 `src/client_server.py`） | 需 mypy | `python -m mypy` | CI 执行 | **未验证**（本地 venv 无 mypy；本次未触碰白名单文件） |

## 3. 缺陷复现用例（红 → 绿）

> 本变更的性质是**性能改造**，不是缺陷修复；但按「先红后绿」纪律，改造前必须先有能失败的保护用例。
> 下列证据为实际执行输出摘录。

| 用例 | 改造前（红）实际输出 | 改造后（绿）实际输出 |
| --- | --- | --- |
| TC-1 `test_import_should_not_pull_heavy_dependencies` | `AssertionError: 导入期就加载了 docling，冷启动会被拖慢约 6 秒 / assert True is False`，`1 failed in 8.73s` | `1 passed in 3.11s` |
| TC-4 `test_research_server_cold_import_should_stay_under_budget` | `AssertionError: 冷导入 7.38s，超出 5s 上限`，`1 failed, 179 deselected in 28.68s` | `[perf] 冷导入 3 次 = [2.0, 2.0, 1.96] s，最小 1.96 s`，`1 passed in 7.11s` |
| TC-5~TC-8（惰性机制 6 条） | `5 failed, 1 passed`；失败形如 `AttributeError: module 'research_server' has no attribute '_LAZY_IMPORTS'`、`Regex pattern did not match ... '_LAZY_PROBE_UNKNOWN'` | `6 passed, 46 deselected in 1.16s` |

### 3.1 红阶段的用例自身缺陷（如实记录）

`test_lazy_attr_should_return_cached_global_without_importing` 的 Arrange 步骤原先写的是
`monkeypatch.setattr(research_server, "_LAZY_PROBE_CACHED", sentinel)`，
在实现 `__getattr__` 之后，`monkeypatch` 默认 `raising=True` 会因"属性不存在"直接报错。

- 修正方式：加 `raising=False`（**只改 Arrange，断言 `is sentinel` 一字未动**）。
- 定性：这是**用例自身的设置缺陷**，不是"为迎合实现而放宽断言"。
- 修正前的红是真实红（`research_server._lazy_attr` 不存在），修正后仍为红，绿发生在实现完成之后。

## 4. 未验证登记

| 项 | 未验证原因 | 解除条件 | 风险影响 |
| --- | --- | --- | --- |
| TC-14 真实 `/research` | 用户本轮选择"仅离线验证"，且需真实 DeepSeek / Tavily 凭据 | 提供凭据 + 起 8000/8089/8501 | 无法排除惰性导入在真实链路首次调用时的异常（如 docling 版本问题） |
| TC-15 容器编排 | 未构建镜像（历史 20~25 min、3.4 GB） | 授权构建 | 容器内 `MCP_HOST=0.0.0.0` 等既有配置与本次改动无交集，但未实测 |
| TC-16 端口就绪耗时 | 未起服务 | 起服务计时 | 只证明了"模块导入"变快，未证明"端口 LISTEN"变快 |
| TC-17 mypy | 本地 `.venv` 无 mypy | 装 mypy 或看 CI | 新增函数无类型注解，可能触发 mypy 提示（该文件不在白名单，预期不阻塞） |
| 真实 `web_search` / PDF OCR 业务耗时 | 离线不可测 | 集成环境 | 只测了"取类"耗时，未测真实 OCR/浏览器执行耗时 |

## 5. 覆盖率

- 基线（改造前实测）：整体行 **96.00%**（399 语句）；`client_server.py` 100/100；`research_server.py` 100/100。
- 改造后（实测）：整体行 **96.15%**（414 语句）；`client_server.py` 100/100；`research_server.py` **100% / 100%**（126 语句 / 14 分支）。
- 新增函数 `_lazy_attr` 与 `__getattr__` 的分支覆盖：
  - `_lazy_attr`：命中缓存（TC-5）、走映射导入（TC-6）、未登记 → 3 条路径全覆盖
  - `__getattr__`：登记名委派（TC-2）、未登记抛错（TC-3）→ 2 条路径全覆盖
- 结论口径：以**用例执行结果**为准，不以"覆盖率未下降"代替。覆盖率仅作辅助证据。

## 6. 执行记录

| 时间 | 命令 | 结果 | 输出摘要 |
| --- | --- | --- | --- |
| 2027-01-01 | `pytest -q`（改造前基线） | 通过 | `155 passed, 17 deselected in 28.27s`，TOTAL 96% |
| 2027-01-01 | `pytest -q tests/test_component.py::test_import_should_not_pull_heavy_dependencies --no-cov` | **失败（预期）** | `assert True is False`，1 failed in 8.73s |
| 2027-01-01 | `pytest -q tests/test_unit.py -k "lazy or module_getattr" --no-cov` | **失败（预期）** | `5 failed, 1 passed` |
| 2027-01-01 | `pytest -q -m performance --no-cov -s -k cold_import` | **失败（预期）** | `冷导入 7.38s`，1 failed |
| 2027-01-01 | `.venv/bin/python -m compileall -q src` | 通过 | `compileall OK` |
| 2027-01-01 | `pytest -q tests/test_component.py::test_import_should_not_pull_heavy_dependencies --no-cov` | 通过 | `1 passed in 3.11s` |
| 2027-01-01 | `pytest -q tests/test_unit.py -k "lazy or module_getattr" --no-cov` | 通过 | `6 passed, 46 deselected in 1.16s` |
| 2027-01-01 | `pytest -q -m performance --no-cov -s -k cold_import` | 通过 | `[perf] 冷导入 3 次 = [2.0, 2.0, 1.96] s，最小 1.96 s` |
| 2027-01-01 | `pytest -q`（改造后全量） | 通过 | `162 passed, 18 deselected in 30.71s`，TOTAL 96.15% |
| 2027-01-01 | `coverage json` + `coverage_gate.py` | 通过 | `[OK] client_server 100/100`、`[OK] research_server 100/100` |
| 2027-01-01 | `~/.local/bin/ruff check .` | 通过 | `All checks passed!` |
| 2027-01-01 | `pytest -q -k "not lazy and not getattr and not heavy_dependencies"` | 通过 | `155 passed, 25 deselected in 28.40s`（同口径对比用） |
| 2027-01-01 | 惰性解析真实依赖手动脚本（TC-13） | 通过 | `.Agent` 0.18 s；二次 0.001 ms；`.DocumentConverter` 4.76 s |

## 7. 已知不通过项

| ID | 状态 | 原因 | 是否本次引入 |
| --- | --- | --- | --- |
| — | 无 | 本次改动未引入失败用例；未验证项已在 §4 单独登记 | — |

> 说明：仓库存在 3 条**既有**技术债（`read_link` 的 `<meta>` 正文丢失、`read_link` 无协议白名单、
> `/research` 异常 `str(e)` 原样透传），已被既有用例锁定为"当前行为"，**本次未触碰、也未放宽**，
> 详见 AGENTS.md §8。它们不属于"已知不通过项"，因为它们对应的用例当前是绿的（锁定现状）。
