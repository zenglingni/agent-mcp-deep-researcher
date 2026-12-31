# release — <CHANGE-ID>

> 本文件只描述发布动作，**执行发布 / 打 tag / 回滚的权限归人**（见 AGENTS.md §2.2）。
> 若本次变更无部署动作，勾选下方声明并说明原因，其余小节写"无"。

## 0. 发布类型声明

- [ ] 含部署动作
- [ ] 无发布动作（原因：纯文档 / 纯注释 / 仅测试代码）
- [ ] 含配置变更（需单独列出，见 §2）

## 1. 变更内容

| 项 | 内容 |
| --- | --- |
| 变更摘要 | |
| 涉及服务 | `research_server`(:8000) / `client_server`(:8080) / `streamlit`(:8501) / 无 |
| 风险等级 | `P0 / P1 / P2 / P3` |
| 是否破坏契约 | 否 / 是（说明兼容方案） |
| 是否需重启 | 是 / 否 |

## 2. 配置变更

| 变量 | 变更前 | 变更后 | 是否必填 | 缺失时表现 |
| --- | --- | --- | --- | --- |
| | | | | `KeyError` 导致进程启动失败 |

> 本仓库配置全部经 `os.environ[...]` 直取，缺变量即启动崩溃：发布前必须逐项核对 `.env`。

## 3. 发布前置检查

- [ ] `spec.md` / `design.md` / `tasks.md` / `test-plan.md` 均已完结
- [ ] `test-plan.md` 中无未解释的"失败"项
- [ ] `python3 -m compileall -q <改动文件>` 输出为空
- [ ] 目标环境 `.env` 已包含本次所需全部变量
- [ ] 回滚包 / 上一版本 commit 已记录（见 §6）
- [ ] 变更窗口与通知已确认

## 4. 部署步骤

> 以下为**仓库内已验证存在的启动方式**；实际发布方式【待确认】（见 AGENTS.md §9-1）。

本地 / 单机方式（每个服务独立终端）：

```bash
sh run_research_server.sh     # MCP 服务 :8000
sh run_client.sh              # FastAPI :8080
sh run_app.sh                 # Streamlit :8501
```

一键方式（[run_all.sh](../../../run_all.sh)，后台启动，无失败检测）：

```bash
sh run_all.sh
```

容器方式：[docker-compose.yml](../../../docker-compose.yml) 当前引用的 `browser_server.py`、`report_server.py`
在仓库中不存在，**按现状构建预期失败**（【推测】，未实测）。发布前须先确认该编排是否仍适用。

步骤：

1.
2.

## 5. 健康检查与观察

| 检查项 | 方法 | 预期 |
| --- | --- | --- |
| 端口存活 | `lsof -i tcp:8000` / `:8080` / `:8501` | 均处于 LISTEN |
| MCP 工具可用 | 客户端 `get_tools()` | 返回 8 个工具 |
| 接口连通 | `curl -X POST $API_URL/research -H 'Content-Type: application/json' -d '{"topic":"test","depth":"shallow","format":"text"}'` | 返回流式文本，末尾含 `ENDOFTEXTSTREAM` 与 `sources` |
| 报告质量 | 人工抽检 1 个主题 | 含标题 / 分节 / 引用 |

观察指标（发布后）：

- 服务日志中 `Error during streaming` 出现次数
- LLM / 搜索 API 报错率
- 单次报告生成耗时

## 6. 回滚

| 项 | 内容 |
| --- | --- |
| 触发条件 | 例：接口 5xx 持续、报告生成全失败、密钥泄露 |
| 回滚目标版本 | commit `________` |
| 代码回滚 | `git revert <本次提交>`（单主题提交，可独立回滚） |
| 配置回滚 | |
| 服务重启步骤 | 先 `sh kill_all.sh`，再按 §4 重启（注意：`kill_all.sh` 使用 `kill -9`，仅限本机开发环境） |
| 数据回滚 | 无持久层；如有新增须单独说明 |
| 回滚验证 | 复跑 §5 健康检查 |

## 7. 执行记录

| 时间 | 动作 | 执行人 | 结果 |
| --- | --- | --- | --- |
| | | | |
