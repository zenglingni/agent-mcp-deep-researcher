# test-plan — SDD-2027-001 PR 门禁流水线（Phase 1）

## 1. 用例矩阵

| ID | 用例 | 类型 | 前置 | 步骤 | 预期 | 已执行 |
| --- | --- | --- | --- | --- | --- | --- |
| CI-T1 | YAML 可解析 | 静态 | `.venv` 内 PyYAML 可用 | 解析 `pr-gate.yml` | 无异常、含 `jobs.quality-gate` | ✅ 已执行（输出 `yaml OK`） |
| CI-T2 | 默认门禁无回归 | 单元 | `.venv` 可用 | `pytest -q` | `56 passed, 2 deselected`，`client_server.py` 100% | ✅ 已执行 |
| CI-T3 | 依赖文件可安装 | 依赖 | 干净 venv 或现有 venv | `pip install -r requirements-dev.txt` | exit 0 | ✅ 已执行（CI run `52976670415` step 4 `Install dependencies` success） |
| CI-T4 | 依赖一致性 | 依赖 | 已安装 | `python -m pip check` | exit 0 | ✅ 已执行（同 run step 5 `Verify dependency consistency` success） |
| CI-T5 | 收集数守卫 | 脚本 | 仓库根 | 复现 workflow ⑤ 的 shell 片段 | 输出 `collected tests: 58` | ✅ 已执行 |
| CI-T6 | 语法冒烟 | 静态 | 仓库根 | `compileall -q` 8 脚本 | exit 0 | ✅ 已执行（历史多轮） |
| CI-T7 | 密钥明文扫描 | 安全 | 仓库根 | 检索 `sk-` / `tvly-` | 0 命中 | ✅ 已执行 |
| CI-T8 | 范围外文件未被改动 | 契约 | git 仓库 | `git status --porcelain` + `git diff` 三文件 | 仅新增预期文件 | ✅ 已执行 |
| CI-T9 | 工作流真实运行 | 集成 | GitHub Actions + Q1/Q2 确认 | 触发 `quality-gate` | 全绿，artifacts 可下载 | ✅ 已执行（run `52976670415`：8 步全 success，step 10 `Upload reports` success） |
| CI-T10 | 集成任务手动触发 | 集成 | secrets/vars 配置（Q7） | `workflow_dispatch` | 2 passed 或明确失败原因 | **未验证** |
| CI-T11 | compose 静态校验 | 配置 | Docker CLI（不需 daemon） | `docker compose config -q` | exit 0，服务数为 3 | ✅ 已执行（`compose config OK`） |
| CI-T12 | 镜像内无 `.env` | 安全 | 仓库 | `grep -rn "COPY .env" docker/` | 仅注释命中，无实际指令 | ✅ 已执行 |
| CI-T13 | 实际构建与启动 | 集成 | Docker daemon | `docker compose build` / `up -d` | 三镜像构建成功、容器健康 | ✅ **已执行，通过（3/3）**：构建 exit 0；三容器 `Up`；`client-server` `/openapi.json` **200**、`streamlit` **200**、镜像内无 `.env`、容器内 `import posthog` **ok**、`research-server` 监听 `0.0.0.0:8000`、容器间 **connect OK**、宿主 `18000/sse` **200**（2026-12-31 复测）。**已自动化为 `tests/test_container_compose.py`（9 条，`-m integration`，实测 9 passed in 18.54s）** |
| CI-T14 | 默认门禁无回归（改 Docker 后复跑） | 单元 | `.venv` | `pytest -q` | 56 passed, 2 deselected | ✅ 已执行 |

## 2. 无法自动化、必须手工的验证

| 场景 | 手工步骤 | 证据 |
| --- | --- | --- |
| 首次 CI 运行 | 推送后在 Actions 页触发，逐 step 观察 | ✅ 已完成：run `52976670415`（commit `5445ae8`），API 查得 8 个业务 step 全 `success`，起止 21:53:16→21:56:24 |
| 分支保护规则 | 仓库 Settings → Branches → 要求 `pr-gate / quality-gate` 通过 | 设置页截图（**需仓库管理员权限**） |
| Artifact 可下载 | 运行详情页下载 `reports-<run_id>` | 解压后确认含 `junit.xml`、`coverage.xml` |

## 3. 外网依赖的降级验证

| 外网依赖 | 降级方式 |
| --- | --- |
| GitHub Actions 不可用 | 本地等价命令（§5 验证命令）逐条手工执行，结果留档本文件 |
| PyPI 不可达 | `pip install` 前置失败即中断，不允许跳过依赖校验 |
| 集成环境不可达 | 集成任务不执行（仅手动触发），PR 门禁不受影响 |

## 4. 未验证登记（不得视为通过）

| ID | 内容 | 原因 | 解除条件 |
| --- | --- | --- | --- |
| CI-T10 | 集成任务 | secrets/vars 未配置（Q7） | 配置后手动触发 |
| CI-T13 | ~~实际镜像构建与容器启动（仅 `research-server` 未达标）~~ **已解除** | 依次修复三个缺陷：① 容器内缺 `posthog`（`7bd9834`）；② pip 默认 15s 超时致构建中断（`bbb0a68`）；③ `FastMCP` 默认绑 `127.0.0.1` 致容器间链路被拒（`12f63e5`） | 已完成：复测 3/3 服务健康、容器间 `connect OK`、宿主 `18000/sse` 200 |

## 5. 可执行验证命令（本地）

```bash
# 语法冒烟
.venv/bin/python -m compileall -q client_server.py graph.py research_server.py \
  streamlit_app.py search_api.py translate_api.py read_link.py use_browser.py

# 默认门禁（期望 56 passed, 2 deselected；覆盖率 100%）
.venv/bin/python -m pytest -q

# 收集数守卫片段（期望 collected tests: 58 = 56 离线 + 2 集成，不扣除 marker deselect）
count=$( .venv/bin/python -m pytest --collect-only -q 2>/dev/null \
  | grep -oE '[0-9]+ tests collected' | grep -oE '^[0-9]+' | tail -1 ); echo "collected tests: ${count}"

# 依赖一致性
.venv/bin/python -m pip check

# 密钥明文扫描（期望无输出）
grep -rnE "sk-[A-Za-z0-9]{10,}|tvly-[A-Za-z0-9]" .github requirements-dev.txt || echo "no secret literal"

# YAML 解析（若 PyYAML 可用）
.venv/bin/python -c "import yaml;yaml.safe_load(open('.github/workflows/pr-gate.yml'));print('yaml OK')"
```
