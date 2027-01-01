# checklist — 20270101-fix-tiktoken-offline

## 1. 事实与范围

| 检查项 | 结论 | 证据 |
| --- | --- | --- |
| 已读完本次改动的文件及其直接调用方 | 通过 | `research_server.py` 全文；`first_lines` 的调用方 `get_article_first_lines`；`conftest.py` |
| 结论已按【已验证】/【推测】/【待确认】分级 | 通过 | `spec.md` §2/§7 |
| 未改动"范围外"内容 | 通过 | 未打包 BPE、未改超时、未改默认 `chunk_size`、未动惰性导入 |
| 未触碰 `requirements.txt` / CI / 部署配置 / `.env` | 通过 | `git status` |
| 未修改工具名 / 参数 / 返回类型 | 通过 | 装饰器与签名未动 |
| 未改动 `browser_use/` | 通过 | 无 diff |

## 2. 文档完整性

`spec.md` / `design.md` / `tasks.md` / `test-plan.md` / `release.md` / `checklist.md`：**全部齐备**。

## 3. 测试纪律

| 检查项 | 结论 | 证据 |
| --- | --- | --- |
| 先有失败用例，后有实现 | 通过 | U-07a/b 红（`ConnectionError`）→ 绿 |
| 无断言被删除 / 放宽 | 通过 | 既有 U-04 与 C-07b 断言未动；新增 3 条独立用例 |
| 无新增 `skip` / `xfail` | 通过 | 收集数 165 → 165（仅新增 3 条，本次为 162→165） |
| 未以覆盖率代替结论 | 通过 | 结论取自 TC-1~TC-8 执行结果 |
| 真实缺陷已复现 | 通过 | 不 mock 直接调用得到 `ConnectTimeout` 堆栈 |

## 4. 验证执行结果

| 命令 | 结果 | 输出摘要 |
| --- | --- | --- |
| `compileall -q src` | 通过 | 无输出 |
| `pytest -q` | 通过 | `165 passed, 18 deselected in 34.24s`，TOTAL 96.25% |
| `coverage_gate.py` | 通过 | `[OK] client_server 100/100`、`[OK] research_server 100/100` |
| `ruff check .` | 通过 | `All checks passed!` |
| 真实离线手动调用 | 通过 | `返回 1000 字符，耗时 75.17s` + 1 条 WARNING |
| 真实在线 token 语义 | **未验证** | 当前离线 |
| 真实 `get_article_preview` 工具 | **未验证** | 需凭据与 PDF |

## 5. 提交

| 检查项 | 结论 | 证据 |
| --- | --- | --- |
| 单提交单一主题 | 通过 | 拆为 `test(tests)` / `fix(server)` / `docs(maintenance)` |
| 提交信息含四段 | 通过 | 见提交记录 |
| `[verify]` 与实际一致 | 通过 | 逐字取自 `test-plan.md` §6 |
| `git status` 干净 | 通过 | 仅 `artifacts/`（既有未跟踪产物） |

## 6. 剩余风险与未验证项

| # | 项 | 类型 | 影响 | 后续动作 |
| --- | --- | --- | --- | --- |
| 1 | 离线首次调用仍等约 75 s | 风险（P2） | 首次预览可能触发上游超时 | 独立立项：启动预热或词表离线打包 |
| 2 | 真实在线 token 语义未验证 | 未验证 | 在线行为可能被误改 | 联网环境跑一次对比 |
| 3 | `chunk_size` 语义随环境变化 | 风险（P3） | 调用方可能困惑 | 提示词或工具描述中注明"降级时按字符" |
| 4 | 宽泛 `except Exception` | 风险（P3） | 可能掩盖真实编码 bug | WARNING 已带异常类型与文本，可查 |

## 7. 变更文件清单

| 文件 | 变更类型 | 说明 |
| --- | --- | --- |
| `src/research_server.py` | 修改 | 新增 `_CharCountEncoder`、`_get_encoder()`；`first_lines` 改用缓存 encoder |
| `tests/test_unit.py` | 修改（+3 条） | U-07a/b/c |
| `tests/conftest.py` | 修改 | 新增 `_reset_encoder_cache` autouse fixture |
| `docs/maintenance/changes/20270101-fix-tiktoken-offline/*` | 新增 | 6 份文档 |

## 8. 最终结论

- 结论：**有条件通过**
  - 可用性目标达成：encoder 不可用时不再抛异常，工具保持可用且失败只付一次。
  - 条件：离线首次调用仍有约 75 s 一次性等待，已在 `spec.md` Q-1 与 §6 登记，需用户决定是否单独立项优化。
