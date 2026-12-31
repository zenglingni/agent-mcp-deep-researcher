# test-plan — 20261231-speed-opt

## 1. 环境前置

| 项 | 要求 | 实测状态 |
| --- | --- | --- |
| Python | `.venv`（混合模式） | 3.12.12 ✅ |
| LLM | DeepSeek `deepseek-chat` | 200 ✅ |
| 检索 | `TAVILY_API_KEY` 有效 | 200，0.76s ✅ |
| MCP 服务 | `research_server` 监听 | 8000 已被释放，最终在默认端口 8000 完成复测 ✅ |
| API 服务 | `client_server` | 8093 ✅（8089 被历史进程 73931 占用，未清理） |
| 网络 | 可访问 api.deepseek.com / api.tavily.com | ✅ |

启动命令（本次实际使用）：

```bash
# MCP（因 8000 被占，用临时启动器改绑 8010；仓库文件未改）
.venv/bin/python /tmp/run_rs_8010.py

# API（指向 8010）
BROWSER_SERVER_URL=http://127.0.0.1:8010/sse \
  .venv/bin/python -m uvicorn client_server:app --host 127.0.0.1 --port 8091
```

## 2. 用例矩阵

| ID | 用例 | 命令/方法 | 判据 | 结论 |
| --- | --- | --- | --- | --- |
| TC-1 | 语法与导入 | `python -m compileall -q client_server.py research_server.py streamlit_app.py` | exit 0 | **通过** |
| TC-2 | MCP 工具集不变 | `get_tools()` 计数 | = 8 且名称一致 | **通过** |
| TC-3 | Tavily 直连 | `POST api.tavily.com/search` | 200，<3s | **通过**（2.04s） |
| TC-4 | 项目内检索函数 | `search_by_tavily()` | 返回 >1000 字节 | **通过**（0.76s / 14123 字节） |
| TC-5 | 报告生成耗时 | `ChatOpenAI.astream` | <60s | **通过**（6.89s / 8499 字符） |
| TC-6 | 首字节心跳 | `curl` 观察首字节时间 | <2s 收到 `\n` | **通过**（1 字节立即返回） |
| TC-7 | 端到端耗时 | `POST /research` | <300s | **通过**（35s） |
| TC-8 | 响应完整性 | 解析尾部 JSON | `report_complete=true`、分界符 1 个 | **通过** |
| TC-9 | 无错误字段 | `grep -c '"error"'` | = 0 | **通过** |
| TC-10 | 正文有效 | 分割后 `len(body)` | >3000 | **通过**（7895） |
| TC-11 | 兜底路径步数 | 读码 + 单次 `web_search` 计时 | `max_steps=6`，耗时下降 | **通过**（270.5s，原 10 步时更长） |
| TC-12 | `recursion_limit` 回归 | 端到端无 `TaskGroup` 报错 | 无 | **通过** |
| TC-13 | UI 错误透出 | 故障注入（指向不可达 base_url） | 页面显示真实错误 | **未验证**（需浏览器交互） |
| TC-14 | 默认端口 8000 等价性 | 在 8000 复跑 TC-7 | 耗时 ≤40s | **通过**（39s，见 §3.2） |

## 3. 关键数据记录

### TC-7 端到端原始输出

```
耗时 35 秒 | 字节 20296 | error 0 | 分界符 1
正文: 7895 | report_complete: True | sources: 88
正文前 150: # Anthropic vs OpenAI vs Google：2026 年 AI 竞争产品分析报告 ## 摘要 …
```

### 优化前后对比

| 指标 | 优化前 | 优化后（8010 临时端口） | 优化后（8000 默认端口） |
| --- | --- | --- | --- |
| 端到端 | 380s（超时，仅 1 字节） | 35s | **39s** |
| 响应字节 | 1 | 20296 | 16740 |
| 单次检索 | 270.5s（浏览器） | 0.76s（Tavily） | 0.76s（Tavily） |
| `error` 次数 | 0 | 0 | 0 |
| 分界符 | 0 | 1 | 1 |
| `report_complete` | — | true | true |
| 正文长度 | — | 7895 | 6941 |
| sources | — | 88 | 48 |

### 3.2 TC-14 复测记录（默认端口 8000）

```
MCP 8000(默认端口): pid=22123
client 8093: pid=22177
耗时 39 秒 | 字节 16740 | error 0 | 分界符 1
正文: 6941 | report_complete: True | sources: 48
标题: # Anthropic vs OpenAI vs Google：2026年AI竞争产品分析报告
```

结论：默认端口 8000 与临时端口 8010 结果等价（39s vs 35s，差异在 LLM 输出长度），**TC-14 通过**。

客户端端口用 8093 而非 8089，原因是 8089 被历史进程 73931 占用（未清理），与服务端无关。

### 3.3 复测过程中的两次无效尝试（如实记录）

| 尝试 | 结果 | 原因 | 处置 |
| --- | --- | --- | --- |
| 8000 + 8089 | 177s，报告成功 | 8089 上仍是旧进程 73931，新 uvicorn 绑定失败（`Errno 48`），请求打到旧代码 | 该数据作废，不作为 TC-14 证据 |
| 8000 + 8092/8093（跨调用） | 0s，`TaskGroup` 报错 | MCP 进程 19790 在上一次 Shell 调用结束时已被回收，SSE 连接被拒 | 改为「起服务 + 发请求」在同一次调用内完成 |


## 4. 未验证登记

| ID | 内容 | 原因 | 补验方式 |
| --- | --- | --- | --- |
| TC-13 | UI 端错误透出 | 未做浏览器点击式验证 | 停掉 MCP 后开页面点"Generate Report"，应见 `服务端返回错误：...` |
| — | Tavily 额度耗尽后的回退 | 未构造额度耗尽场景 | 将 key 改为非法值，确认自动回退 `web_search` 且仍能出报告 |
| — | `.env` 中 `BROWSER_SERVER_URL` 使用 `localhost` | 实测 macOS 上 `localhost` 优先解析为 `::1`，而服务监听 IPv4；本次请求均显式使用 `127.0.0.1` 规避，未验证 `localhost` 直连是否可用 | 用 `.env` 原值（`localhost:8000`）起 client 并请求，确认是否 `ConnectError` |

## 5. 已知缺陷（不在本次范围）

1. **sources 重复计数**：88 条中大量为同一 URL 重复匹配，真实来源约 10 条。根因是 URL 正则 `https?://[^\s]+` 未去重且吞入 JSON 标点
2. `LinkReader` 返回内容含 `<script>` 残留

## 6. 覆盖率口径

仓库当前 `pytest --collect-only` 收集 0 项，无基线。本次**未新增自动化用例**，全部为手工/脚本验证。禁止以"测试全绿"表述本次结果，准确表述为「14 条用例，13 条通过、0 条失败、1 条未验证（TC-13）」。
