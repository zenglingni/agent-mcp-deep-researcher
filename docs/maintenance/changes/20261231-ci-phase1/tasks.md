# tasks — SDD-2027-001 PR 门禁流水线（Phase 1）

> 状态：`[ ]` 未开始 ｜ `[x]` 完成 ｜ 每项均为可独立验证的原子操作

| # | 原子任务 | 验收标准 | 依赖 | 状态 |
| --- | --- | --- | --- | --- |
| T1 | 新增 `.github/workflows/pr-gate.yml` | 文件存在且 YAML 可解析（A1） | — | [x] |
| T2 | workflow 含 `pip check` 步骤 | 文件中存在该 step 且无 `continue-on-error` | T1 | [x] |
| T3 | workflow 含 `compileall` 8 脚本冒烟 | 步骤内脚本清单与 AGENTS.md §4 一致 | T1 | [x] |
| T4 | workflow 执行 `pytest -q` 并产出 junit + coverage.xml | 步骤含 `--junitxml` 与 `--cov-report=xml` | T1 | [x] |
| T5 | workflow 显式断言覆盖率 ≥95% | 存在 `coverage report --fail-under=95` | T1 | [x] |
| T6 | workflow 增加收集数守卫（≥56） | 步骤在计数不足时 `exit 1` | T1 | [x] |
| T7 | workflow 归档 artifacts | 存在 `upload-artifact`，`if: always()`，`retention-days: 90` | T1 | [x] |
| T8 | 集成冒烟改为 `workflow_dispatch` 触发 | PR 触发时该 job 不执行 | T1 | [x] |
| T9 | 新增 `requirements-dev.txt` | 含 pytest/pytest-cov/httpx 三个精确版本，与 `.venv` 实测一致 | — | [x] |
| T10 | 不改动 `requirements.txt` / `pytest.ini` / `.coveragerc` | `git diff` 这三文件为空 | T1,T9 | [x] |
| T11 | 本地复跑默认门禁无回归 | `pytest -q` → `56 passed, 2 deselected`，覆盖率 100% | 全部 | [x] |
| T12 | 本地复现收集数守卫 shell 片段 | 输出 `collected tests: 56` | T6 | [x] |
| T13 | 密钥明文扫描 | 工作流与依赖文件中无 `sk-` / `tvly-` 字面量 | T1,T9 | [x] |
| T14 | 落 SDD 6 份文档 | 本目录存在 spec/design/tasks/test-plan/release/checklist | — | [x] |
| T15 | 首次真实 CI 运行验证 | GitHub Actions 上 `quality-gate` 全绿 | Q1、Q2 | [ ] |

> T15 为**未验证**项：本地无法执行 GitHub Actions，需在平台侧首次触发后回填结果（见 test-plan §4）。
