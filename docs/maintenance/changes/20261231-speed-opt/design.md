# design — 20261231-speed-opt

## 1. 问题拆解

端到端 `>380s` 的耗时构成（实测拆分）：

```
总耗时 = agent 编排开销 + Σ 工具调用耗时 + 报告生成
                          ↑ 唯一大头
单次 web_search = 6 步浏览器 agent × ~45s/步 = 270.5s
报告生成 = 6.89s
Tavily 检索 = 0.76–2.04s
```

结论：**瓶颈是检索通道选错了**。修复方向不是"优化浏览器"，而是"换掉浏览器这条通道"。

## 2. 方案对比

| 方案 | 做法 | 预期 | 取舍 |
| --- | --- | --- | --- |
| **A（采用）** | 提示词把 `search_by_api`（Tavily）设为默认，`web_search` 降级为兜底 | 检索 ~1s | 零新增代码，仅改提示词 |
| B1 | 新增纯 HTTP 百度结果页解析函数 | 检索 5–10s | 需新增解析代码，易受页面改版影响 |
| B3 | 禁用浏览器，只用 `search_arxiv` + `LinkReader` | 1–2 min | 无通用网页检索，市场类题目信息不足 |
| C | 继续优化浏览器（更快模型 / 更少步数） | 仍 >4 min | 结构上无法进入 5 分钟 |

采用 A：不改代码结构、不新增依赖，且 Tavily 已经在 `search_api.py` 中实现并注册为 MCP 工具，只缺一个可用 key。

## 3. 改动点

| # | 文件 | 位置 | 改动 | 目的 |
| --- | --- | --- | --- | --- |
| D1 | `client_server.py` | 提示词步骤 1–5 | `search_by_api` 置为首选；`web_search` 标注 VERY SLOW 且仅兜底 | 让 agent 选快通道 |
| D2 | `client_server.py` | 新增 Efficiency budget 段 | 工具调用 ≤4，`web_search` 最多 1 次 | 用自然语言约束预算 |
| D3 | `client_server.py` | `research()` 生成器开头 | `yield "\n"` | 首字节立即返回，避免长任务被判空响应 |
| D4 | `research_server.py` | `web_search` 任务提示 | 追加"最多打开 3 页、2 条来源即返回" | 兜底路径也提速 |
| D5 | `research_server.py` | `agent.run(max_steps=10)` | → `max_steps=6` | 限制兜底路径步数上限 |
| D6 | `streamlit_app.py` | 流式解析段 | 识别 `{"error": ...}` 并 `st.error` 透出 | 修复错误被吞成 `Empty response` |

## 4. 关键决策与依据

### 4.1 为什么 `recursion_limit` 保持 10 而不是 6

先按"减少递归"思路把 `recursion_limit` 设为 6，实测报错：

```
{"error": "unhandled errors in a TaskGroup (1 sub-exception)", "sources": []}
```

根因是 langgraph 的 `GraphRecursionError`（一轮 tool call 消耗 2 个 super-step，6 步容不下"检索 + 写作"）。故**恢复 10**，把预算交给提示词——提示词约束工具选择，`recursion_limit` 只做安全阀。

### 4.2 为什么保留 `web_search`

Tavily 存在额度上限与单点依赖。保留浏览器通道作为兜底，可在 key 失效时仍能出报告（代价是慢）。降级为"仅失败时使用"，而非删除。

### 4.3 首字节心跳的协议影响

`yield "\n"` 位于 `ENDOFTEXTSTREAM` 之前，属于正文前置空白，解析方 `body.strip()` 后无影响；分帧语义不变。

## 5. 数据流（改动前后）

```
改动前：/research → agent → [web_search 浏览器 270s] → 报告 7s → ENDOFTEXTSTREAM → meta
改动后：/research → "\n"(立即) → agent → [search_by_api 0.8~2s] → 报告 7s → ENDOFTEXTSTREAM → meta
                                    └ 仅当 search_by_api 失败才回退 web_search
```

## 6. 兼容性与风险

| 风险 | 说明 | 处置 |
| --- | --- | --- |
| 提示词是软约束 | 模型仍可能自行选 `web_search` | 已加"VERY SLOW / ONLY IF ... fails"；本次实测未触发 |
| Tavily 额度耗尽 | 免费额度有限 | 额度耗尽即回退浏览器，功能不中断，只是慢 |
| 首字节为 `\n` | 老客户端若把首行当正文 | 现有解析取 `strip()` 后内容，无影响 |
| `max_steps=6` 可能截断 | 兜底路径最多 6 步 | 兜底本就是降级路径，接受 |

## 7. 回滚方案

- 代码：`git revert <perf 提交>` 一个提交即可整体回退（D1–D5 同属该提交）
- 配置：`.env` 中 `TAVILY_API_KEY` 恢复占位值，行为回到"`search_by_api` 不可用 → 浏览器兜底"
- 无数据/库表变更，无需数据回滚

## 8. 验证策略

见 [test-plan.md](./test-plan.md)。核心是**先测组件再测整体**：组件级确认 Tavily/生成各自耗时，整体级确认端到端达标。
