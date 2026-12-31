# test-context — 20261231-fix-sources

> 本文是测试上下文基线，供后续设计/执行测试使用。
> 事实分级：【已验证】= 实际读取或执行并附证据；【推测】= 由代码推断但未运行验证；【待确认】= 需业务方或环境负责人裁决。
> 生成时间：2026-12-31；代码基线：`ebc3bb6` + 未提交工作区改动（见 §9）。

---

## 1. 变更类型

| 判定维度 | 结论 | 依据 |
| --- | --- | --- |
| 主类型 | **Bug 修复** | spec.md §2 的 F1–F5；sources 存在重复、尾随标点、正文混入、相邻粘连 |
| 附带类型 | **局部重构** | 内联逻辑抽为纯函数 `extract_sources()`（design.md §2） |
| 数据库变更 | **否** | 【已验证】全仓无 ORM/驱动引用（扫描仅命中 `.venv` 内第三方包） |
| 依赖升级 | **否** | 【已验证】`git diff` 无 `requirements.txt` 变更；本次仅用标准库 `re`、`urllib.parse` |
| 接口兼容 | **是（结构不变、值变化）** | 响应仍为 `{"report_complete", "sources":[{"url"}]}`，仅 `url` 取值被归一化 |
| 性能优化 | **否**（附带收益） | 去重由 O(n²) 全等比较改为 set（design.md §2 步骤 5） |

【推测】风险等级 P1：不改契约，但直接改变用户可见的 sources 内容，且被 `streamlit_app.py` 消费。

---

## 2. 核心业务链路

【已验证】调用链（行号基于当前工作区）：

```
streamlit_app.py:14  API_URL（.env 指向 8089）
  └─ POST /research                    client_server.py:186
       ├─ MultiServerMCPClient → sse://8000          :76
       ├─ create_react_agent(model, tools)            :86
       ├─ agent.ainvoke(..., recursion_limit=10)      :200
       ├─ gathered_information_text 仅取 type=='tool'  :139-140
       ├─ model.astream(报告) → yield 正文片段         :211-213
       ├─ extract_sources(gathered_information_text)   :216   ← 变更点
       └─ yield "\nENDOFTEXTSTREAM\n{meta}"             :218
```

| 项 | 内容 |
| --- | --- |
| 入口 | `POST /research`，入参 `{topic, depth, format}` |
| 调用方 | [streamlit_app.py](../../../../streamlit_app.py)（默认 `localhost:8080`，`.env` 覆盖为 8089） |
| 下游依赖 | MCP 8000 的 8 个工具：Tavily / arxiv / docling / browser_use / LinkReader / Translator |
| 数据变化 | **仅** `sources[].url` 取值与条数；正文、分界符、`report_complete` 均不变 |
| 写操作 | 无（无持久化、无消息投递、无副作用） |

---

## 3. 必须验证的维度

| 维度 | 适用 | 具体项 | 当前覆盖 |
| --- | --- | --- | --- |
| 正常流程 | 是 | 报告完整流式输出 + 分界符 + `report_complete=true` + sources 归一化去重 | R-01 覆盖；真实链路**未覆盖** |
| 异常流程 | 是 | ①MCP 不可达 ②`GraphRecursionError` ③LLM 401/402 ④工具返回空 | R-03、R-04 覆盖 ②④；①③**未覆盖** |
| 边界条件 | 是 | 尾随标点全集、相邻 URL、非 http 协议、端口、大小写、尾斜杠、query/fragment、100 重复、空串 | U-01~U-14 覆盖 |
| 并发 | 是（弱） | `extract_sources` 为纯函数；但 `model` 是模块级单例，多请求共用 | **未覆盖** |
| 幂等 | 是 | 同输入两次调用结果一致且顺序稳定 | U-12 覆盖 |
| 事务 | **不适用** | 无数据库、无事务边界 | — |
| 消息/事件 | **不适用** | 无 MQ；流式为 HTTP chunk | — |
| 数据迁移 | **不适用** | 无 schema、无存量数据 | — |
| 兼容性 | 是 | ①前端仍按 `[{"url"}]` 解析 ②依赖"URL 原样返回"的消费方会看到裁剪/小写后的值 | R-01/R-02 覆盖结构；②**未覆盖** |

---

## 4. 现有测试覆盖

【已验证】`.venv/bin/python -m pytest -q` → **25 passed in 0.72s**；`--collect-only -q` → 25 collected。

| 文件 | 用例数 | 层次 | 运行状态 |
| --- | --- | --- | --- |
| `tests/test_extract_sources.py` | 18（13 函数 + 5 参数化） | 纯函数边界 | 可运行（离线） |
| `tests/test_research_stream.py` | 4 | 路由契约 | 可运行（离线） |
| `tests/test_sources_extraction.py` | 3 | 路由级缺陷复现 | 可运行（离线） |
| 合计 | **25** | — | **全部可运行，无一 skip/xfail** |

**缺失的关键测试**

1. 真实链路集成用例（真实 MCP + 真实 LLM）—— 全部为 0
2. MCP 不可达 / LLM 401/402 的异常分支
3. 并发多请求（`model` 单例共享）
4. `streamlit_app.py` 解析与展示侧
5. 嵌套括号 URL（如 `/wiki/Foo_(bar)`）—— 字符集保留括号，理论安全但无用例
6. `sources` 条数上限（规则未裁决，故未写）

---

## 5. 框架、Mock、数据与环境

| 项 | 状态 | 证据 |
| --- | --- | --- |
| pytest | 【已验证】8.3.4 | `pytest.__version__` |
| pytest-cov | 【已验证】7.1.0（**未启用门禁**） | 同上 |
| httpx | 【已验证】0.29.0（`TestClient` 依赖） | 同上 |
| fastapi | 【已验证】0.165.0 | 同上 |
| Mock 点 | 【已验证】3 个：`MultiServerMCPClient`、`create_react_agent`、`model`（`astream` 假异步生成器） | tests/ 三个文件一致用法 |
| 测试数据库 | **不存在**，也不需要 | 无 DB 依赖 |
| 测试数据 | 模块级常量；无 fixture 工厂 | tests/ |
| 运行环境 | **必须** `.venv/bin/python`；系统 `python3` 缺依赖 | AGENTS.md §0 |
| 凭据依赖 | 单测**零依赖**；`os.environ.setdefault` 注入假值，`base_url` 指向 `127.0.0.1:1` 防误发请求 | tests/ 模块头 |

---

## 6. 命令、CI、覆盖率

【已验证】本地命令：

```bash
.venv/bin/python -m pytest -q                        # 25 passed in 0.72s
.venv/bin/python -m pytest --collect-only -q         # 25 collected
.venv/bin/python -m compileall -q client_server.py   # compileall OK
```

| 项 | 状态 |
| --- | --- |
| CI | 【已验证】**无**：无 `.github/`、`.gitlab-ci.yml`、`Jenkinsfile`、`.pre-commit-config.yaml` |
| CI 阶段 | 不存在（无从谈起构建/测试/发布阶段） |
| 覆盖率门禁 | 【已验证】无 `.coveragerc`，`pytest.ini` 未配置 `--cov`；**无基线、无阈值** |
| 报告产物 | 无（无 CI，也无覆盖率/测试报告产出） |

【待确认】是否允许引入 `--cov` 与阈值——插件已装，不构成新依赖，但会改变"通过"的定义。

---

## 7. 范围与阻断条件

| 级别 | 内容 | 现状 |
| --- | --- | --- |
| **P0** | ①端到端出完整报告（`error`=0、分界符=1、`report_complete=true`）②sources 无尾随标点 ③不含正文专有 URL ④归一化无重复 ⑤相邻 URL 不粘连 | ②③④⑤ 有单测且绿；① **无自动化用例、真实链路未回归** |
| **P1** | ⑥异常分支带分界符且 `report_complete=false` ⑦工具输出为空不崩 ⑧纯函数边界（空串/非 http/端口/幂等） | ⑥⑦⑧ 全部由单测覆盖且绿 |
| **P2** | ⑨并发多请求 ⑩UI 展示侧 ⑪性能（去重复杂度） | 均**无覆盖** |

**回归范围**：`/research` 全链路、`streamlit_app.py` 的 sources 渲染、`20261231-speed-opt` 建立的 39 秒端到端基线（防止退回浏览器通道）。

**发布阻断条件**（建议，【待确认】）

1. 任一 P0 用例失败
2. `pytest -q` 出现红，或 `--collect-only` 收集数低于 25
3. 真实端到端 `error`≠0、分界符缺失、`report_complete`≠true
4. `git log` 中无「红→绿」证据链

---

## 8. 无法确认的问题

| # | 问题 | 当前实现取值 | 影响 |
| --- | --- | --- | --- |
| 1 | 路径大小写是否合并（`/Alpha` vs `/alpha`） | 不合并，仅 scheme/host 小写 | 决定是否加用例与改实现 |
| 2 | `http`/`https`、`www.` 前缀是否合并 | 不合并 | 影响去重口径 |
| 3 | `https://a.com/` → `https://a.com` 是否符合预期 | 是（去尾斜杠） | 影响根路径用例期望 |
| 4 | `ftp://`、`mailto:` 是否纳入 | 不纳入（仅 `https?`） | 存在漏收风险 |
| 5 | 是否设 sources 条数上限 | 未设 | 修复后仍可能有几十条 |
| 6 | 是否引入覆盖率门禁 | 未引入 | 决定"通过"定义 |
| 7 | 端到端 39 秒基线是否作为门禁 | 未纳入 | 决定性能是否阻断发布 |
| 8 | 短链 / 重定向是否归一 | 不归一 | 同一页面经短链仍会重复 |
| 9 | 文档目录规范：本文落在 `docs/maintenance/changes/<id>/`，而历史变更在 `docs/maintenance/<id>/` | 两种并存 | 【待确认】是否统一目录结构 |

---

## 9. 代码基线与工作区状态

| 项 | 值 |
| --- | --- |
| HEAD | `ebc3bb6 docs(agents): 更新测试基线并新增落位与离线约定` |
| 已提交的相关提交 | `b9d142e` test(sources)、`926218a` fix(sources)、`ebc3bb6` docs(agents) |
| 未提交 | `M client_server.py`（相邻 URL 粘连修复）、`?? tests/test_extract_sources.py`、`?? tests/test_research_stream.py`、`?? docs/maintenance/changes/` |

> 注意：本文所述 25 条用例包含**未提交**的两个测试文件。检出 `ebc3bb6` 时实际只有 3 条用例。

---

## 10. 一句话结论

代码层事实清晰、可测性好（纯离线、3 个 Mock 点、25 条用例全绿）；**流程层缺三样**：无 CI 与覆盖门禁、P0 的端到端链路无自动化用例且未回归、§8 的 9 条规则待裁决。测试可立即扩展，但验收标准需先冻结 §8。
