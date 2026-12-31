# spec — 20261231-fix-stream-marker

## 1. 元信息

| 项 | 值 |
| --- | --- |
| CHANGE-ID | `20261231-fix-stream-marker` |
| 标题 | 统一流式分帧结束标记；web_search 指定百度为默认搜索引擎 |
| 风险等级 | P2（触及流式响应协议与检索行为） |
| 日期 | 2026-12-31 |

## 2. 背景与现状证据

- 【已验证】客户端解析脚本执行 `assert "ENDOFTEXTSTREAM" in raw` 失败，报"分帧协议被破坏"
- 【已验证】排查发现：**正常分支**输出 `\nENDOFTEXTSTREAM\n{json}`，**异常分支**只 yield 错误 JSON，无分界符 → 客户端无法区分"正常结束"与"中途失败"
- 【已验证】当次 `/tmp/report.txt` 实为成功产物（6649 字符，标记位于 index 6035），说明断言失败发生在更早一次异常请求上
- 【已验证】`web_search` 的任务提示未指定搜索引擎，agent 先试 Google（被墙）再降级 Bing/百度，单次调用多花数分钟

## 3. 目标

1. 任何结束路径（正常/异常）都输出统一分界符
2. `web_search` 默认使用百度，禁止对已失败引擎重复重试
3. 不改变正常分支的报文结构与既有客户端行为

## 4. 范围

### 4.1 范围内

| 文件 | 改动 |
| --- | --- |
| `client_server.py` | 异常分支追加分界符与 `report_complete: false` |
| `research_server.py` | `web_search` 任务提示增加搜索引擎约束 |

### 4.2 范围外

- 不改 `ENDOFTEXTSTREAM` 字面量（既有契约，改动会让老客户端失效）
- 不改 `streamlit_app.py` 的解析逻辑
- 不改端口、工具名、环境变量

## 5. 验收条件

| # | 条件 | 判定 |
| --- | --- | --- |
| AC-1 | 异常分支也含分界符 | 故障注入后 `"ENDOFTEXTSTREAM" in raw` 为真 |
| AC-2 | 异常分支 `report_complete` 为 `false` | 解析 meta 断言 |
| AC-3 | 正常分支行为不变 | 报告正常、`report_complete: true`、`error` 数为 0 |
| AC-4 | 检索不再长时间卡在 Google | 见 test-plan 的未验证说明 |

## 6. 待确认

| # | 问题 | 状态 |
| --- | --- | --- |
| Q-1 | 老客户端遇到新异常报文是否兼容 | 【已验证】`streamlit_app.py` 逻辑未变，首行仍是含 `sources` 的 JSON，行为与改前一致 |
| Q-2 | 百度是否真的被优先使用 | 【未验证】日志受 Python 输出缓冲影响，需 `PYTHONUNBUFFERED=1` 重启后观察 |
