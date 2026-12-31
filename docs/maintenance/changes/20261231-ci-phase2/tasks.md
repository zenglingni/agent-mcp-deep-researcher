# tasks — SDD-2027-004 静态检查与依赖审计接入（Phase 2）

> 状态：`[ ]` 未开始 ｜ `[x]` 完成 ｜ 每项均为可独立验证的原子操作；每完成一项即汇报。

## 阶段 A：口径配置（不含业务代码改动）

| # | 原子任务 | 验收标准 | 依赖 | 状态 |
| --- | --- | --- | --- | --- |
| T1 | 新增 `ruff.toml`：`select = ["F","E9"]`、`extend-exclude = ["browser_use"]`、`target-version = "py311"` | `ruff check .` 仅报 5 处存量（TC-1）；不含 `browser_use/` 命中（TC-3） | — | [x] |
| T2 | 新增 `mypy.ini`：`files = client_server.py`、`follow_imports = silent`、`ignore_missing_imports = True`，并注释说明"白名单模式" | `mypy` 仅报 1 error（`client_server.py:27`）（TC-4） | — | [x] |
| T3 | `requirements-dev.txt` 追加 `ruff==0.17.8` / `mypy==2.5.0` / `pip-audit==2.10.1` | 三个版本号与 `.venv` `pip show` 一致（TC-9） | — | [x] |

## 阶段 B：存量修复（独立提交，零逻辑变更）

| # | 原子任务 | 验收标准 | 依赖 | 状态 |
| --- | --- | --- | --- | --- |
| T4 | 修 `client_server.py:10` F401（删未使用 `HTTPException` 导入） | 改动前 `grep -c HTTPException client_server.py` 结果为 1（仅 import 行）；改后 ruff 该项消失 | T1 | [x] |
| T5 | 修 `graph.py:108` F841、`streamlit_app.py:151` F841、`tests/test_research_stream.py:19` F401、`use_browser.py:44` F541 | `ruff check .` → 0 命中（TC-2） | T4 | [x] |
| T6 | 修 `client_server.py:27` mypy `arg-type`（`SecretStr` 等价改写，保持同一密钥字符串） | `mypy` → 0 error（TC-4b）；`pytest -q` 仍 56 passed（TC-8） | T2 | [x] |

## 阶段 C：pip-audit 门禁

| # | 原子任务 | 验收标准 | 依赖 | 状态 |
| --- | --- | --- | --- | --- |
| T7 | 新增 `.github/scripts/pip_audit_gate.py`：读 stdin/文件 JSON，按 allowlist 判定，allowlist 外非空即 exit 1 | 用构造 JSON 验证 3 种输入（无漏洞 / 全在 allowlist / 有未知 ID）输出与退出码正确（TC-5） | — | [x] |
| T8 | 新增 `.github/scripts/pip-audit-allowlist.txt`，逐行 `ID # 理由` | 文件每行含理由注释；空文件时脚本按"全部阻断"工作 | T7 | [x] |
| T9 | 记录 `pip-audit -r requirements.txt` 当前基线到 `test-plan.md` | 输出与 CI 中一致（TC-6） | T7 | [x] |

## 阶段 D：接入流水线

| # | 原子任务 | 验收标准 | 依赖 | 状态 |
| --- | --- | --- | --- | --- |
| T10 | `pr-gate.yml` 在 `compileall` 后、`pytest` 前插入 3 个 step：ruff / mypy / pip-audit(gate) | YAML 可解析；3 个 step 存在且无 `continue-on-error`（TC-7） | T3,T6,T7 | [x] |
| T11 | 同步 `pr-gate.yml` 中 3 处过时的"待确认 Q1/Q2/Q6"注释 | `grep 待确认` 仅剩 Q7 相关或 0 命中 | T10 | [x] |
| T12 | 本地复跑默认门禁 | `pytest -q` → `56 passed, 2 deselected`，覆盖率 100%（TC-8） | T6,T10 | [x] |
| T13 | 推送并验证 CI | `quality-gate` 全 step success（TC-10） | T12 | [ ] |
| T14 | 落 6 份 SDD 文档并回填提交号 | 本目录 spec/design/tasks/test-plan/release/checklist 齐全 | — | [x] |

## 提交拆分（一提交一主题）

| 提交 | 内容 | 涉及文件 |
| --- | --- | --- |
| C1 | `chore(ci)`: 新增 ruff/mypy 口径配置与 dev 依赖声明 | `ruff.toml`、`mypy.ini`、`requirements-dev.txt` |
| C2 | `style`: 修 5 处 lint + 1 处类型（零逻辑变更） | `client_server.py`、`graph.py`、`streamlit_app.py`、`tests/test_research_stream.py`、`use_browser.py` |
| C3 | `feat(ci)`: 接入 ruff / mypy / pip-audit 三个门禁步骤 | `pr-gate.yml`、`.github/scripts/*` |
| C4 | `docs(maintenance)`: SDD-2027-004 六份文档 | 本目录 |
