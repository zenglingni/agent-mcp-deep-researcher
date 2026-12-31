# release — 20261231-speed-opt

## 1. 发布类型

| 项 | 值 |
| --- | --- |
| 类型 | 配置 + 提示词变更（无库表、无接口、无依赖变更） |
| 环境 | 本地开发环境验证；生产未涉及 |
| 是否需重启 | **是**，`research_server` 与 `client_server` 均需重启才生效 |
| 数据库变更 | 无 |

## 2. 配置变更清单

| 变量 | 变更 | 影响 | 是否入库 |
| --- | --- | --- | --- |
| `TAVILY_API_KEY` | 占位 → 真实 key | `search_by_api` 由不可用变为可用 | 否（`.env` 被 `.gitignore:131` 忽略） |

> 该 key 曾在对话中明文出现，发布后建议在 Tavily 后台轮换。

## 3. 发布前置检查

| # | 检查项 | 命令 | 结果 |
| --- | --- | --- | --- |
| 1 | 语法无误 | `.venv/bin/python -m compileall -q client_server.py research_server.py streamlit_app.py` | 通过 |
| 2 | Tavily 可用 | `POST api.tavily.com/search` | 200 / 2.04s |
| 3 | LLM 可用 | `ChatOpenAI.invoke` | 200 |
| 4 | 端口空闲 | `lsof -nP -iTCP:8000 -sTCP:LISTEN` | **未通过**（PID 68204 占用） |
| 5 | 工作区干净 | `git status --short` | 提交前有 3 个已跟踪文件改动（本次要提交的内容） |

## 4. 部署步骤

```bash
cd /Users/zengzini/agent/agent-mcp-deep-researcher

# 0) 清理占用（必须，否则新代码起不来）
kill -9 <占用 8000 的 PID>
lsof -nP -iTCP:8000 -sTCP:LISTEN     # 应无输出

# 1) MCP 工具服务
.venv/bin/python research_server.py

# 2) API 服务
.venv/bin/python -m uvicorn client_server:app --host 127.0.0.1 --port 8089

# 3) UI
.venv/bin/python -m streamlit run streamlit_app.py --server.port 8501 --server.headless true
```

## 5. 健康检查

```bash
curl -s -N --max-time 3 -o /dev/null -w "MCP /sse -> %{http_code}\n" http://127.0.0.1:8000/sse
curl -s -o /dev/null -w "API /openapi -> %{http_code}\n" http://127.0.0.1:8089/openapi.json
curl -s -o /dev/null -w "UI / -> %{http_code}\n" http://127.0.0.1:8501/
curl -s http://127.0.0.1:8501/_stcore/health
```

判据：`200 / 200 / 200 / ok`。

## 6. 发布后验证

```bash
S=$(date +%s)
curl -s -N --max-time 300 -X POST http://127.0.0.1:8089/research \
  -H 'Content-Type: application/json' \
  -d '{"topic":"AI 竞争分析","depth":"shallow","format":"markdown"}' > /tmp/post.txt
E=$(date +%s)
echo "耗时 $((E-S))s | error $(grep -c '\"error\"' /tmp/post.txt) | 分界符 $(grep -c ENDOFTEXTSTREAM /tmp/post.txt)"
```

判据：耗时 < 300s、`error` = 0、分界符 = 1。

## 7. 回滚

| 层 | 操作 |
| --- | --- |
| 代码 | `git revert <perf 提交> <fix(ui) 提交>` |
| 配置 | `.env` 中 `TAVILY_API_KEY` 改回占位值 |
| 数据 | 无需 |
| 回滚后预期 | 功能回到优化前：仍能出报告，但走浏览器通道，耗时 6 分钟以上 |

## 8. 执行记录

| 时间 | 环境 | 动作 | 结果 |
| --- | --- | --- | --- |
| 2026-12-31 | 本地 8010/8091 | 端到端验证 | 35s，error 0，report_complete true |
| 2026-12-31 | 本地 8000 | 尝试启动新代码 | 失败：`address already in use`（PID 68204） |
| 2026-12-31 | 生产 | — | **未执行** |
