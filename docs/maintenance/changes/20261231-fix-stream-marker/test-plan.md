# test-plan — 20261231-fix-stream-marker

## 1. 用例与结果

| ID | 类型 | 场景 | 方法 | 结果 |
| --- | --- | --- | --- | --- |
| TC-1 | 静态 | 语法检查 | `compileall client_server.py research_server.py` | **通过** |
| TC-2 | 集成 | 故障注入：验证异常分支分界符 | 以 `OPENAI_BASE_URL=http://127.0.0.1:9/v1` 启动 API（:8090）后 POST /research | **通过**：`含分界符: True`、`report_complete: False`、`error: Connection error.` |
| TC-3 | 集成 | 正常分支不回归 | 正常 `.env`，POST /research | **通过**：11670 字节、`error` 0 次、`report_complete: true`、正文 6212 字符、sources 12（非 arxiv 12） |
| TC-4 | 集成 | `web_search` 仍可用 | 直调 MCP 工具 | **通过**：1500 字符，含 `docs.python.org`、`peps.python.org` |
| TC-5 | 观测 | 是否真的优先百度 | 日志 grep `baidu.com/bing.com/google.com` | **未验证**：`research_server` 输出被 Python 缓冲，日志为空；需 `PYTHONUNBUFFERED=1` 重启复测 |

## 2. 未验证与已知问题

| 项 | 说明 |
| --- | --- |
| 百度优先的实际生效 | 仅改了提示词，未取得运行期证据 |
| 单次耗时 | 本次 17:25:50→17:32:49（约 7 分钟），比改前 3m52s 长，样本不足无法归因 |
| 旧进程干扰 | 验证时 8000 端口被先前后台进程占用，出现过 `address already in use`，已确认实际服务为改后代码 |

## 3. 执行记录

| 时间 | 命令 | 结果 |
| --- | --- | --- |
| 2026-12-31 | 故障注入 POST（:8090，非法 base_url） | 分界符存在，`report_complete: false` |
| 2026-12-31 | 正常 POST（:8089） | 11670B，error 0，sources 12 |
| 2026-12-31 | 直调 web_search | 1500 字符，官方文档来源 |
