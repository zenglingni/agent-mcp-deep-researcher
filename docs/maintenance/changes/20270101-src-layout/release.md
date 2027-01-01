# release — 20270101-src-layout

## 0. 发布类型声明

- [ ] 含部署动作
- [ ] 无发布动作
- [x] 含配置变更（启动路径 / 容器 COPY 路径 / 测试与静态检查配置路径）
- 说明：不改任何运行时配置项（环境变量名与取值不变），但**启动方式与镜像构建上下文变化**，需按 §4 重新拉起服务。

## 1. 变更内容

| 项 | 内容 |
| --- | --- |
| 变更摘要 | 8 个业务脚本移入 `src/`；启动脚本、Dockerfile、pytest/coverage/mypy/CI 路径同步 |
| 涉及服务 | `research_server`(:8000) / `client_server`(:8080) / `streamlit`(:8501) 全部涉及（启动路径变化） |
| 风险等级 | `P1` |
| 是否破坏契约 | 否（HTTP 路径、分帧协议、MCP 工具名、环境变量均不变） |
| 是否需重启 | 是（三个服务全部需重启） |

## 2. 配置变更

| 变量 | 变更前 | 变更后 | 是否必填 | 缺失时表现 |
| --- | --- | --- | --- | --- |
| 业务环境变量 | 不变 | 不变 | 是 | `KeyError`（历史行为，未改动） |
| `PYTHONPATH` | 未使用 | 仅 `run_research_server.sh` 内部注入仓库根 | 否 | 不注入则 `import browser_use` 失败 |

## 3. 发布前置检查

- [x] `spec.md` / `design.md` / `tasks.md` / `test-plan.md` 已完结
- [x] `pytest.ini` 覆盖率阈值未降低（仍 95%）
- [ ] `test-plan.md` 中无未解释的"失败"项（TC-A7 登记为未验证）
- [ ] `compileall -q src` 输出为空
- [ ] 目标环境 `.env` 已包含全部变量
- [ ] 回滚 commit 已记录（§6）

## 4. 部署步骤

本地 / 单机（每个服务独立终端，均从仓库根执行）：

```bash
sh run_research_server.sh     # MCP 服务 :8000（自动 cd 到仓库根并注入 PYTHONPATH）
sh run_client.sh              # FastAPI :8080（python src/client_server.py）
sh run_app.sh                 # Streamlit :8501（streamlit run src/streamlit_app.py）
```

一键：`sh run_all.sh`

容器（**本轮未验证**，需先重建镜像）：

```bash
docker compose build
docker compose up -d
```

镜像内布局保持 `/app/*.py` + `/app/browser_use/`，`CMD` 未变，故运行时行为预期不变（【推测】，未实测）。

## 5. 健康检查与观察

| 检查项 | 方法 | 预期 |
| --- | --- | --- |
| 端口存活 | `lsof -i tcp:8000` / `:8080` / `:8501` | 均 LISTEN |
| MCP 工具可用 | 客户端 `get_tools()` | 8 个工具 |
| 接口连通 | `curl -s $API_URL/openapi.json` | 200 且含 `/research` |
| 报告可用 | `curl -X POST $API_URL/research -d '{"topic":"t","depth":"shallow","format":"text"}'` | 流式文本 + `ENDOFTEXTSTREAM` |

观察指标：`ImportError` / `ModuleNotFoundError` 出现次数（迁移最可能的故障形态）。

## 6. 回滚

| 项 | 内容 |
| --- | --- |
| 触发条件 | 任一服务启动即 ImportError；测试或 CI 大面积红 |
| 回滚目标版本 | 迁移前 commit（`644b0d2`） |
| 代码回滚 | `git revert <refactor(src) 提交>` |
| 配置回滚 | 随同一提交回滚（脚本 / Dockerfile / pytest.ini / .coveragerc / mypy.ini / CI 一并恢复） |
| 服务重启步骤 | `sh kill_all.sh` 后按 §4 旧方式重启 |
| 数据回滚 | 无持久层 |
| 回滚验证 | 复跑 §5 健康检查 + `pytest -q` |

## 7. 执行记录

| 时间 | 动作 | 执行人 | 结果 |
| --- | --- | --- | --- |
| | | | |
