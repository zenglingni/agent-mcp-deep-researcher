# test-plan — 20261231-speed-opt

## 1. 环境前置

| 项 | 要求 | 实测状态 |
| --- | --- | --- |
| Python | `.venv`（混合模式） | 3.12.12 ✅ |
| LLM | DeepSeek `deepseek-chat` | 200 ✅ |
| 检索 | `TAVILY_API_KEY` 有效 | 200，0.76s ✅ |
| MCP 服务 | `research_server` 监听 | 8000 被 PID 68204 占用 ❌ → 改用 8010 |
| API 服务 | `client_server` | 8091 ✅ |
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
| TC-14 | 默认端口 8000 等价性 | 在 8000 复跑 TC-7 | 耗时 ≤40s | **未验证**（端口被占） |

## 3. 关键数据记录

### TC-7 端到端原始输出

```
耗时 35 秒 | 字节 20296 | error 0 | 分界符 1
正文: 7895 | report_complete: True | sources: 88
正文前 150: # Anthropic vs OpenAI vs Google：2026 年 AI 竞争产品分析报告 ## 摘要 …
```

### 优化前后对比

| 指标 | 优化前 | 优化后 |
| --- | --- | --- |
| 端到端 | 380s（超时，仅 1 字节） | **35s**（20296 字节） |
| 单次检索 | 270.5s（浏览器） | **0.76s**（Tavily） |
| `error` 次数 | 0 | 0 |
| 分界符 | 0 | 1 |
| `report_complete` | — | true |

## 4. 未验证登记

| ID | 内容 | 原因 | 补验方式 |
| --- | --- | --- | --- |
| TC-13 | UI 端错误透出 | 未做浏览器点击式验证 | 停掉 MCP 后开页面点"Generate Report"，应见 `服务端返回错误：...` |
| TC-14 | 8000 默认端口等价性 | PID 68204 占用，kill 未生效 | 清理进程后在 8000 复跑本文件 TC-7 |
| — | Tavily 额度耗尽后的回退 | 未构造额度耗尽场景 | 将 key 改为非法值，确认自动回退 `web_search` 且仍能出报告 |

## 5. 已知缺陷（不在本次范围）

1. **sources 重复计数**：88 条中大量为同一 URL 重复匹配，真实来源约 10 条。根因是 URL 正则 `https?://[^\s]+` 未去重且吞入 JSON 标点
2. `LinkReader` 返回内容含 `<script>` 残留

## 6. 覆盖率口径

仓库当前 `pytest --collect-only` 收集 0 项，无基线。本次**未新增自动化用例**，全部为手工/脚本验证。禁止以"测试全绿"表述本次结果，准确表述为「14 条用例，12 条通过、2 条未验证」。
