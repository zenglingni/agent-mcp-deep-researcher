# test-plan — 20261231-fix-sources

> 依据：`test-context.md`、`spec.md`、`design.md`、`tasks.md`、`docs/maintenance/test-baseline.md`
> 代码基线：`ebc3bb6` + 未提交工作区
> 【待确认】标记项需人工裁决后才能转为验收标准

---

## 1. 目标、范围、非范围、风险与阻断条件

### 1.1 测试目标

1. 证明 `extract_sources()` 在已确认的三条业务规则下行为正确（仅工具输出、归一化、无 title）
2. 证明 `/research` 的响应契约未被破坏（结构、分界符、`report_complete`）
3. 证明缺陷 D1–D5 均被用例锁定，且回滚可见
4. 建立首次可复现的回归基线（当前仅 25 条，全离线）

### 1.2 范围

| 在范围内 | 说明 |
| --- | --- |
| `extract_sources()` 全部分支 | 尾随标点、相邻粘连、大小写、尾斜杠、query/fragment、端口、非 http、幂等 |
| `/research` 路由契约 | 成功路径、异常分支、空工具输出、分界符 |
| `/research` 真实链路 | 真实 MCP 8000 + 真实 DeepSeek + Tavily（需测试环境） |
| `streamlit_app.py` sources 展示 | 手工 E2E |
| 性能基线 | 端到端耗时不得回退到浏览器通道水平 |
| 安全 | prompt/Key/results 的日志泄露检查 |
| 回归 | 8 个 MCP 工具、语法冒烟、端口健康、AGENTS.md 命令有效性 |

### 1.3 非范围

1. `browser_use/` vendored 代码的单元测试（无版本、无授权改动）
2. `graph.py`（`/research` 未使用该图）
3. 数据迁移 / 事务 / MQ —— 项目无数据库、无 MQ（详见 §10 不适用声明）
4. 未裁决的归一化规则：路径大小写、`http`/`https`、`www.` 前缀、短链（见 §9）

### 1.4 风险

| # | 风险 | 等级 | 影响 |
| --- | --- | --- | --- |
| R1 | 真实链路无自动化，修复后从未回归 | **高** | 单测绿 ≠ 线上正确 |
| R2 | 无 CI，测试失败不阻断合并 | **高** | 回归可被静默引入 |
| R3 | `requirements.txt` 无版本锁定，环境不可复现 | 中 | 本地绿、容器红 |
| R4 | 归一化口径未冻结（大小写/协议） | 中 | 用例可能"假绿"或"永红" |
| R5 | Tavily/DeepSeek 额度耗尽 | 中 | 集成用例失败原因难归因 |
| R6 | 8089/8501 端口常被历史进程占用 | 低 | 端到端偶发失败 |

### 1.5 发布阻断条件（任一触发即阻断）

| # | 条件 | 判定方式 |
| --- | --- | --- |
| B1 | P0 用例任一失败 | `pytest -m p0`（需先声明 marker） |
| B2 | `pytest -q` 出现红，或收集数 < 25 | `pytest --collect-only -q` |
| B3 | 真实端到端 `error`≠0 / 分界符≠1 / `report_complete`≠true | 手工或脚本校验 |
| B4 | sources 中存在尾随标点、正文专有 URL、重复项 | 端到端产物校验 |
| B5 | 端到端耗时 > 300 秒（性能回退） | `curl` 计时 |
| B6 | 提交历史中无「红→绿」证据 | 人工核查 |

---

## 2. 测试分层与用例

列含义：**ID / 标题 / 优先级 / 层级 / 前置 / 数据 / 步骤 / 预期 / 断言 / 清理 / 自动化**
（「自动化」列：✅已实现 ｜ 🟡可自动化未实现 ｜ ❌仅手工）

### 2.1 L1 单元测试（纯函数，离线）

| ID | 标题 | 优先级 | 层级 | 前置 | 数据 | 步骤 | 预期 | 断言 | 清理 | 自动化 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| U-01 | 空串/空白/None | P1 | 单元 | 已导入 `extract_sources` | `""`、`"  \n\t "`、`None` | 调用函数 | 返回 `[]` | `== []` | 无 | ✅ |
| U-02 | 无 URL 文本 | P2 | 单元 | 同上 | 纯中文文本 | 调用 | `[]` | `== []` | 无 | ✅ |
| U-03 | 非 http(s) 协议 | P1 | 单元 | 同上 | `ftp://`、`mailto:`、`file://` | 调用 | 全忽略 | `== []` | 无 | ✅ |
| U-04 | 4 种尾随标点 | **P0** | 单元 | 同上 | `",`、`)。`、`；`、`」` | 调用 | 4 条干净 URL | 断言列表相等 | 无 | ✅ |
| U-05 | scheme/host 小写、路径保留 | **P0** | 单元 | 同上 | `HTTPS://Example.COM/Path/To/Page` | 调用 | `https://example.com/Path/To/Page` | 精确相等 | 无 | ✅ |
| U-06 | 尾斜杠+query+fragment 剥离 | **P0** | 单元 | 同上 | `https://a.com/docs/?utm=1#s` | 调用 | `https://a.com/docs` | 精确相等 | 无 | ✅ |
| U-07 | 根路径去尾斜杠 | P1 | 单元 | 同上 | `https://a.com/` | 调用 | `https://a.com` | 精确相等 | 无 | ✅ |
| U-08 | 端口保留 | P1 | 单元 | 同上 | `http://127.0.0.1:8089/x` | 调用 | 原样（含端口） | 精确相等 | 无 | ✅ |
| U-09 | 5 变体合并为 1 | **P0** | 单元 | 同上 | 大小写/尾斜杠/参数/锚点/引号 5 变体 | 调用 | 1 条 | `len == 1` | 无 | ✅ |
| U-10 | 顺序=首次出现 | P2 | 单元 | 同上 | b、a、b | 调用 | `[b, a]` | 列表顺序 | 无 | ✅ |
| U-11 | 100 次重复合并 | P1 | 单元 | 同上 | 同 URL ×100 | 调用 | 1 条 | `len == 1` | 无 | ✅ |
| U-12 | 幂等 | **P0** | 单元 | 同上 | 混合变体文本 | 调用两次 | 结果一致 | 两次结果相等 | 无 | ✅ |
| U-13 | 输出仅 URL 字段 | P1 | 单元 | 同上 | 单 URL | 调用 | `{url}` | `set(keys) == {url}` | 无 | ✅ |
| U-14 | 参数化 5 种尾字符 | **P0** | 单元 | 同上 | `.` `,` `)` `。` `]}}` | 调用 | 全裁净 | 参数化断言 | 无 | ✅ |
| U-15 | 相邻 URL 不粘连 | **P0** | 单元 | 同上 | `"a",(b)。c；d」` | 调用 | 拆为 4 条 | 列表相等 | 无 | ✅ |
| U-16 | 嵌套括号 URL 保留 | P2 | 单元 | 同上 | `/wiki/Foo_(bar)` | 调用 | 保留括号 | 精确相等 | 无 | 🟡 |
| U-17 | 含百分号编码 URL | P2 | 单元 | 同上 | `/a%20b?x=%E4%B8%AD` | 调用 | 保留编码 | 精确相等 | 无 | 🟡 |
| U-18 | Unicode 域名 | P2 | 单元 | 同上 | `https://例子.测试/路径` | 调用 | 保留原样 | 精确相等 | 无 | 🟡 |
| U-19 | 超长 URL（>2000 字符） | P2 | 单元 | 同上 | 2000 字符路径 | 调用 | 不崩溃、完整保留 | `len > 2000` | 无 | 🟡 |

### 2.2 L2 组件测试（`client_server` + mocked 下游）

| ID | 标题 | 优先级 | 层级 | 前置 | 数据 | 步骤 | 预期 | 断言 | 清理 | 自动化 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| R-01 | 成功路径契约 | **P0** | 组件 | mock 三点 | 2 条变体 URL 的工具输出 | POST `/research` | 报告完整、sources 归一 1 条 | `report_complete`、`sources`、正文含标题 | monkeypatch 自动还原 | ✅ |
| R-02 | 正文 URL 不计入 | **P0** | 组件 | 同上 | 工具输出 1 条，正文另有 URL | POST | sources 仅工具输出 | 列表相等 | 同上 | ✅ |
| R-03 | 异常分支 | **P0** | 组件 | agent 抛错 | `RuntimeError("boom")` | POST | 分界符存在、`report_complete=false`、error 含 boom、sources 空 | 4 项断言 | 同上 | ✅ |
| R-04 | 工具输出为空 | P1 | 组件 | agent 返回空消息 | `[]` | POST | 不崩、sources 空、正文正常 | 3 项断言 | 同上 | ✅ |
| R-05 | 多工具消息合并 | P1 | 组件 | 2 条 tool 消息 | 各 1 个不同 URL | POST | sources 2 条 | `len == 2` | 同上 | 🟡 |
| R-06 | 非 tool 消息被忽略 | P1 | 组件 | 含 `human`/`ai` 类型消息 | 消息内含 URL | POST | 该 URL 不入 sources | 不含该 URL | 同上 | 🟡 |
| R-07 | content 为列表块 | P1 | 组件 | tool 消息 content=`[{"type":"text","text":...}]` | 1 URL | POST | 不抛异常、URL 正常抽取 | 断言通过 | 同上 | 🟡 |
| R-08 | 长报告 + 多来源 | P2 | 组件 | 正文 50KB、20 URL | 组合数据 | POST | 全量返回、无截断 | 字节数、`len(sources)` | 同上 | 🟡 |

### 2.3 L3 契约测试（协议与结构）

| ID | 标题 | 优先级 | 层级 | 前置 | 数据 | 步骤 | 预期 | 断言 | 清理 | 自动化 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| CTR-01 | 分界符唯一且存在 | **P0** | 契约 | 任意请求 | 正常/异常各一次 | 解析响应 | 恰好 1 个 `ENDOFTEXTSTREAM` | `count == 1` | 无 | ✅（R-01/R-03 覆盖） |
| CTR-02 | 尾部 JSON 可解析 | **P0** | 契约 | 同上 | 同上 | `json.loads` 最后一行 | 解析成功 | 无异常 | 无 | ✅ |
| CTR-03 | 成功结构字段 | **P0** | 契约 | 成功响应 | — | 检查 keys | `report_complete`+`sources`，无 `error` | 字段集相等 | 无 | ✅ |
| CTR-04 | 异常结构字段 | **P0** | 契约 | 异常响应 | — | 同上 | `report_complete=false`+`error`+`sources=[]` | 字段与取值 | 无 | ✅ |
| CTR-05 | sources 元素 schema | P1 | 契约 | 成功响应 | 多来源 | 检查每个元素 | 仅 `url` 字段且为 str | 类型与字段 | 无 | ✅（U-13 覆盖函数层） |
| CTR-06 | 首字节心跳 | P1 | 契约 | 真实服务 | 真实请求 | `curl` 计时首字节 | <2 秒收到 `\n` | 时间阈值 | 无 | 🟡 |
| CTR-07 | 旧客户端兼容 | P1 | 契约 | streamlit 解析逻辑 | 归一化后 URL | 用旧解析代码跑一遍 | 不抛异常、能取到 sources | 无异常 + 条目数 | 无 | 🟡 |

### 2.4 L4 集成测试（真实链路，需测试环境）

| ID | 标题 | 优先级 | 层级 | 前置 | 数据 | 步骤 | 预期 | 断言 | 清理 | 自动化 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| INT-01 | 三服务健康 | **P0** | 集成 | 8000/8089/8501 已启动 | 无 | 4 个探活请求 | `200/200/200/ok` | HTTP 码与 body | 停服务 | 🟡 |
| INT-02 | MCP 工具集不变 | **P0** | 集成 | 8000 可用 | 无 | `get_tools()` | 8 个且名称一致 | 集合相等 | 无 | ✅（集成冒烟） |
| INT-03 | Tavily 检索可用 | **P0** | 集成 | 有效 `TAVILY_API_KEY` | 固定 query | 调 `search_by_api` | 200、<10s | 字节数、耗时 | 无 | 🟡 |
| INT-04 | 真实 `/research` 出报告 | **P0** | 集成 | 三服务 + 额度 | 固定 topic | POST 并解析 | `error`=0、分界符=1、`report_complete=true`、正文>3000 | 6 项指标 | 无 | ✅（集成冒烟，最小面） |
| INT-05 | 真实 sources 质量 | **P0** | 集成 | INT-04 产物 | 同上 | 统计 sources | 无标点、无重复、无正文专有 URL、条数 ≈ 真实来源 | 4 项 | 无 | 🟡 |
| INT-06 | 真实链路性能 | **P0** | 集成 | 同上 | 同上 | `date +%s` 计时 | <300s（基线 39s） | 耗时阈值 | 无 | 🟡 |
| INT-07 | MCP 不可达降级 | P1 | 集成 | 8000 停止 | 同上 | POST | 异常分支、`report_complete=false` | 结构断言 | 恢复 8000 | 🟡 |
| INT-08 | LLM 402/401 | P1 | 集成 | 非法 key 或空额度 | 修改客户端 env | POST | `error` 含状态码 | 错误码断言 | 还原 env | 🟡 |
| INT-09 | 并行两请求 | P1 | 集成 | 三服务 | 两个不同 topic | 并发 POST | 两份报告互不串扰（sources 不交叉） | 各自 sources 集合 | 无 | 🟡 |

### 2.5 L5 E2E（含 UI，手工）

| ID | 标题 | 优先级 | 层级 | 前置 | 数据 | 步骤 | 预期 | 断言 | 清理 | 自动化 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| E2E-01 | UI 生成报告 | **P0** | E2E | 三服务启动 | 固定 topic、depth=medium | 打开 8501 → New Report → 填 topic → Generate | 报告流式出现、无红色 error | 目视 + 截图 | 无 | ❌ |
| E2E-02 | UI 来源列表 | **P0** | E2E | E2E-01 完成 | 同上产物 | 切到 Sources 页签 | 列表非空、链接可点、无重复、无 `",` 结尾 | 目视 + 计数 | 无 | ❌ |
| E2E-03 | UI 下载报告 | P1 | E2E | E2E-01 完成 | — | 点 Download Report | `.md` 文件内容与页面一致 | diff 或目视 | 删除下载文件 | ❌ |
| E2E-04 | UI 多会话切换 | P2 | E2E | 已生成 2 份 | 2 个 topic | 侧边栏切换 | 各自内容与 sources 正确 | 目视 | 无 | ❌ |
| E2E-05 | UI 服务端错误透出 | P1 | E2E | 8000 停止 | 任意 topic | Generate | 页面显示 `服务端返回错误：...` 而非 `Empty response` | 文本匹配 | 恢复 8000 | ❌ |

### 2.6 L6 数据一致性（无 DB，指集合一致性与幂等）

| ID | 标题 | 优先级 | 层级 | 前置 | 数据 | 步骤 | 预期 | 断言 | 清理 | 自动化 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| DCN-01 | sources ⊆ 工具输出 URL 集 | **P0** | 数据一致性 | INT-04 产物 | 原始工具输出 | 归一化两边后做集合包含 | sources 是子集 | `sources ⊆ normalized(tool)` | 无 | 🟡 |
| DCN-02 | 同输入两次 sources 相同 | **P0** | 数据一致性 | 组件层 | 固定 mock 数据 | 连续 POST 两次 | sources 完全一致 | 列表相等 | 无 | ✅（U-12/R-01 间接） |
| DCN-03 | 归一化幂等（不二次变化） | P1 | 数据一致性 | 单元层 | 已归一 URL 再入函数 | 传入自身输出 | 不再变化 | 相等 | 无 | ✅（U-12） |
| DCN-04 | sources 与正文引用一致率 | P2 | 数据一致性 | INT-04 产物 | 正文引用 URL | 统计正文 URL 在 sources 中的占比 | 【待确认】阈值 | 比例 | 无 | 🟡 |

### 2.7 L7 性能

| ID | 标题 | 优先级 | 层级 | 前置 | 数据 | 步骤 | 预期 | 断言 | 清理 | 自动化 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| PERF-01 | 端到端耗时 | **P0** | 性能 | 三服务 + 额度 | `depth=shallow` | 计时 POST | <300s，参考基线 39s | 阈值 | 无 | 🟡（手工计时） |
| PERF-02 | 检索通道正确 | **P0** | 性能 | 同上 | 同上 | 观察日志/耗时 | 走 Tavily（秒级），不得回退浏览器（约 270s） | 耗时 <60s 判为走 Tavily | 无 | 🟡 |
| PERF-03 | `extract_sources` 大输入 | P2 | 性能 | 单元层 | 5000 条 URL 文本 | 计时 100 次调用 | 单次 <50ms | 耗时 | 无 | 🟡 |

### 2.8 L8 安全

| ID | 标题 | 优先级 | 层级 | 前置 | 数据 | 步骤 | 预期 | 断言 | 清理 | 自动化 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| SEC-01 | 日志不含 API Key | **P0** | 安全 | 真实运行 | 真实 key | 启动三服务并抓 stdout | 日志无 `sk-` / `tvly-` 明文 | 正则匹配为 0 | 无 | 🟡 |
| SEC-02 | 日志不含完整 prompt | P1 | 安全 | 同上 | 同上 | 同上 | `print(research_prompt...)` 属已知技术债，需登记而非阻断 | 计数并记录 | 无 | 🟡 |
| SEC-03 | URL 注入不生效 | P1 | 安全 | 单元层 | `https://a.com/<script>`、含 `\n` 的伪装 URL | 调用 `extract_sources` | 不产生可执行内容、不越界拼接 | 输出仅为 URL 字符串 | 无 | 🟡 |
| SEC-04 | `.env` 未入库 | **P0** | 安全 | 仓库 | — | `git check-ignore -v .env` | 命中 `.gitignore` | 退出码 0 | 无 | ✅（可脚本化） |

### 2.9 L9 回归

| ID | 标题 | 优先级 | 层级 | 前置 | 数据 | 步骤 | 预期 | 断言 | 清理 | 自动化 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| REG-01 | 语法冒烟（8 脚本） | **P0** | 回归 | — | — | `compileall` | exit 0 | 退出码 | 无 | ✅ |
| REG-02 | 全量单测 | **P0** | 回归 | — | — | `pytest -q` | 25 passed（新增后应增长） | 计数与失败数 | 无 | ✅ |
| REG-03 | 收集数不下降 | **P0** | 回归 | — | — | `--collect-only` | ≥ 基线值 | 计数比较 | 无 | 🟡 |
| REG-04 | 8 工具仍可发现 | P1 | 回归 | 8000 可用 | — | `get_tools()` | 8 个 | 集合相等 | 无 | 🟡 |
| REG-05 | 分帧协议未变 | **P0** | 回归 | 组件层 | — | 检查响应 | 含 `ENDOFTEXTSTREAM` | 计数=1 | 无 | ✅（CTR-01） |
| REG-06 | 端口规划未变 | P1 | 回归 | — | — | 检查代码默认端口 | 8000/8089/8501 与文档一致 | 文本比对 | 无 | 🟡 |

---

## 3. 手工验证场景（不可自动化部分）

| 场景 | 手工步骤 | 测试数据 | 验收证据 |
| --- | --- | --- | --- |
| E2E-01/02/03/04 | 见 §2.5 步骤列 | topic：`Anthropic 与 OpenAI 与 Google 的 AI 竞争分析`，depth=`medium`，format=`markdown` | ①页面截图 ②Sources 页签条数 ③下载文件内容 diff |
| E2E-05 错误透出 | 停 8000 → 页面点 Generate | 任意 topic | 截图含 `服务端返回错误：` 文案 |
| INT-04/05 真实质量 | 起三服务 → POST → 解析尾部 JSON | `depth=shallow` | 终端输出 6 项指标 + sources 列表前 10 条 |
| 回滚验证 | `git revert` fix 提交 → 重启 → 重跑 U-04/U-15 | 同单测数据 | 用例重新变红，证明测试有效 |
| SEC-02 日志泄露评估 | 抓启动 + 一次请求的 stdout | 真实 key | 统计 `print` 泄露行数与内容类别 |

---

## 4. 测试环境、Mock 策略、隔离与执行顺序

### 4.1 环境

| 环境 | 用途 | 解释器 | 依赖安装 | 凭据 |
| --- | --- | --- | --- | --- |
| 本地 | L1/L2/L3/L9 全量 + 手工 E2E | `.venv/bin/python` 3.12.12 | 已完成 | 不需要（单测全 mock） |
| 测试环境 | L4 集成 + L7 性能 | 【待确认】容器 Python 3.11（`requirements.txt` 无锁定） | 【待确认】需补 lock 文件 | 需要 DeepSeek + Tavily |
| CI | 【不存在】 | — | — | — |

### 4.2 Mock 策略（已实现，三点）

| 依赖 | 替换点 | 替身行为 |
| --- | --- | --- |
| MCP 客户端 | `client_server.MultiServerMCPClient` | `get_tools()` 返回 `[]` |
| Agent | `client_server.create_react_agent` | `ainvoke` 返回固定 `{"messages": [...]}` |
| LLM | `client_server.model` | `astream` 返回假异步生成器，吐出常量片段 |

原则：**不得**在单测中连接 8000、不得调真实 LLM、不得读真实凭据。

### 4.3 隔离与清理

| 项 | 方案 |
| --- | --- |
| 数据库隔离 | 不适用（无 DB） |
| 数据清理 | 不需要：输入为常量，`monkeypatch` 用例结束自动还原 |
| 环境变量 | 模块头 `os.environ.setdefault` 注入假值；`OPENAI_BASE_URL=http://127.0.0.1:1/v1` 防误发 |
| 文件产物 | 端到端写到 `/tmp/`，不进仓库 |

### 4.4 顺序与并行

- **顺序**：无跨用例状态，可任意顺序执行；`pytest-randomly` 可安全启用
- **并行注意**：【推测】`client_server.model` 是模块级单例，多个测试文件各自 patch 它——若启用 `pytest-xdist` 需按文件分组，避免同文件内并发
- **集成用例**：必须串行，且独占 8000/8089/8501；执行前先确认端口空闲

---

## 5. 回归范围与 CI

### 5.1 回归范围

| 优先级 | 内容 |
| --- | --- |
| 必跑 | REG-01/02/05 + U-04/U-05/U-06/U-09/U-12/U-14/U-15 + R-01/R-02/R-03 |
| 视情况 | INT-01~06（每次改动 `extract_sources` 或 `/research` 必跑） |
| 发布前 | 全部 P0 + E2E-01/02 + INT-05/06 |

### 5.2 CI 命令（当前无 CI，以下为建议）

```bash
# 阶段 1：静态
.venv/bin/python -m compileall -q client_server.py graph.py research_server.py \
  streamlit_app.py search_api.py translate_api.py read_link.py use_browser.py

# 阶段 2：收集数校验（低于基线即失败）
.venv/bin/python -m pytest --collect-only -q | tail -1

# 阶段 3：单测 + 覆盖率（门禁参数已在 pytest.ini addopts 中；再追加 --cov 会重复统计并拉低总覆盖率）
.venv/bin/python -m pytest -q

# 阶段 4：集成（仅测试环境，需凭据；当前 0 条用例 → 实测 43 deselected、exit=5，非"通过"）
.venv/bin/python -m pytest -q -m integration --no-cov
```

### 5.3 覆盖率要求（2026-12-31 已落地）

| 项 | 当前 | 说明 |
| --- | --- | --- |
| 是否启用 | **已启用**（`pytest.ini` addopts） | `--cov=client_server --cov-branch --cov-fail-under=95` |
| 实测 | 语句 100%（91/91）、分支 100%（20/20，0 partial） | 与 `pytest -q` 同一次执行的产物 |
| 阈值 | 语句 ≥95%、分支 ≥90%；新增函数要求 100%/100% | 低于阈值 `pytest` 直接失败 |
| 忽略 | `.coveragerc`：`browser_use/*`、`graph.py`（死代码）、`tests/*`、`.venv/*` | 新增豁免必须登记理由 |
| 统计范围限制 | **仅 `client_server.py`** | 新增业务文件不会自动纳入，需显式追加 `--cov`；整体阈值待 5 个零测试模块补齐后再议 |
| 已知盲区 | 推导式/条件表达式分支不计入 | 已用 4 条行为用例补齐（§10.7），不得以「分支 100%」替代行为断言 |

### 5.4 缺陷管理

| 项 | 约定 |
| --- | --- |
| 记录位置 | `docs/maintenance/changes/<change-id>/` 下的 `test-plan.md` §未验证登记 + 提交信息 `[risk]` 段 |
| 分级 | P0 阻断发布；P1 本迭代内修；P2 排期；P3 记录待议 |
| 状态流转 | 新发现 → 已复现（附红灯命令）→ 修复中 → 已转绿（附命令）→ 关闭 |
| 禁止 | 不得以删除断言、放宽预期、skip、移出收集范围的方式关闭缺陷 |

### 5.5 测试报告模板

```markdown
## 测试执行报告 — <change-id> — <日期>

| 项 | 值 |
| --- | --- |
| 代码基线 | <commit> |
| 执行环境 | 本地 .venv / 测试环境 |
| 执行命令 | <命令> |
| 结果 | X passed / Y failed / Z skipped（收集总数 N） |
| 覆盖率 | <数值或"未启用"> |

### 分层结果
| 层 | 通过/总数 | 失败用例 | 备注 |
| --- | --- | --- | --- |

### 未验证项
| ID | 内容 | 原因 | 补验计划 |

### 缺陷
| ID | 标题 | 等级 | 状态 | 证据（命令/输出） |

### 结论
通过 / 有条件通过 / 不通过（附阻断项编号）
```

---

## 6. 执行位置矩阵

| 层 | 本地 | 测试环境 | CI |
| --- | --- | --- | --- |
| L1 单元（U-*） | ✅ 必须 | 建议 | ✅ 建议纳入 |
| L2 组件（R-*） | ✅ 必须 | 建议 | ✅ 建议纳入 |
| L3 契约（CTR-*） | ✅ 必须 | 建议 | ✅ 建议纳入 |
| L4 集成（INT-*） | 🟡 可跑但需真实凭据 | ✅ **必须** | ❌ 无 CI |
| L5 E2E（E2E-*） | ✅ 必须（手工） | ✅ 必须 | ❌ 无法自动化 |
| L6 数据一致性（DCN-*） | 部分 | ✅ **必须** | 部分 |
| L7 性能（PERF-*） | 🟡 参考值 | ✅ **必须**（环境差异大） | ❌ 抖动风险 |
| L8 安全（SEC-*） | ✅ SEC-04 必跑 | ✅ SEC-01 必须 | 🟡 可脚本化 |
| L9 回归（REG-*） | ✅ 必须 | ✅ 必须 | ✅ 建议纳入 |

**结论**：L1/L2/L3/L8-04/L9 可在本地或 CI 完成；**L4/L6/L7 必须在测试环境**（需真实凭据、真实网络、时间测量）；**L5 只能手工**。

---

## 7. 当前覆盖与缺口对照

| 层 | 用例总数 | 已实现 | 可自动化未实现 | 仅手工 |
| --- | --- | --- | --- | --- |
| L1 | 19 | 19 | 0 | 0 |
| L2 | 8 | 8 | 0 | 0 |
| L3 | 7 | 7 | 0 | 0 |
| L4 | 9 | 0 | 9 | 0 |
| L5 | 5 | 0 | 0 | 5 |
| L6 | 4 | 3 | 1 | 0 |
| L7 | 3 | 0 | 3 | 0 |
| L8 | 4 | 2 | 2 | 0 |
| L9 | 6 | 3 | 3 | 0 |
| **合计** | **65** | **42** | **18** | **5** |

> 已实现 42 条映射到 **37 个 `pytest` 用例**（R-01 兼 CTR-01/CTR-03，R-03 兼 CTR-04，U-12 兼 DCN-02/DCN-03，U-13 兼 CTR-05，REG-05 由 CTR-01 承担）。
>
> 2026-12-31 测试有效性评审整改后，`pytest` 实际用例数为 **56 条**（43 → 56），新增与收紧明细见 §10.7；上表按用例 ID 计数，未逐行回改「已实现」列。

---

## 8. 不适用声明

| 类型 | 结论 | 理由 |
| --- | --- | --- |
| 事务 | **不适用** | 项目无数据库，无事务边界 |
| 消息/MQ | **不适用** | 无消息队列；流式为 HTTP chunk |
| 数据迁移 | **不适用** | 无 schema、无存量数据 |
| 历史数据兼容 | **不适用** | 无持久化数据；兼容性仅体现在响应结构（CTR-07） |
| 回滚 | **适用**（代码级） | 见 §3 回滚验证 |

---

## 9. 待确认（阻塞用例定稿）

| # | 问题 | 影响的用例 |
| --- | --- | --- |
| 1 | 路径大小写是否合并 | U-05、U-09 |
| 2 | `http`/`https`、`www.` 是否合并 | U-09、DCN-01 |
| 3 | 根路径去尾斜杠是否符合预期 | U-07 |
| 4 | 非 http 协议是否纳入 | U-03 |
| 5 | sources 条数上限 | INT-05 |
| 6 | 是否启用覆盖率门禁与阈值 | §5.3、B1 |
| 7 | 39 秒基线是否作为阻断条件 | B5、PERF-01 |
| 8 | 短链/重定向是否归一 | DCN-01 |
| 9 | `integration` marker 是否在 `pytest.ini` 声明 | §5.2 阶段 4 |
| 10 | 正文引用与 sources 的一致率阈值 | DCN-04 |

---

## 10. 执行记录（2026-12-31 实测，原 `docs/maintenance/20261231-fix-sources/test-plan.md` 合并入此）

### 10.1 环境实测状态

| 项 | 要求 | 实测 |
| --- | --- | --- |
| Python | `.venv/bin/python` | 3.12.12 ✅ |
| pytest | 8.3.4 | ✅ |
| pytest-cov | 7.1.0（未启用） | ✅ |
| httpx | 0.29.0 | ✅ |
| 网络 / MCP / LLM / 凭据 | 均不需要 | ✅ |

### 10.2 执行结果

```
$ .venv/bin/python -m pytest -q
37 passed in 0.68s

$ .venv/bin/python -m compileall -q client_server.py
compileall OK
```

### 10.2.1 用例落地说明（2026-12-31 第二轮）

§2 表格中 12 条原为 🟡 的用例已实现并转 ✅，本表未逐行回改状态：

| 用例 | 测试函数 | 文件 |
| --- | --- | --- |
| U-16 | `test_should_preserve_parentheses_inside_url` | `tests/test_extract_sources.py` |
| U-17 | `test_should_preserve_percent_encoding_in_path` | 同上 |
| U-18 | `test_should_preserve_unicode_domain` | 同上 |
| U-19 | `test_should_not_truncate_very_long_url` | 同上 |
| SEC-03 | `test_should_return_only_url_strings_when_html_injected` | 同上 |
| R-05 | `test_should_merge_urls_from_multiple_tool_messages` | `tests/test_research_stream.py` |
| R-06 | `test_should_ignore_urls_from_non_tool_messages` | 同上 |
| R-07 | `test_should_extract_url_when_tool_content_is_block_list` | 同上 |
| R-08 | `test_should_return_all_sources_when_report_is_large` | 同上 |
| CTR-06 | `test_should_emit_heartbeat_before_report_content` | 同上 |
| CTR-07 | `test_should_stay_parseable_by_legacy_client_heuristic` | 同上 |
| DCN-01 | `test_should_keep_sources_subset_of_tool_output` | 同上 |

落地过程中发现并修复 1 个真实缺陷：末位 `)` 被统一裁剪，导致 `/wiki/Foo_(bar)` 丢失闭括号。修复为"括号平衡时保留"，实现位置 `client_server.py` 裁剪循环。

### 10.3 用例执行明细

| 组 | 范围 | 结果 |
| --- | --- | --- |
| 纯函数 U | U-01 ~ U-19（23 项，含参数化） | 23 / 23 通过 |
| 组件 R | R-01 ~ R-08 | 11 / 11 通过 |
| 缺陷复现 S | S-01 ~ S-03（`tests/test_sources_extraction.py`） | 3 / 3 通过 |
| 合计 | — | **37 / 37 通过，0 skipped** |

### 10.4 红 → 绿证据链

| 阶段 | 命令 | 结果 |
| --- | --- | --- |
| 红（初始缺陷） | `pytest -q` | `3 failed in 0.64s`，实际 5 条脏 URL |
| 绿（首轮修复） | 同上 | `3 passed in 0.69s` |
| 红（新用例暴露 D4 相邻粘连） | 同上 | `1 failed, 24 passed`，粘连串 `'https://example.com/a",(https://example.com/b)。...'` |
| 绿（边界修复） | 同上 | `25 passed in 0.65s` |

### 10.5 未验证登记（与 §1.5 阻断条件对应）

| ID | 内容 | 原因 | 补验方式 |
| --- | --- | --- | --- |
| I-01 | 真实端到端 sources 数量与质量 | 未启动服务、未获授权 | 起 8000+8089 后跑一次 `/research`，比对条数与真实来源数 |
| I-02 | 并发多请求 | 未构造 | 并发 5 个 `/research`，确认无串扰 |
| I-03 | UI 展示侧 | 未做浏览器交互 | 打开 8501 生成报告，检查来源列表可点击且无重复 |

### 10.6 覆盖率口径（2026-12-31 更新）

已启用 `--cov`（`pytest.ini` addopts：`--cov=client_server --cov-branch --cov-fail-under=95`），
实测语句 100%（91/91）、分支 100%（20/20，0 partial）。

限制与盲区（均已实测）：
- 统计范围**只有 `client_server.py`**；`research_server.py`、`streamlit_app.py`、`search_api.py`、`translate_api.py`、`read_link.py` 仍为零测试，新增业务文件不会自动纳入，需显式追加 `--cov`。
- coverage **7.18.0 不统计推导式与条件表达式的分支**：`_content_to_text` 的 `str(block)`、内容块缺 `text` 键，以及消息过滤中 `hasattr(content)` 为 False、`content` 为空串这四条路径，曾在「分支 100%」下从未被执行。已补 4 条行为用例（§10.7），不得再用分支百分比替代行为断言。

### 10.7 测试有效性评审整改（2026-12-31 第三轮）

按「测试有效性 8 维度」评审，依 Blocker → Major → Nit 顺序逐条处理，用例数 43 → 56，业务代码零改动。

| 评审项 | 等级 | 处理方式 | 提交 | 新增/变更用例 |
| --- | --- | --- | --- | --- |
| B-1 集成门禁空转（0 条用例、exit=5 却记为「已实测」） | Blocker | 修正 AGENTS.md 与本文档口径，明确 exit=5 判失败；集成用例仍为 0 条，登记为未验证 | `75b849a` | — |
| M-2 正文 URL 用例无有效断言 | Major | 正文注入独占 URL，断言改为精确相等并反证正文携带该 URL | `ce87c7a` | R-02 加固 |
| M-3 Mock 吞掉全部入参 | Major | 替身记录 `(payload, config)` 与 `astream` 提示词；`_post` 捕获装配入参 | `40ea0e9` | R-11、R-12 |
| M-1 推导式分支为覆盖率盲区 | Major | 补 4 条行为用例覆盖从未执行的路径 | `36cb8fd` | `test_should_flatten_mixed_block_list` 等 4 条 |
| M-4 契约字段集合未锁定 | Major | 成功/异常元数据键集合精确相等，sources 元素仅 `url` | `c5b679f` | `test_should_expose_exact_metadata_keys_on_success/_error` |
| M-6 请求边界与配置回退零覆盖 | Major | 缺 topic→422、depth 非法回退 medium、format 透传、MCP URL 缺省值 | `c5b679f` | 4 条 |
| M-5 心跳只验顺序未验增量 | Major | blocking agent + `client.stream` 断言首块在 agent 返回前到达 | `d4f82f0` | `test_should_flush_heartbeat_before_agent_finishes` |
| Nit 弱断言与恒真断言 | Nit | `strip()` 改为精确三段结构；删除恒真 `issubset` | `e5848e6` | R-10、DCN-01 收紧 |
| m-6 覆盖率豁免口径过宽 | Minor | `.coveragerc` 移除 `raise NotImplementedError` | `e5848e6` | — |

**明确保留的缺口**：
1. 集成用例仅 2 条（INT-02/INT-04 最小面），INT-01/03/05~09 仍未实现；
2. 覆盖率统计范围未扩到全仓（5 个模块零测试，扩范围会触发 fail-under 失败，属独立立项）；
3. CI 接入（AGENTS.md §2.2 禁止 AI 改动 CI）；
4. `tests/conftest.py` 去重（纯重构，收益低于回归风险）。

### 10.8 集成冒烟落地与「旧进程」陷阱（2026-12-31 第四轮）

新增 `tests/test_integration_smoke.py`：模块级 `pytestmark = pytest.mark.integration`，默认被 `-m "not integration"` 排除，不影响 56 条离线用例与覆盖率门禁。

| 用例 | 覆盖 | 关键断言 |
| --- | --- | --- |
| `test_should_discover_all_mcp_tools` | INT-02 | MCP 工具名集合精确等于 8 个预期名，缺失与多出分别报告 |
| `test_should_generate_real_report` | INT-04 最小面 | 分界符恰好 1 个、`report_complete=true`、无 `error`、正文 >3000、sources 非空且唯一、均为 http(s)、无尾部标点 |

前置不满足时调用 `pytest.fail` 给出可操作提示，**不使用 skip**（skip 会让退出码变绿）。

实测：
- 默认门禁：`56 passed, 2 deselected`，`client_server.py` 仍 100%。
- 集成：`INTEGRATION_API_URL=http://127.0.0.1:8095 pytest -q -m integration --no-cov` → **2 passed in 30.60s**。

**首次运行曾红（重要发现，非代码缺陷）**：直接对 8089 跑时失败于 `sources` 残留 `#changelog)`。根因是环境——8089 上的 uvicorn 进程启动于 `18:43:22`，早于 D7/D8/D9 修复提交 `0ace955`（`20:29:31`），跑的是旧代码；用当前仓库代码复算同一 URL 得到 `https://docs.python.org/ja/dev/whatsnew/3.12.html/changelog.html`（已剥离 fragment 与 `)`）。改用 8095 以当前代码起服务后转绿。

→ 结论：**验证前必须确认服务重启时间晚于目标提交**，否则结果无效。该坑此前已多次出现（8000 端口僵死进程），已写入 AGENTS.md §4 集成小节。
