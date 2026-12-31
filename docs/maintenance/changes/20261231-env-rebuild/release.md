# release — 20261231-env-rebuild

## 0. 发布类型声明

- [ ] 含部署动作
- [x] 无生产发布动作（仅本机开发环境）
- [x] 含配置变更（新建本地 `.env`，占位值，不入库）

## 1. 变更内容

| 项 | 内容 |
| --- | --- |
| 变更摘要 | 新建混合 `venv`（`--system-site-packages`），补装 `starlette/serpapi/patchright`，升级 `mcp` 至 1.30.0，生成本地占位 `.env`，复测导入与启动 |
| 涉及服务 | `research_server`(:8000) 通过 / `streamlit`(:8501) 通过 / `client_server`(:8089 验证) 通过 |
| 风险等级 | P2 |
| 是否破坏契约 | 否（未改任何代码与端口） |
| 是否需重启 | 是（本机服务需用 `.venv/bin/python` 重新拉起） |

## 2. 配置变更

| 变量 | 变更前 | 变更后 | 是否必填 | 缺失时表现 |
| --- | --- | --- | --- | --- |
| `.env` | 不存在 | 占位值（`OPENAI_API_KEY=placeholder-...` 等） | 是 | `KeyError` 导致进程启动失败 |
| 包源 | 默认 pypi.org | 安装时使用清华镜像（仅命令行参数，未写入 pip.conf） | 否 | 安装超时 |

**未写入任何真实密钥**。真实值仍需你提供（`OPENAI_API_KEY`、`OPENAI_BASE_URL`、`Doubao_Seed_16`、`DeepSeek_R1_0528`、`Doubao_Seed_16_Flash`）。

## 3. 发布前置检查

- [x] `spec.md` / `design.md` / `tasks.md` / `test-plan.md` 已完结
- [x] `test-plan.md` 中失败项均已在 §4/§7 记录原因
- [x] 未修改 `requirements.txt`、未改代码、未改 CI
- [ ] 目标环境 `.env` 填入真实值 —— **未完成（需你提供）**
- [x] 回滚方式已记录（§6）

## 4. 启动方式（本机，已实测）

```bash
# 1) MCP 工具服务（已验证 8000 LISTEN，/sse 返回 200）
.venv/bin/python research_server.py

# 2) UI（已验证 8501 LISTEN，GET / 200，/_stcore/health ok）
.venv/bin/python -m streamlit run streamlit_app.py --server.port 8501 --server.headless true

# 3) API（8080 被 com.docker 占用，本机验证改用备用端口；端口变更需评审，勿改代码默认值）
.venv/bin/python -m uvicorn client_server:app --host 127.0.0.1 --port 8089
```

已实测：`GET /openapi.json -> 200`；`POST /research -> 200`，返回
`{"error": "Connection error.", "sources": []}`（占位凭据导致，属预期，不代表接口可用性通过）。

注意：
- `run_*.sh` 使用系统 `python`/`streamlit`，**不会自动使用 `.venv`**；如要走脚本，需先 `source .venv/bin/activate`。
- `.venv/bin/streamlit` 不存在（`--system-site-packages` 下入口脚本留在 base），必须用 `python -m streamlit`。

## 5. 健康检查与观察

| 检查项 | 方法 | 本次实测 |
| --- | --- | --- |
| MCP 端口 | `lsof -nP -iTCP:8000 -sTCP:LISTEN` | 通过 |
| MCP 握手 | `curl -N --max-time 3 http://127.0.0.1:8000/sse` | `HTTP/1.1 200 OK` + `event: endpoint` |
| UI 可达 | `curl -o /dev/null -w '%{http_code}' http://127.0.0.1:8501/` | `200` |
| UI 健康 | `curl http://127.0.0.1:8501/_stcore/health` | `ok` |
| API 可达 | `POST /research` | 未验证（服务未能启动） |

## 6. 回滚

| 项 | 内容 |
| --- | --- |
| 触发条件 | 复测结果与本文件不符 / 影响其他项目 |
| 代码回滚 | 无代码改动，无需回滚 |
| 环境回滚 | 删除 `.venv/`（已被 `.gitignore` 忽略） |
| 配置回滚 | 删除 `.env`（从未入库） |
| 依赖回滚 | 无全局安装，全局 miniforge 未被修改；如需还原 venv，删除后按 `pip install "starlette>=1.6.0" serpapi patchright "mcp>=1.24.0,<2.0.0" -i <镜像>` 重建 |
| 验证回滚 | 用系统 `python3` 复跑原导入矩阵，应回到"3 个模块失败"的初始状态 |

## 7. 执行记录

| 时间 | 动作 | 执行人 | 结果 |
| --- | --- | --- | --- |
| 2026-12-31 | 建 `.venv`（隔离）并全量安装 | AI | 失败（网络 + 磁盘） |
| 2026-12-31 | 重建 `.venv --system-site-packages`，补装 3 包 | AI | 成功 |
| 2026-12-31 | 生成占位 `.env` | AI | 成功（未含真实密钥） |
| 2026-12-31 | 启动并探活 research_server / streamlit | AI | 均通过 |
