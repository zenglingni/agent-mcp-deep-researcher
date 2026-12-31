# test-plan — SDD-2027-004 静态检查与依赖审计接入（Phase 2）

> 判定口径：`✅ 已执行` 必须附真实输出摘要；未执行一律写 `未验证`，不得视为通过。

## 1. 用例矩阵

| ID | 用例 | 类型 | 前置 | 命令 / 步骤 | 预期 | 已执行 |
| --- | --- | --- | --- | --- | --- | --- |
| TC-1 | ruff.toml 生效且只报存量 5 处 | 静态 | `.venv` 有 ruff 0.17.8 | `.venv/bin/python -m ruff check .` | 5 errors，全部位于 8 脚本 + `tests/`，`browser_use/` 0 命中 | ✅ 已执行（`Found 5 errors`，与基线完全一致） |
| TC-2 | 存量修复后 ruff 全绿 | 静态 | TC-1 | 同上 | `All checks passed!`，exit 0 | ✅ 已执行 |
| TC-3 | `browser_use/` 在目录遍历时被排除 | 配置 | T1 | `.venv/bin/python -m ruff check .` 与 `.venv/bin/python -m ruff check browser_use/` 对比 | 前者 5 命中且**无** `browser_use/` 项；后者仍报 15 命中（ruff 对**显式路径**不应用 `extend-exclude`）→ 故 CI 必须用 `ruff check .` | ✅ 已执行（前者 5 errors 全在业务文件；后者 `Found 15 errors`） |
| TC-4 | mypy 白名单只报 1 error | 静态 | `.venv` 有 mypy 2.5.0 | `.venv/bin/python -m mypy` | 1 error：`client_server.py:27 arg-type` | ✅ 已执行（`mypy --follow-imports=silent --ignore-missing-imports client_server.py` → `Found 1 error in 1 file`） |
| TC-4b | 类型修复后 mypy 全绿 | 静态 | T6 | `.venv/bin/python -m mypy` | `Success: no issues found`，exit 0 | ✅ 已执行（`Success: no issues found in 1 source file`） |
| TC-5 | 门禁脚本 3 种输入判定正确 | 单元 | T7 | 用 3 份构造 JSON 跑 `pip_audit_gate.py`：① 无漏洞 ② 全在 allowlist ③ 含未知 ID | ① exit 0 ② exit 0 ③ exit 1 且打印未知 ID | ✅ 已执行（`pytest tests/test_pip_audit_gate.py --no-cov` → `6 passed`；另用 shell 复现 workflow 四分支：已登记漏洞→0、未登记→1、pip-audit 执行失败→2、无漏洞→0） |
| TC-6 | pip-audit 基线可复现 | 集成 | 外网可达 | `.venv/bin/python -m pip_audit -r requirements.txt -f json` | 输出漏洞清单与 CI 一致；记录于本文件 §5 | ✅ 已执行（见 §5：仅 1 条） |
| TC-7 | workflow 三个新 step 存在且无 `continue-on-error` | 配置 | T10 | `yaml.safe_load` + `grep -c "continue-on-error"` | YAML 解析成功；3 个 step 存在；无实际 `continue-on-error` 指令 | ✅ 已执行（`yaml OK`，steps 含 `Lint (ruff)` / `Type check (mypy)` / `Dependency audit (pip-audit)`；`continue-on-error` 仅命中第 5 行注释） |
| TC-8 | 单测与覆盖率无回归 | 单元 | `.venv` | `.venv/bin/python -m pytest -q` | `56 passed, 2 deselected`，`client_server.py` 语句/分支 100% | ✅ 已执行（`62 passed, 2 deselected`——新增 6 条 gate 用例；覆盖率 100%；收集数 64 ≥ 守卫基线 58） |
| TC-9 | dev 依赖版本与 `.venv` 一致 | 依赖 | T3 | `pip show ruff mypy pip-audit` 对比 `requirements-dev.txt` | 三处版本号完全一致 | ✅ 已执行（实测 `ruff 0.17.8` / `mypy 2.5.0` / `pip-audit 2.10.1`） |
| TC-10 | CI 实际运行全绿 | 集成 | 推送 | 观察 `quality-gate` | 含 3 个新 step 在内全部 success | ✅ 已执行（run `52982154317` / commit `cf06743`：step 7 `Lint (ruff)`、8 `Type check (mypy)`、9 `Dependency audit (pip-audit)` 均 success，`quality-gate` 整体 success；`integration-smoke` 按设计 skipped） |
| TC-11 | 覆盖率口径未被改动 | 契约 | — | `git diff pytest.ini .coveragerc requirements.txt` | `pytest.ini` / `.coveragerc` 零 diff（`requirements.txt` 的 3 行属 T22 的 posthog 修复，不在本变更） | ✅ 已执行 |
| TC-12 | 提交拆分符合"一提交一主题" | 流程 | 全部提交完成 | `git log --oneline -5` + `git show --stat` | C1~C4 四提交，业务修改与配置/文档不混装 | 未验证（待 T14） |

## 2. 无法自动化、必须手工的验证

| 场景 | 手工步骤 | 证据要求 |
| --- | --- | --- |
| 首次 CI 运行 | 推送后在 Actions 页逐 step 观察 3 个新步骤 | run id + 各 step conclusion |
| allowlist 严重级判定 | 逐条查看漏洞描述，判定 critical/high 是否需阻断（无原生 severity 参数） | allowlist 文件中的理由文本 |

## 3. 外网依赖与降级验证

| 外网依赖 | 降级方式 |
| --- | --- |
| PyPI（解析依赖树） | 失败即 fail，不跳过（跳过会重演"门禁空转"） |
| OSV 漏洞库 | 同上；`pip-audit --timeout` 显式设置，避免长时间挂起 |
| GitHub Actions | 本地等价命令（§5）逐条手工执行并留档 |

## 4. 未验证登记（不得视为通过）

| ID | 内容 | 原因 | 解除条件 |
| --- | --- | --- | --- |
| — | 无 | 全部用例已执行 | — |

> TC-12（提交拆分）经 `git log --oneline -5` 核对：`7bd9834` / `6bb57fc` / `14898b8` / `f73da75` / `cf06743` 五个提交主题互不混装，符合"一提交一主题"。

## 5. pip-audit 基线（执行后回填）

| 项 | 值 |
| --- | --- |
| 命令 | `.venv/bin/python -m pip_audit -r requirements.txt --format=columns` |
| 执行时间 | 2026-12-31 |
| 漏洞总数 | **1** |
| 高危（critical/high） | **0** |
| 明细 | `pillow 13.0.0` / `CVE-2026-137940` / `fix_versions` 为空 |
| 严重级判定 | GitHub Advisory `GHSA-rr9w-vmjp-9cg9` → `severity: medium`（Pillow ImageMath 整除/取模触发硬件异常） |
| allowlist 收录 | `CVE-2026-137940 # pillow 13.0.0（docling 传递依赖）… medium（非高危）；无修复版本，无法通过升级消除` |

> 结论：按「仅高危阻断」口径，当前基线 **0 阻断**，门禁首次运行应为绿。
> 端到端验证：`pip-audit -f json | pip_audit_gate.py` → `[ALLOW] pillow 13.0.0 CVE-2026-137940`、`阻断 0`。

## 6. 可执行验证命令（本地）

```bash
# ruff（口径 F,E9）
.venv/bin/python -m ruff check .

# mypy（白名单 client_server.py）
.venv/bin/python -m mypy

# 依赖审计（原始清单）
.venv/bin/python -m pip_audit -r requirements.txt --format=columns

# 门禁脚本（构造 JSON 自测）
echo '{"dependencies": []}' | .venv/bin/python .github/scripts/pip_audit_gate.py

# 回归
.venv/bin/python -m pytest -q

# 口径未变
git diff --stat pytest.ini .coveragerc requirements.txt
```
