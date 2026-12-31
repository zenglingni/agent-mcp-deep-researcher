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
| 2026-12-31 | 本地 | `pytest -q` | 25 passed |
| 2026-12-31 | 本地 | 真实端到端 | **未执行** |
| 2026-12-31 | 生产 | — | **未涉及** |
