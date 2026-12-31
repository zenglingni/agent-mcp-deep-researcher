# test-plan — 20261231-deepseek-adapt

## 1. 环境前置

| 项 | 值 |
| --- | --- |
| 解释器 | `.venv/bin/python`（3.12.12，混合 venv） |
| 配置来源 | `.env`（本地，git 忽略） |
| 端点 | `https://api.deepseek.com` |
| 模型 | `deepseek-chat` |
| 网络 | 需出网；沙箱默认阻断，实测均以非沙箱模式执行 |

## 2. 用例矩阵与执行结果

| ID | 类型 | 场景 | 命令 / 方法 | 预期 | 结果 |
| --- | --- | --- | --- | --- | --- |
| TC-1 | 配置 | 变量解析 | `load_dotenv(".env")` 后打印掩码值 | key/base/model 与给定值一致 | **通过**（`sk-305...42dc`，len=35；`https://api.deepseek.com`；`deepseek-chat`） |
| TC-2 | 网络 | 端点可达性 | `GET /models`，携带无效 Key | 非网络错误 | **通过**（`401`，0.25s） |
| TC-3 | 鉴权+额度 | 真实 Key 调用 Chat Completions | `POST /chat/completions` | 200 | **失败**：`402 Insufficient Balance` |
| TC-4 | 代码路径 | `ChatOpenAI` 调用 | 与业务代码同参构造后 `invoke()` | 200 | **失败**：`openai.APIStatusError 402`（同一根因） |
| TC-5 | 集成 | 三服务同时启动 | `research_server.py` / `uvicorn ... --port 8089` / `streamlit run` | 8000/8089/8501 均 LISTEN | **通过** |
| TC-6 | 集成 | 端到端探活 | `/sse`、`/openapi.json`、`/`、`/_stcore/health` | 均 200 / ok | **通过**（200 / 200 / 200 / `ok`） |
| TC-7 | 集成 | `POST /research` | 真实请求 | 返回报告 | **失败（预期）**：HTTP 200 但 body 为 `{"error": "Error code: 402 - ... Insufficient Balance ...", "sources": []}` |
| TC-8 | 静态 | 启动日志配置报错扫描 | grep `KeyError|ImportError|ModuleNotFound|NameError` | 无命中 | **通过**（三份日志均为空） |
| TC-9 | 手工 | UI 生成报告 | Streamlit 输入主题提交 | 报告 + 来源 | **未验证**：同一 402 阻塞 |

## 3. 缺陷/阻塞对照

| 现象 | 判定 | 依据 |
| --- | --- | --- |
| `Connection error.`（上一轮） | 配置地址不可达 | 占位 `http://127.0.0.1:9/v1` |
| `401` | 鉴权失败 | 无效 Key 探测 |
| `402 Insufficient Balance` | **配置正确，账户额度不足** | 请求已到达 DeepSeek 并通过鉴权，错误由服务端业务层返回 |

## 4. 未验证登记

| 项 | 原因 | 解除条件 |
| --- | --- | --- |
| TC-9 端到端报告生成 | DeepSeek 返回 402 | 充值或更换 Key |
| `web_search` / `browse_url` 浏览器任务 | 同上，且需验证 `deepseek-chat` 是否满足 `browser-use` 能力要求 | 同上 |
| `search_by_api` | `TAVILY_API_KEY` 仍为占位 | 提供 Tavily Key |
| `search_by_serpapi` | `SERPAPI_KEY` 仍为占位（且该函数未被 MCP 工具暴露） | 提供 SerpApi Key |

## 5. 覆盖率

无测试基线；本文件口径为「配置解析 / 网络 / 鉴权 / 启动 / 日志」逐项实测。

## 6. 执行记录

| 时间 | 命令 | 结果 | 摘要 |
| --- | --- | --- | --- |
| 2026-12-31 | `curl https://api.deepseek.com/models -H "Bearer invalid-key-probe"` | 401 | 网络可达，端点存活 |
| 2026-12-31 | `POST /chat/completions`（真实 Key） | 402 | `insufficient_balance_error`，`request_id` 已记录 |
| 2026-12-31 | `ChatOpenAI(...).invoke()` | 402 | 与业务代码同路径，异常类型 `openai.APIStatusError` |
| 2026-12-31 | 三服务启动 + 四路探活 | 通过 | 8000/8089/8501 LISTEN；200/200/200/ok |
| 2026-12-31 | `POST /research` | 402 透传 | body 含 `Insufficient Balance` |
