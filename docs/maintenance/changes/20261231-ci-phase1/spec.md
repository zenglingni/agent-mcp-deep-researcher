# spec — SDD-2027-001 PR 门禁流水线（Phase 1）

> change-id：`20261231-ci-phase1`　｜　关联：SDD-2027-001、SDD-2027-003　｜　风险：P2

## 1. 背景

仓库无任何 CI 配置（`.github/`、`.gitlab-ci.yml`、pre-commit 均不存在）。质量门禁仅靠人工执行
`.venv/bin/python -m pytest -q`，且 `requirements.txt` 缺 pytest/pytest-cov/httpx，干净环境装完依赖
后**无法执行测试**。历史上已发生多次"端口旧进程导致验证打到旧代码""覆盖率 99% 仍连续暴露 3 个缺陷"。

## 2. 目标

在不对运行时依赖、业务代码、Dockerfile、compose 做任何修改的前提下，建立可执行的 PR 门禁：

1. 依赖完整性校验（`pip check`）
2. 语法/导入级冒烟（`compileall`，8 个业务脚本）
3. 全量单测 + 覆盖率门禁（沿用 `pytest.ini` 的 `--cov-fail-under=95`）
4. 覆盖率基线显式断言（≥95%）
5. 收集数守卫（≥56，防止用例被静默移出收集范围）
6. 制品归档（JUnit + coverage.xml，保留 90 天）
7. 集成冒烟改为手动触发（不在 PR 中跑，无真实服务）

## 3. 范围内

- 新增 `.github/workflows/pr-gate.yml`
- 新增 `requirements-dev.txt`（pytest / pytest-cov / httpx，版本取自 `.venv` 实测值）
- 本目录 6 份 SDD 文档

## 4. 范围外（明确不做）

| 不做的事 | 原因 |
| --- | --- |
| 不引入 ruff / black / mypy / pip-audit | **Q4 已于 2026-12-31 授权新增 ruff / mypy / pip-audit**，但按"一个提交只做一件事"拆到独立变更 `20261231-ci-phase2`（SDD-2027-004，与 workflow 注释中的预留编号一致）承接；本变更内仍保持阻塞状态 |
| 不修改 `requirements.txt` | AGENTS.md §2.2 禁区；且本次变更不需要 |
| ~~不修改任何 Dockerfile / docker-compose.yml~~ | 已于 2026-12-31 获授权执行（SDD-2027-002）：移除 `COPY .env`、新增 `Dockerfile.research`、compose 改为 `research-server` 并移除 `report-server`、新增 `.dockerignore`、删除两个引用了不存在源码的 Dockerfile |
| 不把 `--cov` 扩到全仓 | 5 个模块零测试，扩范围会直接触发 fail-under 失败 |
| 不配置任何生产部署、密钥、环境 | 无授权 |
| 不改 `pytest.ini` / `.coveragerc` 现有口径 | 门禁阈值与豁免已在上一轮确立 |

## 5. 验收条件（可观察、可判定）

| # | 条件 | 判定方式 |
| --- | --- | --- |
| A1 | YAML 可被解析，无语法错误 | `python -c "import yaml,sys;yaml.safe_load(open('.github/workflows/pr-gate.yml'))"` 退出码 0 |
| A2 | 本地默认门禁不受影响 | `pytest -q` → `56 passed, 2 deselected`，`client_server.py` 100% |
| A3 | 依赖文件可安装且一致 | `pip install -r requirements-dev.txt` 后 `pip check` 退出码 0 |
| A4 | 收集数守卫脚本逻辑可执行 | 在本地复现 ⑤ 的 shell 片段，输出 `collected tests: 58`（56 离线 + 2 集成，`--collect-only` 不扣除 marker deselect） |
| A5 | 工作流不触碰密钥明文 | 文件内无任何 `sk-` / `tvly-` 字面量 |
| A6 | 未修改范围外文件 | `git status --porcelain` 仅新增 3 类文件（workflow、requirements-dev、docs） |

## 6. 非功能约束

- Python 版本：CI 用 3.11（对齐镜像）。**Q3 已确认：统一方向为 3.11**，本地 3.12 仅作开发环境，不进入 CI matrix
- 单次门禁耗时目标：≤ 10 分钟（不含集成）；重型依赖 docling/sentence-transformers 安装为主要耗时，**【推测】** 首次约 5–8 分钟
- 不允许 `continue-on-error` 掩盖失败
- 不允许 `skip` 让门禁变绿：集成用例前置缺失时 `pytest.fail`

## 7. 待确认清单（2026-12-31 更新：Q1/Q2/Q3/Q4/Q6 已关闭）

| # | 问题 | 影响 | 结论（2026-12-31） |
| --- | --- | --- | --- |
| Q1 | CI 平台是否确定为 GitHub Actions | 决定 workflow 语法与 secrets 机制 | **已确认：GitHub Actions**。现有 `pr-gate.yml` 语法无需重写 |
| Q2 | 仓库私有/公开、Actions 额度、runner 类型 | 重型依赖安装耗时与额度 | **已确认：公开仓库 + `ubuntu-latest` 托管 runner**，Actions 分钟数不限量；`runs-on` 保持现状 |
| Q3 | Python 统一方向：3.11（镜像）还是 3.12（本地） | 决定 CI matrix 与 lock 基线 | **已确认：统一 3.11**（对齐镜像），不引入 matrix；本地 3.12 仅开发用 |
| Q4 | 是否授权新增 ruff / mypy / pip-audit 或用 Dependabot / CodeQL | 规则 4 中 3 个步骤的可行性 | **已确认：授权新增 ruff / mypy / pip-audit**；拆到 `20261231-ci-phase2`（SDD-2027-004）落地，本变更不引入 |
| Q5 | 是否授权修改 Dockerfile / compose（移除 `COPY .env`、处理缺失服务文件） | R1/R2 修复前提 | 已授权并完成（SDD-2027-002），见 `tasks.md` T16~T22 |
| Q6 | 制品"永久归档"的目标存储 | 规则 7 的最终形态（当前仅 90 天 artifact） | **已确认：维持现状**——仅 Actions artifact，`retention-days: 90`，不做永久归档、不引入外部存储 |
| Q7 | 集成测试环境来源（CI 内起 compose / 指向已有测试环境） | 高风险变更门禁能否自动化 | **仍待确认**（阻塞 CI-T10 解除条件） |

> 说明：`pr-gate.yml` 中 3 处历史注释提到"待确认 Q1/Q2/Q6"。Q1/Q2/Q6 结论均不改变 workflow 行为
> （平台、`runs-on`、`retention-days` 保持原值），因此本次只回填文档；注释措辞在 `20261231-ci-phase2`
> 修改该文件时一并同步，避免为一个注释单独提交。
