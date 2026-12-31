# test-plan — 20261231-fix-tool-chain

## 1. 前置

`.venv`（混合环境）、`.env`（DeepSeek 配置）、三服务本机启动。外网需可达（浏览器任务）。

## 2. 用例与结果

| ID | 类型 | 场景 | 方法 | 结果 |
| --- | --- | --- | --- | --- |
| TC-1 | 单测 | content 拍平函数 | `_content_to_text('a')` / `([{'type':'text','text':'b'}])` / `(123)` | **通过**（`a` / `b` / `123`，列表多块换行拼接） |
| TC-2 | 静态 | 语法检查 | `compileall` 三个改动文件 | **通过** |
| TC-3 | 集成 | `web_search` 返回内容 | 直调 MCP 工具 | **通过**（1448 字符，含 `docs.python.org/3/whatsnew/3.13.html`） |
| TC-4 | 集成 | `browse_url` 返回值类型 | 代码路径检查（取 `final_result()`） | **通过（静态）**，真实抓取未单独实测 |
| TC-5 | 集成 | `/research` 端到端 | POST 请求 | **通过**：9743 字节，`error` 数 0，正文 5255 字符 |
| TC-6 | 集成 | 来源多样性 | 解析 `ENDOFTEXTSTREAM` 后的 meta | **通过**：sources 6 条，非 arxiv 6 条 |
| TC-7 | 集成 | 浏览器致命错误消失 | 日志扫描 | **部分通过**：`devtools` TypeError 不再阻断结果；日志仍有 11 行与浏览器相关的重试/失败记录（Google 被墙等外部原因，agent 自动降级到百度后成功） |

## 3. 修复前后对照

| 现象 | 修复前 | 修复后 |
| --- | --- | --- |
| `/research` | `{"error": "sequence item 0: ..."}`（78B） | 正常报告（9743B） |
| `web_search` | `devtools` TypeError，3/3 失败 | 正常返回（1448B 内容） |
| 工具消息 | `list` 类型导致 join 崩溃 | 统一转文本 |
| 最终结果 | `AgentHistoryList` 对象 | `final_result()` 文本 |
| 非纯 JSON 结果 | 被丢弃为空串 | 回退为原始文本 |

## 4. 未验证 / 已知问题

| 项 | 说明 |
| --- | --- |
| `browse_url` 真实抓取 | 仅验证返回值类型修正，未单独跑一次抓取 |
| 报告内混入原始 JSON 片段 | `read_link.py` 未剥离 `<script>` 内容，属既有质量问题，未修 |
| sources URL 尾随 `",` | 正则 `https?://[^\s]+` 会带入 JSON 标点，既有问题，未修 |
| Google 访问被重置 | 网络环境限制，agent 会自动降级到其他搜索引擎 |

## 5. 执行记录

| 时间 | 命令 | 结果 |
| --- | --- | --- |
| 2026-12-31 | `compileall client_server.py research_server.py browser_use/browser/session.py` | 通过 |
| 2026-12-31 | 直调 `web_search` | 1448 字符，非空 |
| 2026-12-31 | `POST /research`（Python 3.13 新特性） | 16:49:08→16:53:00，9743B，error 0，sources 6 |
