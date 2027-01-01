# tasks — 20270101-fix-tiktoken-offline

| ID | 任务 | 验收标准 | 依赖 | 状态 |
| --- | --- | --- | --- | --- |
| T1 | 复现缺陷并留证 | 不 mock 直接调 `first_lines`，得到 `ConnectTimeout` 堆栈 | 无 | `[x]` |
| T2 | 补红用例 U-07a/b/c | 改造前 U-07a、U-07b 失败（`ConnectionError` 冒泡），U-07c 通过 | T1 | `[x]` |
| T3 | 实施：`_CharCountEncoder` + `lru_cache` 的 `_get_encoder()` + `first_lines` 改调用 | U-07a/b/c 全绿 | T2 | `[x]` |
| T4 | conftest 新增 `_reset_encoder_cache` autouse fixture | 单跑与全量跑结果一致（无顺序耦合） | T3 | `[x]` |
| T5 | 静态检查 | `compileall` 无输出；`ruff check .` 通过 | T3 | `[x]` |
| T6 | 全量回归 + 覆盖率门禁 | `pytest -q` → 165 passed / 96.25%；两模块门禁 `[OK]` | T3 | `[x]` |
| T7 | 真实离线降级验证 | 不 mock 调用返回 1000 字符；WARNING 1 条；耗时 75.17 s | T3 | `[x]` |
| T8 | 文档与提交 | 6 份文档齐备；2 个单主题提交 | T6,T7 | `[x]` |

## 进度日志

| 时间 | 任务 | 结论 | 证据 |
| --- | --- | --- | --- |
| 2027-01-01 | T1 | 完成 | `requests.exceptions.ConnectTimeout ... /encodings/cl100k_base.tiktoken` |
| 2027-01-01 | T2 | 完成（红） | `2 failed, 3 passed, 50 deselected`（U-07a/b 抛 `ConnectionError`） |
| 2027-01-01 | T3 | 完成（绿） | `5 passed, 50 deselected in 1.15s` |
| 2027-01-01 | T4 | 完成 | 全量 165 passed，无顺序耦合 |
| 2027-01-01 | T5 | 完成 | `compileall OK`；`All checks passed!` |
| 2027-01-01 | T6 | 完成 | `165 passed, 18 deselected in 34.24s`，TOTAL 96.25%，`research_server` 100%/100% |
| 2027-01-01 | T7 | 完成 | `first_lines 返回 1000 字符，耗时 75.17s` + 1 条 WARNING |
| 2027-01-01 | T8 | 完成 | 见 §提交记录 |

## 提交记录

| 提交 | 类型 | 内容 |
| --- | --- | --- |
| `<test commit>` | `test(tests)` | U-07a/b/c（改造前为红） |
| `<fix commit>` | `fix(server)` | `_get_encoder` + 离线降级 + conftest 清缓存 fixture |
| `<docs commit>` | `docs(maintenance)` | 本变更 6 份文档 |
