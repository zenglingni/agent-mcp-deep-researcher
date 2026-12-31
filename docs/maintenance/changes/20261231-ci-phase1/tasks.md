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
| T22 | 实际镜像构建与容器启动 | 构建：3 镜像全部成功（各 3.98GB）；启动：2/3 健康，`research-server` 缺 `posthog` 启动失败 | Docker daemon | [~] |

> T22 为**部分完成（2/3 服务健康）**，2026-12-31 实测：
> - 构建：`docker compose build` exit 0，产出 `research-server` / `client-server` / `streamlit` 三个 3.98GB 镜像，共享同一 pip 层
> - 通过项：`client-server` `/openapi.json` → **200**；`streamlit` `/` → **200**；镜像内 `/app` **无 `.env`**；
>   容器内 `BROWSER_SERVER_URL=http://research-server:8000/sse` 注入正确（`environment` 覆盖生效）
> - 失败项：`research-server` `Exited (1)` —— `ModuleNotFoundError: No module named 'posthog'`
>   （`browser_use/telemetry/service.py` 直接 `from posthog import Posthog`，而 `requirements.txt` 从未声明该包；
>   本地 `.venv` 的 posthog 7.7.0 是 `browser-use`/`deepeval` 的间接依赖，容器内不存在）
>   → 8000 端口不可达，容器间链路（client-server → research-server:8000）DNS 解析失败，链路项未验证
> - 解除条件：声明 `posthog` 依赖后重建 `research-server` 镜像重跑 `docker compose up -d`（见 `test-plan.md` CI-T13）
> - 执行期环境事件：构建中宿主磁盘写满（仅剩 126Mi），containerd 报 `read-only file system`，三镜像层解包失败；
>   回收空间并重启 Docker Desktop 后镜像可正常运行（`docker run ... print('image-ok')` 通过），判定为环境问题而非编排缺陷
> T15 已于 2026-12-31 通过：push `5445ae8` 触发 run `52976670415`，`quality-gate` 的 8 个业务步骤全部
> `success`（21:53:16 → 21:56:24，约 3 分 08 秒），`integration-smoke` 按设计 `skipped`（非 `workflow_dispatch`）。
