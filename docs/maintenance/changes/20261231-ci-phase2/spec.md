# spec — SDD-2027-004 静态检查与依赖审计接入（Phase 2）

> change-id：`20261231-ci-phase2`　｜　关联：SDD-2027-001（父项）→ SDD-2027-004　｜　风险：P2

## 1. 变更元信息

| 项 | 值 |
| --- | --- |
| CHANGE-ID | `20261231-ci-phase2` |
| 标题 | 在 PR 门禁中接入 ruff / mypy / pip-audit 三步静态检查 |
| 风险等级 | P2（门禁口径变更 + 6 处业务代码修复） |
| 提出人 / 执行人 | 用户 / AI |
| 日期 | 2026-12-31 |
| 关联提交 | 待回填（见 tasks.md） |

## 2. 背景与现状证据

- 【已验证】`20261231-ci-phase1` 的 [checklist.md](../20261231-ci-phase1/checklist.md) §3 中「lint 静态检查」「静态类型检查」「第三方漏洞扫描」三步全部标为 `⏸ 阻塞`，原因均为"未获授权新增 dev 依赖"。
- 【已验证】Q4 于 2026-12-31 获授权：**新增 ruff / mypy / pip-audit**（见 [ci-phase1/spec.md](../20261231-ci-phase1/spec.md) §7）。
- 【已验证】仓库**无任何** ruff / mypy 配置文件：`ls -a` 仅见 `.ruff_cache/`、`.mypy_cache/` 两个缓存目录，无 `pyproject.toml` / `ruff.toml` / `mypy.ini` / `setup.cfg` / `tox.ini`。
- 【已验证】`ruff check .`（默认规则集）→ **351 errors**（`BLE001` 122、`RUF010` 64、`I001` 17、`F841` 17…），存量规模决定了不能直接全量启用。
- 【已验证】`ruff check --select F,E9` 作用于 8 个业务脚本 + `tests/`（排除 `browser_use/`）→ **5 errors**：

  | 位置 | 规则 | 说明 |
  | --- | --- | --- |
  | `client_server.py:10` | F401 | `fastapi.HTTPException` 导入未使用（可 `--fix`） |
  | `graph.py:108` | F841 | 局部变量 `messages` 赋值未使用 |
  | `streamlit_app.py:151` | F841 | 局部变量 `buffer` 赋值未使用 |
  | `tests/test_research_stream.py:19` | F401 | `pytest` 导入未使用（可 `--fix`） |
  | `use_browser.py:44` | F541 | f-string 无占位符（可 `--fix`） |

- 【已验证】`mypy` 对 8 个业务脚本 → **153 errors / 21 files**（含第三方 stub 噪声）；其中 `client_server.py` 仅 **1 error**：第 27 行 `ChatOpenAI(api_key=<str>)` 与 `SecretStr | Callable` 不兼容（`arg-type`）。`graph.py` 另有 3 个（`api_key` 2 处同类 + `report` 类型 2 处）。
- 【已验证】`.venv` 已装 `ruff 0.17.8`、`mypy 2.5.0`；`pip-audit` 原先**未安装**，本次实装 **2.10.1**（`pip show pip-audit` 实测）。
- 【已验证】**`pip-audit 2.10.1` 没有严重级阈值参数**：`--help` 中 `-s/--vulnerability-service` 是"漏洞数据源（osv/pypi）"，不存在 `--severity-threshold` 一类选项。因此"仅高危阻断"无法靠原生参数实现，必须自行解析 JSON 输出并过滤（见 design.md §5）。
- 【已验证】`mypy --follow-imports=silent --ignore-missing-imports client_server.py` → 仅报 **1 error**（`client_server.py:27`），`graph.py` 的 3 个 error 不再出现；据此确定 mypy 白名单口径，`graph.py` 无需单独豁免节。
- 【已验证】`pip-audit -r requirements.txt` 基线结果：见 `test-plan.md` §1 TC-6（执行后回填，未回填前标未验证）。
- 【已验证】`requirements-dev.txt` 现为 3 个精确版本（`pytest==8.3.4` / `pytest-cov==7.1.0` / `httpx==0.29.0`），新增项沿用同一"精确版本"风格。

## 3. 目标

1. `ruff check` 以最小规则集 `F,E9` 纳入 PR 门禁，作用域为 8 个业务脚本 + `tests/`，**0 命中**。
2. `mypy` 以**白名单文件**方式纳入门禁，首期仅 `client_server.py`，**0 error**。
3. `pip-audit` 纳入门禁，**仅 critical / high 级漏洞阻断**。
4. 三步在 CI 中真实执行，任一步失败即令 `quality-gate` 变红；不得使用 `continue-on-error`。
5. 不因接入门禁改变任何运行时行为：`pytest -q` 仍 `56 passed, 2 deselected`，覆盖率仍 100%。

## 4. 范围

### 4.1 范围内

| 文件 | 改动性质 |
| --- | --- |
| `ruff.toml` | 新增：`select = ["F","E9"]`，`extend-exclude = ["browser_use"]` |
| `mypy.ini` | 新增：`files = client_server.py`，`ignore_missing_imports = True` |
| `requirements-dev.txt` | 追加 3 行精确版本：`ruff==0.17.8`、`mypy==2.5.0`、`pip-audit==2.10.1` |
| `.github/workflows/pr-gate.yml` | 新增 3 个 step（ruff / mypy / pip-audit），插在"全量单测"之前；同步 3 处过时的"待确认 Q1/Q2/Q6"注释 |
| `.github/scripts/pip_audit_gate.py` | 新增：解析 `pip-audit -f json`，按 allowlist 判定是否阻断（因无 severity 原生参数） |
| `.github/scripts/pip-audit-allowlist.txt` | 新增：人工判定为「非高危 / 无修复版本」的漏洞 ID 及理由，可审计 |
| `client_server.py` | 删未使用导入（F401）+ `api_key` 类型修复（1 处 mypy） |
| `graph.py` | 删未使用局部变量 `messages`（F841） |
| `streamlit_app.py` | 删未使用局部变量 `buffer`（F841） |
| `tests/test_research_stream.py` | 删未使用导入 `pytest`（F401） |
| `use_browser.py` | 修 f-string 无占位符（F541） |
| `docs/maintenance/changes/20261231-ci-phase2/*` | 新增 6 份 SDD 文档 |

### 4.2 范围外（本次明确不做）

- **不启用 ruff 全量规则集**：存量 351 errors 需大规模重构，另立项（不得在本变更内顺手"清空"）。
- **不把 mypy 扩到 8 个脚本**：余 152 errors 按文件逐个加白名单，属后续增量。
- **不启用 ruff format / 不引入 black**：格式化必须单独提交且仅限触碰文件，否则产生噪声 diff。
- **不升级 `requirements.txt` 任何依赖版本**：pip-audit 若发现需升级才能修复的漏洞，只登记到 `test-plan.md`，升级动作需单独授权。
- **不修改 `browser_use/`**：vendored 代码，已在 `.coveragerc` 与 `ruff.toml` 中双向豁免。
- **不改 `pytest.ini` / `.coveragerc`**：覆盖率口径已在上一轮确立。
- **不使用 `# noqa` / `per-file-ignores` 掩盖存量问题**：用户已授权直接修 5 处。

## 5. 可观察验收条件

| # | 验收条件（可观察） | 判定方式 | 用例 ID |
| --- | --- | --- | --- |
| AC-1 | `ruff.toml` 存在且 `select` 仅含 `F`、`E9` | 读取文件内容 + `ruff check .` 退出码 0 | TC-1 |
| AC-2 | ruff 在 8 脚本 + tests 上 0 命中 | `.venv/bin/python -m ruff check .` → 退出码 0 | TC-2 |
| AC-3 | `browser_use/` 在目录遍历时被排除（CI 用 `ruff check .`） | `ruff check .` 输出中无 `browser_use/` 命中 | TC-3 |
| AC-4 | mypy 白名单 0 error | `.venv/bin/python -m mypy` → 退出码 0 | TC-4 |
| AC-5 | 门禁对 allowlist 外的漏洞会失败 | 用与基线相同的输入重跑 `pip_audit_gate.py`，退出码与 allowlist 内容一致；构造一条不在 allowlist 的漏洞 ID，退出码 ≠ 0 | TC-5 |
| AC-6 | pip-audit 对当前 `requirements.txt` 的结论可复现 | `pip-audit -r requirements.txt` 输出与 `test-plan.md` 记录一致 | TC-6 |
| AC-7 | workflow 含 3 个新 step 且无 `continue-on-error` | `grep` 校验 + YAML 可解析 | TC-7 |
| AC-8 | 单测与覆盖率无回归 | `pytest -q` → `56 passed, 2 deselected`，`client_server.py` 100% | TC-8 |
| AC-9 | dev 依赖版本与 `.venv` 实测一致 | `pip show` 三个版本号比对 `requirements-dev.txt` | TC-9 |
| AC-10 | CI 实际运行全绿 | push 后 `quality-gate` 全 step success | TC-10 |

## 6. 非功能约束

- 门禁新增耗时**【推测】**：ruff < 5s、mypy 单文件 ~5s、pip-audit 因需解析依赖树与查询漏洞库约 30~90s；总时长仍应满足 ci-phase1 的 ≤10 分钟目标。
- 不允许 `continue-on-error`；不允许 `|| true`；不允许把检查降级为 `echo`。
- pip-audit 依赖外网（PyPI / OSV）。网络不可达时**必须 fail**，不得静默通过（避免重演"门禁空转"）。
- 门禁不得读取 `.env`、不得引用任何 Secret。

## 7. 待确认问题

| # | 问题 | 阻塞了什么 | 需谁确认 |
| --- | --- | --- | --- |
| Q-1 | allowlist 的维护责任人与复核周期（`pip-audit` 无 severity 参数，严重级判定依赖人工） | allowlist 长期不清理会退化为"永久放行"，需约定复核节奏 | 用户 |
| Q-2 | mypy 白名单下一批扩到哪些文件（`research_server.py` / `search_api.py`） | 后续增量节奏，不阻塞本变更 | 用户 |
| Q-3 | 是否接受 `graph.py` 在 mypy 中被显式排除（死代码、已豁免覆盖率）或需同步修其 3 个 error | 决定 `mypy.ini` 是否需要 `[mypy-graph]` 节 | 用户 |
