# release — 20261231-deepseek-adapt

## 0. 发布类型声明

- [ ] 含部署动作
- [x] 无生产发布动作（仅本机开发配置）
- [x] 含配置变更（`.env`）

## 1. 变更内容

| 项 | 内容 |
| --- | --- |
| 变更摘要 | `.env` 增加 DeepSeek 三个原生变量，并将代码实际读取的 `OPENAI_*` 与历史模型变量映射至 DeepSeek；`API_URL` 调整到未被占用的 8089 |
| 涉及服务 | `research_server` / `client_server` / `streamlit`（全部依赖 LLM 配置） |
| 风险等级 | P2 |
| 是否破坏契约 | 否（未改代码、未改接口、未改工具名） |
| 是否需重启 | 是（配置在进程启动时读取） |

## 2. 配置变更

| 变量 | 变更前 | 变更后 | 说明 |
| --- | --- | --- | --- |
| `DEEPSEEK_API_KEY` | 不存在 | `sk-305...42dc` | 原样保留 |
| `DEEPSEEK_BASE_URL` | 不存在 | `https://api.deepseek.com` | 原样保留 |
| `DEEPSEEK_MODEL` | 不存在 | `deepseek-chat` | 原样保留 |
| `OPENAI_API_KEY` | `placeholder-not-a-real-key` | `sk-305...42dc` | 映射 |
| `OPENAI_BASE_URL` | `http://127.0.0.1:9/v1` | `https://api.deepseek.com` | 映射 |
| `Doubao_Seed_16` 等 3 个 | `placeholder-model` | `deepseek-chat` | 映射 |
| `DeepSeek_R1_0528` 等 8 个 | `placeholder-model` | `deepseek-chat` | 映射 |
| `API_URL` | `http://localhost:8080` | `http://localhost:8089` | 8080 被 `com.docker` 占用 |
| `SERPAPI_KEY` / `TAVILY_API_KEY` | 占位 | **保持占位** | 未提供真实值，不影响启动 |

## 3. 启动步骤（已实测）

```bash
# 1) MCP 工具服务
.venv/bin/python research_server.py

# 2) API 服务（8080 被占用，使用 8089；API_URL 已同步）
.venv/bin/python -m uvicorn client_server:app --host 127.0.0.1 --port 8089

# 3) UI
.venv/bin/python -m streamlit run streamlit_app.py --server.port 8501 --server.headless true
```

## 4. 健康检查

| 项 | 命令 | 本次结果 |
| --- | --- | --- |
| MCP | `curl -N --max-time 3 http://127.0.0.1:8000/sse` | 200 |
| API | `curl http://127.0.0.1:8089/openapi.json` | 200 |
| UI | `curl http://127.0.0.1:8501/` | 200 |
| UI 健康 | `curl http://127.0.0.1:8501/_stcore/health` | `ok` |
| LLM 额度 | `POST /research` | **402 Insufficient Balance**（需充值） |

## 5. 回滚

| 项 | 内容 |
| --- | --- |
| 触发条件 | 配置导致启动失败 / 凭据需撤回 |
| 配置回滚 | 将 `OPENAI_BASE_URL` 恢复为占位、`OPENAI_API_KEY` 恢复占位即可复现原状态；`.env` 未入库，无版本影响 |
| 凭据撤回 | 立即在 DeepSeek 控制台吊销该 Key，并同步修改 `.env` |
| 代码回滚 | 无代码改动 |

## 6. 执行记录

| 时间 | 动作 | 执行人 | 结果 |
| --- | --- | --- | --- |
| 2026-12-31 | 写入 DeepSeek 配置映射 | AI | 完成 |
| 2026-12-31 | 连通性 / 鉴权 / 业务路径验证 | AI | 网络通、鉴权通、额度不足（402） |
| 2026-12-31 | 三服务启动与探活 | AI | 全部通过 |
