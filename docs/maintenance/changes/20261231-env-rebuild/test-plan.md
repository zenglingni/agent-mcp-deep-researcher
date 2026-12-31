# test-plan — 20261231-env-rebuild

## 1. 环境前置

| 项 | 要求 | 当前状态 |
| --- | --- | --- |
| Python | 3.12.12（本机） | 【已验证】`.venv/bin/python -V` → 3.12.12 |
| venv 模式 | 全量隔离 | 【已验证】失败，改用 `--system-site-packages` |
| 包源 | pypi.org | 【已验证】连接超时，不可用 |
| 包源（替代） | 清华镜像 | 【已验证】可用，0.26s |
| 磁盘 | 全量安装约需 5–8 GiB | 【已验证】仅剩 6.7 GiB（97% 已用） |
| 环境变量 | `.env`（占位值） | 【已验证】已生成，git 忽略 |
| 测试框架 | pytest | 【已验证】base 8.3.4 |

## 2. 用例矩阵与执行结果

| ID | 类型 | 场景 | 命令 | 预期 | 结果 |
| --- | --- | --- | --- | --- | --- |
| TC-1 | 静态 | venv 解释器版本 | `.venv/bin/python -V` | 3.12.x | **通过**（3.12.12） |
| TC-2 | 环境 | 全量隔离安装 | `pip install -r requirements.txt` | 退出码 0 | **失败**（pypi 超时；换镜像后 9 分钟零包落地：解析回溯 + 磁盘不足） |
| TC-3 | 环境 | 混合 venv 补装 | `pip install "starlette>=1.6.0" serpapi patchright` | 3 包成功 | **通过**（starlette 1.11.2 / serpapi 1.3.0 / patchright 1.66.1） |
| TC-4 | 环境 | 升级 mcp 解冲突 | `pip install "mcp>=1.24.0,<2.0.0"` | 安装成功 | **通过**（mcp 1.30.0；连带 pydantic→2.14.4、python-dotenv→1.2.5、typing-extensions→4.16.0） |
| TC-5 | 单测 | 第三方依赖导入（19 项） | 导入脚本 | 全部 OK | **18 通过 / 1 缺失**（`uuid7`，代码未引用） |
| TC-6 | 静态 | 7 个业务模块导入 | 导入脚本 | 全部 OK | **通过 7/7** |
| TC-7 | 集成 | `research_server` 启动 | `.venv/bin/python research_server.py` | 8000 LISTEN | **通过** |
| TC-8 | 集成 | MCP SSE 握手 | `curl -N --max-time 3 http://127.0.0.1:8000/sse` | 200 + `event: endpoint` | **通过** |
| TC-9 | 集成 | MCP 工具发现 | `MultiServerMCPClient.get_tools()` | 返回 8 个工具 | **通过**（`tool_count=8`，名称与代码一致） |
| TC-10 | 集成 | `streamlit` 启动 | `.venv/bin/python -m streamlit run ... --server.port 8501` | 8501 LISTEN | **通过** |
| TC-11 | 集成 | Streamlit 健康检查 | `GET /`、`/_stcore/health` | 200 / ok | **通过** |
| TC-12 | 集成 | `client_server` 启动 | `python -m uvicorn client_server:app --port 8089` | LISTEN | **通过**（8080 被 `com.docker` 占用，改用 8089） |
| TC-13 | 集成 | `POST /research` 可达 | `curl -X POST .../research` | 返回可解析流式响应 | **通过（链路层）**：HTTP 200，返回 `{"error": "Connection error.", "sources": []}` |
| TC-14 | 手工 | 端到端生成报告 | Streamlit 输入主题并提交 | 完整报告 + 来源 | **未验证**：`.env` 为占位值，LLM 端点不可达（预期行为） |

## 3. 缺陷复现与修复对照

| 缺陷 | 用例 | 修复前 | 修复后 | 证据 |
| --- | --- | --- | --- | --- |
| `fastapi` 导入失败（starlette 撕裂） | TC-3/TC-5 | `ImportError: cannot import name 'body_limit'` | `fastapi 0.165.0 + starlette 1.11.2` OK | 导入矩阵 |
| `browser_use` 导入失败（缺 patchright） | TC-3/TC-5 | `ModuleNotFoundError: patchright` | OK | 导入矩阵 |
| `search_api` 导入失败（缺 serpapi） | TC-3/TC-5 | `ModuleNotFoundError: serpapi` | OK | 导入矩阵 |
| `client_server` 导入失败 | TC-4/TC-12 | `ImportError: cannot import name 'ElicitationFnT' from 'mcp.client.session'` | mcp 1.30.0 后导入 OK，服务 LISTEN | 导入矩阵 + `lsof` |
| `research_server` 无法启动 | TC-7/TC-8/TC-9 | 导入即失败 | 8000 LISTEN、SSE 200、8 工具可发现 | 日志 + curl + get_tools |

## 4. 未验证登记

| 项 | 未验证原因 | 解除条件 |
| --- | --- | --- |
| 端到端报告生成（TC-14） | `.env` 为占位值：`OPENAI_BASE_URL=http://127.0.0.1:9/v1`、`OPENAI_API_KEY=placeholder-*`，LLM 调用必然 Connection error | 填入真实 Key / Base URL / 模型端点后复跑 |
| `web_search` / `browse_url` 真实浏览器任务 | 同上，`browser-use` 仅验证到导入与工具注册层 | 同上 |
| `extract_article_content` / `get_article_preview` 真实 PDF OCR | 需真实 arXiv PDF 与外网 | 同上 |
| 容器化启动 | `docker-compose.yml` 引用不存在的 `browser_server.py`/`report_server.py` | 单独立项修编排 |

## 5. 覆盖率

- 基线：无（仓库收集 0 个用例）。
- 本次口径：只以「导入 / 启动 / 探活 / 工具发现 / 接口可达」是否实测通过为准。

## 6. 执行记录

| 时间 | 命令 | 结果 | 输出摘要 |
| --- | --- | --- | --- |
| 2026-12-31 | `pip install -r requirements.txt`（pypi.org） | 失败 | `Connection to pypi.org timed out`，重试 5 次后终止 |
| 2026-12-31 | `pip install -i 清华镜像 -r requirements.txt` | 中止 | 约 9 分钟零包落地，`pip-unpack-*` 仅 KB 级 |
| 2026-12-31 | `pip install "starlette>=1.6.0" serpapi patchright` | 成功 | `patchright-1.66.1 serpapi-1.3.0 starlette-1.11.2` |
| 2026-12-31 | 导入矩阵（19 第三方 + 7 业务） | 6/7 业务 | `client_server -> ElicitationFnT` 缺失 |
| 2026-12-31 | `pip install "mcp>=1.24.0,<2.0.0"` | 成功 | `mcp-1.30.0 pydantic-2.14.4 pydantic-core-2.50.5 python-dotenv-1.2.5 typing-extensions-4.16.0` |
| 2026-12-31 | 导入矩阵复测 | 7/7 通过 | 全部 OK |
| 2026-12-31 | `research_server.py` + `curl /sse` | 通过 | `HTTP/1.1 200 OK` |
| 2026-12-31 | `get_tools()` 经 adapters | 通过 | `tool_count=8`：LinkReader / Translator / browse_url / extract_article_content / get_article_preview / search_arxiv / search_by_api / web_search |
| 2026-12-31 | `streamlit run` + health | 通过 | `http=200`、`ok` |
| 2026-12-31 | `uvicorn client_server:app --port 8089` + `POST /research` | 通过（链路层） | `GET /openapi.json -> 200`；`POST /research -> 200`，body `{"error": "Connection error.", "sources": []}` |

## 7. 已知不通过项

| ID | 状态 | 原因 | 是否本次引入 |
| --- | --- | --- | --- |
| TC-2 | 失败 | 网络（pypi 不可达）+ 磁盘不足 + 依赖未锁导致解析回溯 | 否，既有治理问题 |
| TC-14 | 未验证 | 占位凭据 | 否，预期行为 |

## 8. 安装过程中的既有环境异常（新增记录）

- base 环境存在 pip 残留"无效发行版"目录：`~umpy`、`~vicorn`、`~ytest`、`~cp`、`~ython-dotenv`、`~lick`、`~ytest-xdist`
- 升级 mcp 后 pip 报告的冲突（均在 base 侧，未被本次修改）：
  - `browser-use 0.13.8`（pip 包，非仓库内 vendored 副本）锁定 `mcp==1.26.0`、`pydantic==2.12.5`、`httpx==0.28.1` 等，与 venv 内新版本不符
  - `streamlit 1.62.0` 要求 `websockets<17`，实装 17.4
  - `pytest-asyncio 1.5.0` 要求 `pytest>=8.4`，实装 8.3.4
- 结论：这些冲突**未阻断**本次 7/7 导入与三服务启动，但属版本矩阵风险，需单独立项治理。
