# checklist — 20261231-fix-sources

## 1. 事实与范围

| # | 检查项 | 结论 | 说明 |
| --- | --- | --- | --- |
| 1.1 | 缺陷有可复现证据 | 通过 | 3 failed → 输出 5 条脏 URL |
| 1.2 | 改动不超出 spec 范围 | 通过 | 仅 `client_server.py` 的抽取逻辑与常量 |
| 1.3 | 未改接口契约 | 通过 | 响应结构、`ENDOFTEXTSTREAM` 协议不变 |
| 1.4 | 未新增依赖 | 通过 | 仅用标准库 `re`、`urllib.parse` |
| 1.5 | 未改端口/服务/工具名 | 通过 | `git diff` 无相关变更 |

## 2. 文档完整性

| 文档 | 结论 |
| --- | --- |
| `spec.md` | 通过（含 6 条待确认） |
| `design.md` | 通过（含 5 个缺陷机理与 3 条决策依据） |
| `tasks.md` | 通过（T11 标 `[!]` 并写明阻塞） |
| `test-plan.md` | 通过（含未验证登记与缺口） |
| `release.md` | 通过（不适用，见该文件） |
| `checklist.md` | 通过（本文件） |

## 3. 测试纪律

| # | 检查项 | 结论 | 说明 |
| --- | --- | --- | --- |
| 3.1 | 先红后绿 | 通过 | tasks.md §红→绿证据链 |
| 3.2 | 未删断言/未放宽 | 通过 | 唯一一次红→绿由修实现完成（T8） |
| 3.3 | 未 skip / xfail | 通过 | `grep -c "mark.skip"` 在 tests/ 为 0 |
| 3.4 | 未把未验证写成通过 | 通过 | I-01/I-02/I-03 明确标未验证 |
| 3.5 | 用例纯离线 | 通过 | 无网络、无凭据、无 MCP |

## 4. 验证结果

| 组 | 通过/总数 |
| --- | --- |
| 纯函数 U-01~U-14 | 14 / 14 |
| 路由 R-01~R-04 | 4 / 4 |
| 缺陷复现 S-01~S-03 + 参数化 | 7 / 7 |
| **合计** | **25 / 25 passed in 0.65s** |

`compileall` 通过。

## 5. 剩余风险

| # | 风险 | 等级 | 缓解 |
| --- | --- | --- | --- |
| 5.1 | 真实端到端未回归 | P1 | AGENTS.md §8 第 9 条持续登记，待补 |
| 5.2 | 路径大小写不合并，可能残留重复 | P2 | spec §7 待裁决 |
| 5.3 | `http`/`https`、`www.` 不合并 | P2 | 同上 |
| 5.4 | ~~无嵌套括号 URL（如维基 `Foo_(bar)`）用例~~ | P3 | 已由 U-16 覆盖并转绿（`test_should_preserve_parentheses_inside_url`） |
| 5.5 | ~~无覆盖率数值~~ | P3 | 已启用 `--cov` 门禁：语句 100%（91/91）、分支 100%（20/20），低于 95% 直接失败 |

## 6. 变更文件清单

| 文件 | 说明 |
| --- | --- |
| `client_server.py` | 新增 `URL_BODY_CHARS`、`URL_TRAILING_CHARS`、`extract_sources()`；`/research` 改调用纯函数 |
| `tests/test_extract_sources.py` | 新增，纯函数 14 组边界用例 |
| `tests/test_research_stream.py` | 新增，流式契约 4 条 |
| `docs/maintenance/changes/20261231-fix-sources/` | 本目录：spec / design / tasks / test-plan / release / checklist / test-context 共 7 份 |

## 7. 结论

**通过（附 1 项 P1 未验证）**。25 条用例全绿，缺陷 D1–D5 均有用例锁定；真实端到端回归未执行，不作为"已验证"表述。
