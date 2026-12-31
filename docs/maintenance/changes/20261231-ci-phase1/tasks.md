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
| T15 | 首次真实 CI 运行验证 | GitHub Actions 上 `quality-gate` 全绿 | Q1、Q2 | [x] |
| T16 | `Dockerfile.client` / `.streamlit` 移除 `COPY .env` | 文件中无实际 `COPY .env` 指令（仅注释） | — | [x] |
| T17 | 新增 `docker/Dockerfile.research` | 复制 `research_server.py` 及其本地依赖（read_link/search_api/translate_api/browser_use） | — | [x] |
| T18 | compose 改为 `research-server`，删除 `report-server` | `docker compose config --services` 输出 3 个服务 | T17 | [x] |
| T19 | 各服务改 `env_file: .env`，移除 `.env` volume | compose 中不存在 `./.env:/app/.env` | T18 | [x] |
| T20 | 新增 `.dockerignore` | 含 `.env`、`.git/`、`tests/`、`docs/` | — | [x] |
| T21 | 删除 `Dockerfile.browser` / `Dockerfile.report` | 文件已不存在，且全仓无引用 | T18 | [x] |
| T22 | 实际镜像构建与容器启动 | 构建：3 镜像全部成功；启动：**3/3 健康**，容器间链路 `connect OK`，宿主 `/sse` 200 | Docker daemon | [x] |

> T22 **已于 2026-12-31 通过（3/3 服务健康）**，容器验证共暴露并修复 3 个缺陷，逐条如下：
>
> **缺陷 1：`ModuleNotFoundError: No module named 'posthog'`**
> `browser_use/telemetry/service.py` 直接 `from posthog import Posthog`，而 `requirements.txt` 从未声明该包；
> 本地 `.venv` 的 posthog 是 `browser-use`/`deepeval` 的间接依赖，容器内不存在 → `research-server` `Exited (1)`。
> 修复：`7bd9834 fix(deps)` 在 `requirements.txt` 显式声明 `posthog`。
>
> **缺陷 2：构建期 `ReadTimeout` 中断**
> pip 默认 `read timeout=15s`，弱网下下载 `nvidia_cufft` 时反复超时（伴随 `name resolution` 抖动），
> 5 次重试耗尽后整层失败（`build_t22_v4.log` 第 566、574–579 行）。
> 修复：`bbb0a68 fix(docker)` 三个 Dockerfile 的 pip 增加 `--timeout 120 --retries 10`。
>
> **缺陷 3：容器间链路 `ConnectionRefusedError [Errno 111]`**
> `FastMCP(...)` 未传 host，默认绑 `127.0.0.1`（日志实证 `Uvicorn running on http://127.0.0.1:8000`），
> 容器内仅自身可达，`client-server` 打 `research-server:8000` 必然被拒。
> 修复：`12f63e5 fix(server)` 改为 `host=os.environ.get("MCP_HOST","127.0.0.1")`（默认值保持本机行为），
> compose 为 research-server 注入 `MCP_HOST=0.0.0.0`。
>
> **最终验证结论（复测）**：`compose build` exit 0；三容器 `Up`；
> `client-server /openapi.json` → **200**；`streamlit /` → **200**；
> `research-server` 日志 `Uvicorn running on http://0.0.0.0:8000`；
> 容器间 `client-server → research-server:8000` → **connect OK**；
> 宿主 `18000/sse` → **200**；镜像内 `/app` **无 `.env`**；容器内 `import posthog` → **ok**。
>
> **执行期环境事件（已处理，非编排缺陷）**：构建中宿主磁盘两次写满（最低剩 117Mi），
> containerd 报 `read-only file system`，镜像层解包失败；清理 Docker 数据（Build Cache 曾积至 23.99GB）
> 并重启 Docker Desktop 后，磁盘恢复 64Gi，构建正常完成。
> T15 已于 2026-12-31 通过：push `5445ae8` 触发 run `52976670415`，`quality-gate` 的 8 个业务步骤全部
> `success`（21:53:16 → 21:56:24，约 3 分 08 秒），`integration-smoke` 按设计 `skipped`（非 `workflow_dispatch`）。
