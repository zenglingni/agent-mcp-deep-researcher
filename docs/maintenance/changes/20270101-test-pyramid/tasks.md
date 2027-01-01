# tasks — 20270101-test-pyramid

> 一条任务 = 一个可独立验证的原子动作。每完成一条即停下汇报。
> 状态：`[ ]` 未开始 / `[~]` 进行中 / `[x]` 完成 / `[!]` 阻塞
> **顺序不可调换**：先建骨架与迁移（T3）→ 再补新增用例（T5-T9）→ **最后**才提高覆盖率阈值（T10），
> 不允许靠先提阈值再补测试的方式"凑绿灯"。

## 任务清单

| ID | 任务 | 验收标准 | 依赖 | 状态 |
| --- | --- | --- | --- | --- |
| T1 | 建 `tests/conftest.py`：假环境变量（覆盖 `.env`）、关闭遥测、公共 fixture | 单独 `pytest -q tests/test_unit.py` 在无 `.env` 环境下不报 `KeyError` | 20270101-src-layout | `[ ]` |
| T2 | 建 8 个分层文件骨架，各自 `pytestmark` 声明 marker | `pytest --collect-only -q` 不报未注册 marker | T1 | `[ ]` |
| T3 | 按 test-plan §3 映射表迁移 73 条既有用例（断言逐字不变） | `pytest --collect-only -q` ≥73；`pytest -q` 全绿；`git diff` 抽查函数体无断言改动 | T2 | `[ ]` |
| T4 | 删除 6 个旧测试文件 | 旧文件名不存在；收集数仍 ≥73 | T3 | `[ ]` |
| T5 | 补 L1 单元新增用例 U-02~U-07 | `pytest -m unit` 全绿；`read_link`/`search_api`/`translate_api` 覆盖率显著提升 | T4 | `[ ]` |
| T6 | 补 L2 组件新增用例 C-02~C-13（含 research_server 8 工具 + streamlit AppTest） | `pytest -m component` 全绿；`research_server` 覆盖率 ≥90% | T5 | `[ ]` |
| T7 | 补 L3 契约新增用例 K-02~K-08 | `pytest -m contract` 全绿；工具表断言与 MCP 实际一致 | T6 | `[ ]` |
| T8 | 补 L4 数据用例 D-01~D-06 | `pytest -m data` 全绿 | T7 | `[ ]` |
| T9 | 补 L5 安全用例 S-02~S-07 | `pytest -m security` 全绿；S-07 锁定现状并登记风险 | T8 | `[ ]` |
| T10 | 补 L8 性能用例 P-01~P-05 | `pytest -m performance --no-cov` 全绿，实测值已打印 | T9 | `[ ]` |
| T11 | 覆盖率切换：`pytest.ini` → `--cov=src --cov-fail-under=80`，`.coveragerc` 补 `src/use_browser.py` 豁免 | `pytest -q` 通过且 TOTAL ≥80% | T10 | `[ ]` |
| T12 | 新增 `.github/scripts/coverage_gate.py` 并本地验证 | 人为调低某模块覆盖时可 `exit 1`，正常时 exit 0 | T11 | `[ ]` |
| T13 | 更新 `.github/workflows/pr-gate.yml`：覆盖率分层门禁步骤 + 收集数基线改为新值 | 本地复跑同款命令全绿 | T12 | `[ ]` |
| T14 | 登记未执行层（E2E / 集成扩展项 / 性能 CI 标定）到 `test-plan.md` §7 | 每条含原因与解除条件 | T13 | `[ ]` |
| T15 | 更新 `AGENTS.md` §4/§8（分层落位、覆盖率口径、验证命令、技术债） | 文档与配置一致，无失效引用 | T14 | `[ ]` |
| T16 | 回填 `test-plan.md` 执行记录与 `checklist.md` | 逐条 通过/失败/未验证 | T15 | `[ ]` |
| T17 | 提交（按 §拆分记录） | 每提交单主题，含 `[why][how][verify][risk]` | T16 | `[ ]` |

## 拆分记录

- 原始改动量：8 个新测试文件 + conftest + 6 个删除 + 4 个配置/脚本 ≈ 12 文件 / 新增 1500+ 行。
- 拆分为 4 个提交：
  1. `test(tests): 建立 8 层分层骨架并迁移既有用例`（conftest + 8 骨架 + 6 删除，断言零改动）
  2. `test(tests): 补齐单元/组件/契约/数据/安全/性能层用例`（新增用例）
  3. `chore(ci): 覆盖率口径扩至 src 并新增分层门禁脚本`（pytest.ini / .coveragerc / coverage_gate.py / pr-gate.yml）
  4. `docs(maintenance): 回填分层测试文档并同步 AGENTS.md 约定`
- 说明：提交 3 必须晚于提交 2——阈值提高时测试必须已就位。

## 进度日志

| 时间 | 任务 | 结论 | 证据 |
| --- | --- | --- | --- |
| | | | |
