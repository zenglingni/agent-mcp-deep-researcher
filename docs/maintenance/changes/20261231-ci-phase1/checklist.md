# checklist — SDD-2027-001 PR 门禁流水线（Phase 1）

## 1. 交付物

- [x] `.github/workflows/pr-gate.yml` 已新增
- [x] `requirements-dev.txt` 已新增
- [x] spec.md / design.md / tasks.md / test-plan.md / release.md / checklist.md 已落位

## 2. 范围合规

- [x] `requirements.txt` 未改动
- [x] `pytest.ini` / `.coveragerc` 未改动
- [x] 业务代码未改动（`client_server.py` 等 8 脚本零 diff）
- [x] Dockerfile / compose 改动仅限 SDD-2027-002 已授权范围（删 `COPY .env`、新增 `Dockerfile.research`、服务重排、删两个坏文件）
- [x] 未新增 ruff / mypy / pip-audit 等未授权依赖
- [x] 未配置任何 Secret、Variable、生产环境、密钥

## 3. 门禁步骤覆盖（对应用户规则 4 的 8 步）

| 步骤 | 状态 | 说明 |
| --- | --- | --- |
| 依赖完整性校验 | ✅ 已配置 | `python -m pip check` |
| 代码格式检查 | ⏸ 阻塞 | 需 ruff/black（Q4），Phase 2 |
| Lint 扫描 | ⏸ 阻塞 | 同上 |
| 静态类型检查 | ⏸ 阻塞 | 需 mypy 且存量代码无注解（Q4） |
| 全量单元测试 | ✅ 已配置 | `pytest -q`（56 条） |
| 覆盖率统计 | ✅ 已配置 | addopts + 显式 `--fail-under=95` |
| 第三方漏洞扫描 | ⏸ 阻塞 | 需 pip-audit / Dependabot（Q4） |
| 制品构建验证 | ❌ 失败（2/3 服务） | 2026-12-31 实测：`docker compose build` exit 0（3 × 3.98GB）；`client-server` `/openapi.json` 200、`streamlit` 200、镜像内无 `.env`、`BROWSER_SERVER_URL` 注入正确；`research-server` `Exited (1)` — `ModuleNotFoundError: No module named 'posthog'`（`requirements.txt` 未声明）。解除条件见 `test-plan.md` CI-T13 |

## 4. 覆盖率三重策略

| 策略 | 现状 | 落地方式 |
| --- | --- | --- |
| 历史基线不下降 | ✅ | 硬阈值 95%（基线比对待 SDD-2027-005） |
| 新增代码覆盖门槛 | ✅ | AGENTS.md §4「新增函数 100% 语句 + 100% 分支」 |
| P0 链路 100% | ✅ | `client_server.py` 实测 100%（含 `extract_sources`、`/research`） |
| 全仓覆盖 | ❌ | 5 模块零测试，扩范围归 SDD-2027-006 |

## 5. 验证结论

| 验证项 | 结论 | 证据 |
| --- | --- | --- |
| 默认门禁无回归 | **通过** | `pytest -q` → `56 passed, 2 deselected`，覆盖率 100% |
| 语法冒烟 | **通过** | `compileall -q` 8 脚本 exit 0 |
| 收集数守卫片段 | **通过** | 输出 `collected tests: 58`（56 离线 + 2 集成） |
| 密钥明文扫描 | **通过** | 0 命中 |
| 范围外文件未改动 | **通过** | `git status` 仅新增预期文件 |
| YAML 解析 | **通过** | `yaml.safe_load` → `yaml OK` |
| 依赖安装与 `pip check` | **通过** | CI run `52976670415` step 4/5 success（Python 3.11，公开仓库托管 runner） |
| 首次真实 CI 运行 | **通过** | 同 run：`quality-gate` 8 步全 success，耗时约 3 分 08 秒；`integration-smoke` 按设计 skipped |
| 集成任务手动触发 | **未验证** | secrets/vars 未配置（Q7） |

## 6. 剩余风险

| 风险 | 等级 | 处置 |
| --- | --- | --- |
| 首次 CI 运行可能因 Python 3.11 差异失败 | ~~P2~~ 已消除 | 2026-12-31 run `52976670415` 在 3.11 下全绿，差异未发生 |
| 重型依赖安装超时 | P2 | pip cache；超时则拆分快速/慢速门禁 |
| 制品仅保留 90 天，非"永久归档" | P3 | Q6 确认存储后补 |
| 分支保护需管理员手动开启，否则门禁可被绕过 | P2 | release.md §3 第 4 步 |
| 流水线不覆盖 lint/type/security，规则 4 未全量满足 | P2 | Q4 决策后进 Phase 2 |
| `research-server` 镜像缺 `posthog`，容器内 MCP 服务无法启动 | P1 | `requirements.txt` / 镜像需声明该隐式依赖（需授权），否则 compose 部署链路不可用；未修复前**禁止**按 `release.md` 上容器部署 |

## 7. 提交纪律自查

- [x] 单一主题（CI 门禁），未混装功能/重构
- [x] 文档与代码分离为两个提交
- [x] 无 `.env`、无临时脚本、无调试输出入库
- [x] 提交信息含 `[why]/[how]/[verify]/[risk]` 四段
