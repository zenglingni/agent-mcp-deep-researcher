# checklist — SDD-2027-004 静态检查与依赖审计接入（Phase 2）

> 每条可测试、可勾选。完成后逐项给出 通过 / 失败 / 未验证。

## 1. 范围合规

- [ ] 仅改动本目录 `spec.md` §4.1 列出的文件，无范围外改动
- [ ] `requirements.txt` 零 diff
- [ ] `pytest.ini` / `.coveragerc` 零 diff
- [ ] `browser_use/` 零 diff
- [ ] 未使用 `# noqa` / `per-file-ignores` 掩盖存量问题
- [ ] 未使用 `continue-on-error` / `|| true` / `echo` 使门禁失效
- [ ] 未引入 ruff format / black（格式化另立变更）
- [ ] 未升级任何运行时依赖版本

## 2. 验收条件对照（spec §5）

| # | 验收条件 | 结论 | 证据 |
| --- | --- | --- | --- |
| AC-1 | ruff.toml 存在且 select 仅 F、E9 | **通过** | `select = ["F","E9"]`，`target-version = "py311"` |
| AC-2 | ruff 在 8 脚本 + tests 上 0 命中 | **通过** | `All checks passed!` |
| AC-3 | `browser_use/` 在目录遍历时被排除 | **通过** | `ruff check .` 5 命中全在业务文件；显式 `ruff check browser_use/` 仍报 15（ruff 对显式路径不应用 exclude）→ CI 必须用 `ruff check .`，已写入 workflow 注释 |
| AC-4 | mypy 白名单 0 error | **通过** | `Success: no issues found in 1 source file` |
| AC-5 | 门禁对 allowlist 外漏洞会失败 | **通过** | 四分支实测：已登记→0、未登记→1、pip-audit 执行失败→2、无漏洞→0 |
| AC-6 | pip-audit 基线可复现 | **通过** | 1 条：`pillow 13.0.0 / CVE-2026-137940`，medium，无修复版本 |
| AC-7 | 3 个新 step 存在且无实际 continue-on-error | **通过** | `yaml OK`；steps 含 ruff/mypy/pip-audit；`continue-on-error` 仅第 5 行注释 |
| AC-8 | 单测与覆盖率无回归 | **通过** | `62 passed, 2 deselected`，覆盖率 100%，收集数 64 ≥ 58 |
| AC-9 | dev 依赖版本与 `.venv` 一致 | **通过** | `ruff 0.17.8` / `mypy 2.5.0` / `pip-audit 2.10.1` 实测 |
| AC-10 | CI 实跑全绿 | **通过** | run `52982154317`：`quality-gate` success，ruff/mypy/pip-audit 三步均 success |

## 3. 门禁能力覆盖（对应用户规则 4）

| 步骤 | 本次前 | 本次后 | 说明 |
| --- | --- | --- | --- |
| lint 静态检查 | ⏸ 阻塞 | ✅ 本次落地 | ruff `F,E9`，存量 5 处修复后全绿 |
| 静态类型检查 | ⏸ 阻塞 | 🟡 白名单落地 | 仅 `client_server.py`；余 152 errors 分批（Q-2） |
| 第三方漏洞扫描 | ⏸ 阻塞 | ✅ 本次落地 | pip-audit + allowlist，无 severity 原生参数 |
| 全量单元测试 | ✅ | ✅ 不变 | 56 条 |
| 覆盖率统计 | ✅ | ✅ 不变 | 95% 硬阈值 |

## 4. 验证结论（执行后回填）

| 验证项 | 结论 | 证据 |
| --- | --- | --- |
| TC-1 ruff 口径 | **通过** | 5 errors，与基线完全一致 |
| TC-2 ruff 全绿 | **通过** | `All checks passed!` |
| TC-3 browser_use 排除 | **通过** | 目录遍历不命中；显式路径不豁免（已写入 workflow 注释） |
| TC-4 mypy 白名单基线 | **通过** | `Found 1 error in 1 file` |
| TC-4b mypy 全绿 | **通过** | `Success: no issues found` |
| TC-5 门禁脚本 | **通过** | `6 passed`；四分支退出码 0/1/2/0 |
| TC-6 pip-audit 基线 | **通过** | 1 条 medium，0 高危 |
| TC-7 workflow 静态校验 | **通过** | `yaml OK`，3 step 就位 |
| TC-8 单测回归 | **通过** | `62 passed, 2 deselected`，覆盖率 100% |
| TC-10 CI 实跑 | **通过** | run `52982154317` 全绿 |
| TC-12 提交拆分 | **通过** | 5 个提交主题互不混装 |
| TC-11 口径未变 | **通过** | `pytest.ini` / `.coveragerc` 零 diff |

## 5. 剩余风险

| 风险 | 等级 | 处置 |
| --- | --- | --- |
| pip-audit 无 severity 参数，严重级判定依赖人工 allowlist | P2 | 每行强制写理由；Q-1 约定复核节奏 |
| mypy 仅覆盖 1 个文件，易被误读为"类型全绿" | P3 | `mypy.ini` 内注释写明白名单模式 |
| ruff 仅 `F,E9`，样式/复杂度类问题未覆盖 | P3 | 单独变更评估是否扩 `select` |
| pip-audit 依赖外网，网络抖动可能误红 | P2 | 显式 `--timeout`；宁可误红不可误绿 |

## 6. 提交纪律自查

- [ ] C1 `chore(ci)`：口径配置 + dev 依赖
- [ ] C2 `style`：6 处 lint/type 修复（零逻辑变更）
- [ ] C3 `feat(ci)`：3 个门禁步骤 + scripts
- [ ] C4 `docs(maintenance)`：6 份文档
- [ ] 每个提交均可独立回滚
- [ ] `git status` 无 `.env`、无临时脚本、无 `__pycache__`
- [ ] `[verify]` 段与真实执行结果一致，未执行项写"未验证"
