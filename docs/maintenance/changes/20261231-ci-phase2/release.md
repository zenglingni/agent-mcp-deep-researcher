# release — SDD-2027-004 静态检查与依赖审计接入（Phase 2）

## 1. 变更内容

| 文件 | 变更 | 用途 |
| --- | --- | --- |
| `ruff.toml` | 新增 | ruff 口径：`F,E9`，排除 `browser_use/` |
| `mypy.ini` | 新增 | mypy 白名单：仅 `client_server.py` |
| `.github/scripts/pip_audit_gate.py` | 新增 | 按 allowlist 判定是否阻断 |
| `.github/scripts/pip-audit-allowlist.txt` | 新增 | 已判定可放行的漏洞 ID + 理由 |
| `requirements-dev.txt` | 追加 3 行 | `ruff==0.17.8`、`mypy==2.5.0`、`pip-audit==2.10.1` |
| `.github/workflows/pr-gate.yml` | 新增 3 step + 注释同步 | ruff / mypy / pip-audit 门禁 |
| `client_server.py` / `graph.py` / `streamlit_app.py` / `tests/test_research_stream.py` / `use_browser.py` | 6 处 lint/type 修复 | 使门禁可全绿 |

**无运行时变更**：`requirements.txt`、业务逻辑、HTTP 契约、MCP 工具名、环境变量、`pytest.ini`、`.coveragerc`、Dockerfile、compose 均未触碰。

## 2. 配置变更项

| 项 | 变更 | 影响 |
| --- | --- | --- |
| CI 步骤数 | 6 → 9（新增 ruff / mypy / pip-audit） | 单次门禁耗时**【推测】**增加 40~100 秒，主要在 pip-audit 的外网解析 |
| CI 依赖 | `requirements-dev.txt` 增加 3 个包 | 仅 CI 与本地开发环境，不进镜像、不影响运行时 |
| 仓库 Secrets | **无新增** | 三个检查均不需要凭据 |
| 开发者本地 | 需 `pip install -r requirements-dev.txt` 才能本地复现门禁 | 不装不影响业务代码运行 |

## 3. 部署步骤

1. 合并到 `main`（或按 PR 流程合入），workflow 对 `push: main` 与 `pull_request` 均生效。
2. 首次运行若红，按日志定位：
   - ruff 红 → 检查是否新增了 `F`/`E9` 类问题（未定义名、未使用导入、语法错误）
   - mypy 红 → 检查 `client_server.py` 的类型错误（白名单外文件不参与）
   - pip-audit 红 → 看日志中的漏洞 ID，判定是否需要升级依赖（升级需单独授权）或加入 allowlist（需写理由）
3. 无需重启任何服务，无需改动 `.env`。

## 4. 健康检查方式

| 检查 | 方式 |
| --- | --- |
| 门禁生效 | PR 页面上能看到 `ruff check` / `mypy` / `pip-audit gate` 三个 step |
| 门禁真实（非空转） | 故意引入一处未定义变量，确认 ruff step 变红后还原 |
| 基线一致 | 本地 `.venv/bin/python -m pip_audit -r requirements.txt` 与 CI 日志结论一致 |

## 5. 回滚步骤

| 粒度 | 操作 | 影响 |
| --- | --- | --- |
| 仅撤门禁 | revert C3 提交（`pr-gate.yml` + `.github/scripts/`） | 门禁恢复 6 步，代码不变 |
| 仅撤口径配置 | revert C1 提交（`ruff.toml` / `mypy.ini` / `requirements-dev.txt`） | 本地与 CI 均无 lint 能力 |
| 仅撤代码修复 | revert C2 提交（6 处 lint/type） | 若同时撤 C1/C3 才安全；单独撤销会使门禁变红 |
| 全部回滚 | 按 C4→C1 逆序 revert | 回到 ci-phase1 完成态 |

> 回滚顺序要求：**先撤门禁（C3），再撤代码修复（C2）**，否则 C2 撤销瞬间门禁会红。

## 6. 影响面与观察指标

| 观察项 | 期望 | 异常处置 |
| --- | --- | --- |
| 门禁总时长 | ≤ 10 分钟（ci-phase1 约束） | 超时则先看 pip-audit 是否网络抖动 |
| 首次运行结果 | 全绿 | 红则按 §3 第 2 步定位，不得加 `continue-on-error` |
| 后续 PR 通过率 | 不因 lint 口径过宽而频繁误红 | 若误红集中在某规则，需评审是否调整 `select`，不得在业务文件写 `noqa` 绕过 |
| allowlist 增长 | 只减不增 | 每次新增必须在同行写理由并在 PR 描述中说明 |
