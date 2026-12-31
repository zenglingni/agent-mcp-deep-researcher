# checklist — 20261231-env-rebuild

## 1. 事实与范围

| 检查项 | 结论 | 证据 |
| --- | --- | --- |
| 已读完本次涉及的文件及其调用方 | 通过 | 7 个业务脚本 + `.env.example` + compose |
| 结论已按【已验证】/【推测】/【待确认】分级 | 通过 | spec §2、test-plan §4 |
| 未改动 `spec.md` §4.2"范围外"内容 | 通过 | `git status` 仅 `docs/` 未跟踪；无 `.py` 改动 |
| 未改动 `requirements.txt` / CI / 部署配置 | 通过 | 同上 |
| 未改动 `browser_use/` | 通过 | 同上 |
| 未修改端口 / 路径 / 工具名 / 变量名 | 通过 | 8080 冲突改用命令行参数 8089，未改代码 |
| `.env` 未入库、未含真实密钥 | 通过 | `git check-ignore .env` → `.gitignore:131`；文件内全为 `placeholder-*` |

## 2. 文档完整性

| 文档 | 是否存在 | 结论 |
| --- | --- | --- |
| `spec.md` | 是 | 通过 |
| `design.md` | 是 | 通过（含方案切换记录） |
| `tasks.md` | 是 | 通过（状态回填见 §7） |
| `test-plan.md` | 是 | 通过（11 条用例逐条结论） |
| `release.md` | 是 | 通过（含回滚） |
| `checklist.md` | 是 | 本文件 |

## 3. 测试纪律

| 检查项 | 结论 | 证据 |
| --- | --- | --- |
| 未删除/放宽任何断言 | 通过 | 本次无测试代码 |
| 未新增 `skip`/`xfail`/移出收集 | 通过 | 同上 |
| 未用"覆盖率未下降"代替执行结论 | 通过 | §5 明确无基线 |
| 失败项如实登记未验证原因 | 通过 | test-plan §4、§7 |
| 未将"能启动"表述为"端到端可用" | 通过 | 明确区分启动通过 / 外部调用未验证 |

## 4. 验证执行结果

| 命令 | 结果 | 输出摘要 |
| --- | --- | --- |
| `.venv/bin/python research_server.py` | 通过 | `Uvicorn running on http://0.0.0.0:8000` |
| `curl -N --max-time 3 http://127.0.0.1:8000/sse` | 通过 | `HTTP/1.1 200 OK`，`event: endpoint` |
| `.venv/bin/python -m streamlit run ... --server.port 8501` | 通过 | 8501 LISTEN |
| `curl http://127.0.0.1:8501/` / `/_stcore/health` | 通过 | `200` / `ok` |
| 7 个业务模块导入 | 通过 | 7/7 OK（`client_server` 在 mcp 1.30.0 后转为 OK） |
| `MultiServerMCPClient.get_tools()` | 通过 | `tool_count=8`，工具名与代码一致 |
| `uvicorn client_server:app --port 8089` | 通过 | 8089 LISTEN；`GET /openapi.json -> 200` |
| `POST /research` | 通过（链路层） | HTTP 200，`{"error": "Connection error.", "sources": []}`（占位凭据导致，属预期） |

## 5. 提交

| 检查项 | 结论 | 证据 |
| --- | --- | --- |
| 单提交单一主题 | 通过 | 仅 `docs/maintenance/changes/20261231-env-rebuild/` |
| 提交信息含四段 | 通过 | 见提交记录 |
| `[verify]` 与实际一致 | 通过 | 逐条对应 §4 |
| `git status` 无本地产物残留 | 通过 | `.venv`/`.env` 均被忽略 |
| 风险等级按影响面判定 | 通过 | P2（仅本机环境，无代码/契约变更） |

## 6. 剩余风险与未验证项

| # | 项 | 类型 | 影响 | 后续动作 |
| --- | --- | --- | --- | --- |
| 1 | 端到端报告生成 | 未验证 | 无法确认真实产出质量 | 填入真实 `OPENAI_API_KEY`/`OPENAI_BASE_URL`/模型端点后复跑 |
| 2 | 升级 mcp 到 1.30.0 连带 pydantic→2.14.4 | 风险 | 与 base 侧 `browser-use 0.13.8`、`streamlit 1.62.0`、`pytest-asyncio 1.5.0` 的锁定版本不符；本次未阻断，但长期不确定 | 版本矩阵独立立项 |
| 3 | `.venv` 依赖非 `requirements.txt` 全量还原 | 风险 | 结论不可外推到其他机器/容器 | `requirements.txt` 版本锁定立项 |
| 4 | 磁盘仅剩 6.7 GiB | 风险 | 后续安装/构建可能 ENOSPC | 清理或扩容 |
| 5 | base 环境 pip 残留 `~umpy`/`~vicorn` 等无效发行版 | 风险 | 全局环境不可信 | 单独治理，勿顺手清理 |
| 6 | `run_*.sh` 不指向 `.venv`；`.venv/bin/streamlit` 不存在 | 风险 | 按脚本启动会跑错解释器/找不到入口 | 脚本改造立项 |
| 7 | 8080 被 `com.docker` 占用 | 环境约束 | `client_server` 默认端口不可用 | 确认该占用是否长期；否则服务需换端口（属契约变更，需评审） |

## 7. 任务状态回填

| ID | 状态 |
| --- | --- |
| T1 建 venv | `[x]` |
| T2 全量安装 | `[!]` 阻塞（pypi 不可达 + 磁盘不足 + 解析回溯），已切换方案 B |
| T3 依赖导入矩阵 | `[x]`（18/19，`uuid7` 缺失但未被代码引用） |
| T4 业务模块导入 | `[x]`（7/7，升级 mcp 后达成） |
| T5 生成 `.env` | `[x]` |
| T6 research_server 启动 | `[x]` |
| T7 client_server 启动 | `[x]`（8089 验证；8080 被占用） |
| T8 streamlit 启动 | `[x]` |
| T9 test-plan 记录 | `[x]` |
| T10 checklist/release 记录 | `[x]` |

## 8. 最终结论

- 结论：**通过（环境层）**
- 达成：7/7 模块导入、三服务均可启动、MCP 8 个工具可发现、`/research` 接口可达
- 条件：`.env` 仍为占位值，端到端真实产出未验证；`client_server` 需用备用端口（8080 被占用）
- 建议后续独立立项：① mcp/adapters 版本策略；② `requirements.txt` 版本锁定；③ `docker-compose.yml` 编排修复；④ `run_*.sh` 指向 venv
