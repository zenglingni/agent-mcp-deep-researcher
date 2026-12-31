# checklist — 20261231-fix-tool-chain

## 1. 范围与纪律

| 检查项 | 结论 | 证据 |
| --- | --- | --- |
| 改动文件仅 3 个 | 通过 | `git diff --stat` |
| 未改接口/路径/工具名/环境变量 | 通过 | diff 仅内部实现 |
| 未改 `requirements.txt` / CI / 编排 | 通过 | 同上 |
| 修改 `browser_use/` 已获授权 | 通过 | 用户明确同意 |
| 未删除/跳过任何测试 | 通过 | 无测试代码被改动 |
| 失败项如实登记 | 通过 | test-plan §4 |

## 2. 变更清单

| 文件 | 改动 | 行数 |
| --- | --- | --- |
| `client_server.py` | 新增 `_content_to_text()` + 替换 join | +24 / -1 |
| `research_server.py` | 2 处 `final_result()` 归一 + 1 处解析回退 | +9 / -0 |
| `browser_use/browser/session.py` | `model_dump(exclude={'devtools'})` × 2 | +2 / -2 |

## 3. 验证结果

| 项 | 结论 |
| --- | --- |
| `compileall` | 通过 |
| `web_search` 非空 | 通过（1448 字符） |
| `/research` 无 error | 通过（9743 字节，0 error） |
| 非 arxiv 来源 | 通过（6/6） |
| `devtools` 致命错误消失 | 通过 |
| `browse_url` 真实抓取 | 未验证 |

## 4. 剩余风险

| # | 项 | 影响 |
| --- | --- | --- |
| 1 | vendored 补丁未同步上游，后续若替换 `browser_use/` 会丢失 | 需在依赖治理方案中固化 |
| 2 | 报告可能混入原始 JSON / URL 带标点 | 影响可读性与来源准确性 |
| 3 | Google 不可达，依赖 agent 降级策略 | 检索质量不稳定 |
| 4 | 8080 仍被 `com.docker` 占用 | UI 需走 8089 |

## 5. 结论

**通过**：`/research` 端到端可产出报告，`web_search` 可真实驱动浏览器；两处既有质量问题已登记未修。
