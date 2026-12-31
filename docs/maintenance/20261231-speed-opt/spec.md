# spec — 20261231-speed-opt

## 1. 元信息

| 项 | 值 |
| --- | --- |
| 变更 ID | `20261231-speed-opt` |
| 类型 | 性能优化（提示词 + 检索通道） |
| 风险等级 | P1（影响主链路可用性，但不改接口契约） |
| 关联提交 | `perf(research)`、`fix(ui)`、`docs(maintenance)` |
| 触发来源 | 用户反馈「生成一份报告要 6 分钟以上，谁还用」 |

## 2. 现状证据（均为实测，非推测）

| 编号 | 事实 | 证据 |
| --- | --- | --- |
| F1 | 端到端请求 380 秒未完成 | `curl --max-time 380` 仅收到 1 字节心跳 |
| F2 | 单次 `web_search`（浏览器）耗时 270.5 秒 | 直接 `await research_server.web_search(...)` 计时 |
| F3 | 浏览器 agent 全部导航到 `baidu.com`（49 次） | 日志中 URL 提取统计 |
| F4 | Tavily 直连检索 0.76–2.04 秒 | `POST api.tavily.com/search` 计时 |
| F5 | 报告生成（流式，8499 字符）6.89 秒 | `ChatOpenAI.astream` 计时 |
| F6 | `recursion_limit=6` 会触发 `GraphRecursionError` | 响应体 `unhandled errors in a TaskGroup` |

## 3. 目标

把端到端耗时从「>380 秒且不可用」降到 5 分钟以内，且不降低报告质量、不改接口契约。

## 4. 范围

### 范围内

- 调整研究提示词：检索主通道由浏览器改为 Tavily（`search_by_api`）
- 增加调用预算约束（工具调用 ≤4、`web_search` 仅兜底且最多 1 次）
- 首字节心跳：请求开始即 `yield "\n"`，避免长时间无输出被判空响应
- `web_search` 内部 `max_steps` 10 → 6，并追加"最多打开 3 个页面、2 条可靠来源即返回"的约束
- UI 侧透出服务端异常分支的真实错误（原逻辑会吞掉错误只显示 `Empty response`）

### 明确不做

1. 不重构 `graph.py` 的 ReAct 编排
2. 不改 `/research` 请求/响应契约，不改 `ENDOFTEXTSTREAM` 分界协议
3. 不删除 `web_search`（保留为兜底通道）
4. 不升级任何依赖
5. 不改 MCP 工具名与端口
6. 不修复 sources 去重问题（已知缺陷，单独登记）

## 5. 验收条件（可观察）

| 编号 | 条件 | 判定方式 |
| --- | --- | --- |
| AC1 | 端到端耗时 < 300 秒 | `curl` 前后 `date +%s` 差值 |
| AC2 | 响应中 `"error"` 出现 0 次 | `grep -c '"error"'` |
| AC3 | 含 `ENDOFTEXTSTREAM` 分界符且 `report_complete: true` | 解析尾部 JSON |
| AC4 | 正文长度 > 3000 字符 | 分割后 `len(body)` |
| AC5 | MCP 工具集仍为 8 个且名称不变 | `get_tools()` 计数 |
| AC6 | 服务端异常时 UI 显示真实错误而非 `Empty response` | 故障注入 + 页面观察 |

## 6. 非功能约束

- 不新增 Python 依赖
- 配置只允许改 `.env`（且 `.env` 已被 `.gitignore:131` 忽略）
- 不引入新的常驻服务

## 7. 待确认问题

1. sources 出现 88 条重复计数，真实来源约 10 条 —— URL 正则缺陷，需单独修复
2. 8000 默认端口上有僵死进程（PID 68204），本次端到端在 8010 临时端口完成，默认端口等价性待复测
3. Tavily 免费额度（1000 次/月）是否满足生产调用量
