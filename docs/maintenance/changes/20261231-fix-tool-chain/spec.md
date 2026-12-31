# spec — 20261231-fix-tool-chain

## 1. 元信息

| 项 | 值 |
| --- | --- |
| CHANGE-ID | `20261231-fix-tool-chain` |
| 标题 | 修复工具链三处阻断：报告聚合崩溃、浏览器启动参数、工具返回值解析 |
| 风险等级 | P2（不改接口契约，仅修复内部实现） |
| 日期 | 2026-12-31 |

## 2. 背景与现状证据

- 【已验证】改前 `POST /research` 返回 `{"error": "sequence item 0: expected str instance, list found"}`（78 字节），报告无法生成
- 【已验证】`web_search` 报 `TypeError: BrowserType.launch_persistent_context() got an unexpected keyword argument 'devtools'`，3/3 次重试全败
- 【已验证】`agent.run()` 返回 `AgentHistoryList`，而 `research_server.py` 按 `str` 处理，导致工具返回空文本
- 【已验证】模型有时在 JSON 前附加说明文字，`startswith("[")` 判断失效，检索结果被丢弃

## 3. 目标

1. `/research` 能生成报告，不出内部异常
2. `web_search` / `browse_url` 可真实驱动浏览器并返回文本
3. 不改变对外契约（路径、分帧协议、工具名、环境变量）

## 4. 范围

### 4.1 范围内

| 文件 | 改动 |
| --- | --- |
| `client_server.py` | 工具消息 content 类型拍平 |
| `research_server.py` | `run()` 结果取 `final_result()`；解析失败时回退原始文本 |
| `browser_use/browser/session.py` | `model_dump()` 排除 `devtools`（2 处，同一表达式） |

### 4.2 范围外

- 不改 `requirements.txt`、CI、容器编排
- 不改 `/research` 请求/响应格式与 `ENDOFTEXTSTREAM` 分界
- 不重构 `graph.py`、不改 `read_link.py` 的脚本标签剥离逻辑（记录为已知质量问题）
- 不修 URL 正则尾随标点问题（记录为已知质量问题）

## 5. 可观察验收条件

| # | 条件 | 判定 |
| --- | --- | --- |
| AC-1 | `/research` 返回报告且无 `"error"` 字段 | `grep -c '"error"'` = 0 |
| AC-2 | 报告含非 arxiv 来源 | sources 中非 arxiv 数量 > 0 |
| AC-3 | `web_search` 返回非空文本 | 长度 > 100 且含真实 URL |
| AC-4 | 无 `devtools` / `launch_persistent_context` 致命错误 | 日志中不再出现该 TypeError 阻断结果 |

## 6. 待确认问题

| # | 问题 | 状态 |
| --- | --- | --- |
| Q-1 | `browser_use/` 内嵌代码是否允许打补丁 | 已由你明确授权（本次 1 个表达式，2 处调用点） |
| Q-2 | 是否将 vendored 补丁同步给上游/放弃内嵌改为 pip 依赖 | 待你决策，另立项 |
