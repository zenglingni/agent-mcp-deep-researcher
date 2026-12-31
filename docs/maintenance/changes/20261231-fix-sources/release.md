# release — 20261231-fix-sources

## 1. 发布类型

| 项 | 值 |
| --- | --- |
| 类型 | 纯代码变更（Bug 修复 + 局部重构） |
| 配置变更 | **无**（`.env` 未改） |
| 数据库变更 | 无 |
| 依赖变更 | 无 |
| 是否需重启 | **是**，`client_server` 需重启生效；`research_server` 无需重启 |

## 2. 部署步骤

```bash
cd /Users/zengzini/agent/agent-mcp-deep-researcher

# 1) 停掉旧的 client_server（8000 的 MCP 服务不受影响，可不重启）
lsof -nP -iTCP:8089 -sTCP:LISTEN

# 2) 重新启动
.venv/bin/python -m uvicorn client_server:app --host 127.0.0.1 --port 8089
```

## 3. 发布后验证

```bash
.venv/bin/python -m pytest -q      # 期望 25 passed

curl -s -N --max-time 300 -X POST http://127.0.0.1:8089/research \
  -H 'Content-Type: application/json' \
  -d '{"topic":"验证来源归一化","depth":"shallow","format":"markdown"}' > /tmp/v.txt

grep -c '"error"' /tmp/v.txt            # 期望 0
grep -c ENDOFTEXTSTREAM /tmp/v.txt      # 期望 1
```

人工核对尾部元数据：`sources` 中不应出现以 `"` `,` `)` `。` 结尾的条目，条数应显著少于修复前（实测修复前 88 条）。

## 4. 回滚

```bash
git revert <本次 fix 提交>
# 重启 client_server
```

回滚后行为恢复为：sources 含正文 URL、带尾随标点、同一 URL 可能重复。

## 5. 执行记录

| 时间 | 环境 | 动作 | 结果 |
| --- | --- | --- | --- |
| 2026-12-31 | 本地 | `pytest -q` | 39 passed |
| 2026-12-31 | 本地 | 真实端到端 | **未执行** |
| 2026-12-31 | 生产 | — | **未涉及** |

---

## 6. 发布前检查（灰度 / 监控 / 告警 / 冒烟 / 对账 / 回滚 / 数据修复）

> 本项目为单机部署（`run_*.sh` + `uvicorn` + `streamlit`），**无灰度基础设施、无监控告警平台接入**（【已验证】仓库无相关配置）。下表按"能做什么"如实填写，不虚构能力。

| # | 检查项 | 现状 | 本次动作 | 责任 |
| --- | --- | --- | --- | --- |
| 1 | 灰度 | **不存在**（无流量切分、无多实例） | 以"先本地全量验证 → 再更新单实例"替代灰度；重启前记录旧进程 PID | 执行人 |
| 2 | 监控 | **未接入**（无 Prometheus/APM/日志平台） | 以 `curl` 探活 + 手工计时替代：`/sse`、`/openapi.json`、`/` 三处 200 | 执行人 |
| 3 | 告警 | **未接入** | 无自动告警；发布后 30 分钟内人工观察一次真实请求是否 `error`=0 | 执行人 |
| 4 | 冒烟 | 有，见 §3 | 发布后立即执行 §3 两条 curl + 一次 `pytest -q`（39 passed） | 执行人 |
| 5 | 数据对账 | **不适用**（无持久化），改为"来源对账" | 对比修复前后 sources 条数与真实来源数：修复前实测 88 条，修复后应显著下降且无重复 | 执行人 |
| 6 | 回滚 | 有，见 §4 | `git revert` 单提交 + 重启 `client_server`；无需回滚数据 | 执行人 |
| 7 | 数据修复 | **不适用** | sources 为请求期计算结果、不落库，无需修复历史数据 | — |

### 6.1 发布顺序建议

1. 本地 `pytest -q`（39 passed）与 `compileall` 通过
2. 本地起三服务，跑一次真实 `/research`，确认 `error`=0、分界符=1、sources 无重复无标点
3. 记录当前 `client_server` PID 与 commit，作为回滚锚点
4. 重启 `client_server`（`research_server` 无需重启）
5. 执行 §3 冒烟 + 一次真实请求
6. 观察 30 分钟，无异常则结项

### 6.2 发布中止条件

- 真实请求出现 `error`≠0 或分界符缺失
- sources 仍含尾随标点、重复项或正文 URL
- 端到端耗时 > 300 秒（说明回退到浏览器通道）
- `pytest -q` 非 39 passed
