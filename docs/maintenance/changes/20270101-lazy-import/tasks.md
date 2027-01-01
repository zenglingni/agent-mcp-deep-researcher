# tasks — 20270101-lazy-import

> 一条任务 = 一个可独立验证的原子动作。禁止"顺便"做清单外的事。
> 状态：`[ ]` 未开始 / `[~]` 进行中 / `[x]` 完成 / `[!]` 阻塞

## 任务清单

| ID | 任务 | 验收标准 | 依赖 | 状态 |
| --- | --- | --- | --- | --- |
| T1 | 建立基线（冷导入 / 测试套件 / 覆盖率） | 三项数字实测并写入 `spec.md` §2 与 `test-plan.md` §6 | 无 | `[x]` |
| T2 | 补红用例：`test_component.py` C-17 子进程断言导入后不含 docling/browser_use | 改动前执行**失败**，失败信息指出 `docling` 已被导入 | T1 | `[x]` |
| T3 | 补红用例：`test_unit.py` 惰性解析 6 条（命中缓存 / 走导入 / 未登记 / `__getattr__` ×2 / 表内容） | 改动前执行**失败**（`no attribute '_LAZY_IMPORTS'`） | T1 | `[x]` |
| T4 | 补红用例：`test_performance.py` P-06 冷导入 < 5 s | 改动前执行**失败**（实测 7.38 s） | T1 | `[x]` |
| T5 | 实施改造：删除 2 个顶层重导入，新增 `_LAZY_IMPORTS` / `_lazy_attr` / `__getattr__`，3 处调用点改为惰性取类 | T2/T3/T4 三条转绿 | T2,T3,T4 | `[x]` |
| T6 | 静态检查 | `compileall -q src` 无输出；`ruff check .` → `All checks passed!` | T5 | `[x]` |
| T7 | 全量回归 | `pytest -q` → `162 passed, 18 deselected`，覆盖率 96.15%（≥96%） | T5 | `[x]` |
| T8 | 覆盖率分层门禁 | `coverage json` + `coverage_gate.py` 两模块均 `[OK]` | T7 | `[x]` |
| T9 | 性能复测与对比报告 | `perf-report.md` 落实测前后对比：8.57 s → 1.88 s | T5 | `[x]` |
| T10 | 回填 `test-plan.md` / `checklist.md` / `release.md` | 逐条给出 通过/失败/未验证 | T6~T9 | `[x]` |
| T11 | 拆提交 | 3 个单主题提交，含 `[why][how][verify][risk]` 四段 | T10 | `[x]` |

## 拆分记录

- 原始改动量预估：业务代码 1 文件约 45 行；测试 3 文件约 110 行；文档 7 文件。
- 拆分为 3 个提交（避免"测试 + 实现 + 文档"混装，符合 AGENTS.md §5）：
  1. `test(tests)`: 新增 C-17 / 惰性解析单元用例 / P-06 性能用例（**红**）→ 此时仓库测试为红，仅作阶段性记录，不单独推送
  2. `fix(server)`: `research_server.py` 惰性导入改造（转绿）
  3. `docs(maintenance)`: 本变更 7 份文档（含性能对比报告）

> 说明：提交 1 单独存在时测试为红，按 §5「小步提交」仍必须拆开——否则无法仅回滚实现而不回滚测试。
> 实际推送前三个提交会一起推，远端 main 不出现"红的中转态"。

## 进度日志

| 时间 | 任务 | 结论 | 证据 |
| --- | --- | --- | --- |
| 2027-01-01 | T1 | 完成 | `research_server` 冷导入 8.57 s；`docling` 6.16 s；`browser_use` 2.09 s；`pytest -q` 155 passed / 28.27 s / 96% |
| 2027-01-01 | T2 | 完成（红） | `assert True is False`（docling 已加载），`1 failed in 8.73s` |
| 2027-01-01 | T3 | 完成（红） | `5 failed, 1 passed`，`module 'research_server' has no attribute '_LAZY_IMPORTS'` |
| 2027-01-01 | T4 | 完成（红） | `冷导入 7.38s，超出 5s 上限`，`1 failed, 179 deselected in 28.68s` |
| 2027-01-01 | T5 | 完成（绿） | C-17 `1 passed in 3.11s`；单元 `6 passed`；P-06 `[2.0, 2.0, 1.96] s` |
| 2027-01-01 | T6 | 完成 | `compileall OK`；`ruff` → `All checks passed!` |
| 2027-01-01 | T7 | 完成 | `162 passed, 18 deselected in 30.71s`，TOTAL 96.15% |
| 2027-01-01 | T8 | 完成 | `[OK] client_server 行 100.0%(≥95%)，分支 100.0%(≥90%)`；`[OK] research_server 100.0%/100.0%` |
| 2027-01-01 | T9 | 完成 | `perf-report.md`：8.57 s → 1.88 s（−78.1%）；首次 `.Agent` +0.18 s、`.DocumentConverter` +4.76 s、二次 0.001 ms |
| 2027-01-01 | T10 | 完成 | `test-plan.md` §6 共 13 条执行记录；`checklist.md` 全项给出结论 |
| 2027-01-01 | T11 | 完成 | 3 个提交：`test(tests)` / `fix(server)` / `docs(maintenance)` |

## 提交记录

| 提交 | 类型 | 内容 |
| --- | --- | --- |
| `<test commit>` | `test(tests)` | C-17 + U-06a~f + P-06（改造前为红，仅作阶段性记录） |
| `<fix commit>` | `fix(server)` | `research_server.py` 惰性导入改造（转绿） |
| `<docs commit>` | `docs(maintenance)` | 本变更 7 份文档（含性能对比报告） |

